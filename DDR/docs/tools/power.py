"""Replay the V0.601 SD voltage path in memory. No PMIC or SD access.

With the history inputs present, run python -B docs/tools/power.py.
Use --csv to print the complete trace instead of comparing it.
"""

import argparse
import csv
import hashlib
import io
from pathlib import Path
import struct

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1,
    UC_ARM_REG_R2, UC_ARM_REG_SP,
)

DOCS = Path(__file__).resolve().parents[1]
INPUT = Path("bsp/u-boot-aw2501/device-a733/bin/boot0_sdcard_sun60iw2p1.bin")
SHA = "4181b7eba9c93de596e79f0e55d6adad9b6d6c781a66cae26a5f918e80efe30d"
BASE = 0x47000
BUF = 0x830A8


def run(image, words, initial=0):
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(0x40000, 0x50000)
    cpu.mem_map(0x03000000, 0x1000)
    cpu.mem_write(BASE, image)
    cpu.mem_write(0x83AC0, struct.pack("<I", 14))  # PMIC probe result
    cpu.mem_write(BUF, struct.pack("<32I", *words))
    cpu.reg_write(UC_ARM_REG_SP, 0x8FFF0)
    cpu.reg_write(UC_ARM_REG_R0, 0)
    cpu.reg_write(UC_ARM_REG_R1, BUF)
    requests, writes, bus = [], [], {}

    def hook(uc, addr, size, _):
        pc = addr - BASE
        r0, r1, r2 = (uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2))
        if pc == 0x165DC:
            name = bytes(uc.mem_read(r0, 12)).split(b"\0", 1)[0].decode("ascii")
            requests.append((name, r1, r2))
            return  # Execute the image's real regulator selection and division.
        if pc in (0x3F2A, 0x3F3E):
            assert r0 == 0x36
            if pc == 0x3F2A:
                uc.mem_write(r2, bytes([bus.get(r1, initial)]))
            else:
                bus[r1] = r2
                writes.append((hex(r1), hex(r2)))
        uc.reg_write(UC_ARM_REG_R0, 0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    for offset in (0x293C, 0x165DC, 0x3F2A, 0x3F3E):  # printf, request, bus read/write
        cpu.hook_add(UC_HOOK_CODE, hook, begin=BASE + offset, end=BASE + offset)
    cpu.emu_start((BASE + 0x2BDC) | 1, BASE + 0x2C48, count=100000)
    assert cpu.reg_read(UC_ARM_REG_PC) == BASE + 0x2C48
    assert len(requests) == 3 and len(writes) == 6
    assert cpu.reg_read(UC_ARM_REG_R0) == requests[-1][1]
    return [(*req, *writes[2*i], *writes[2*i+1]) for i, req in enumerate(requests)]


def trace(image):
    with (DOCS / "evidence/matrix.csv").open(encoding="utf-8-sig") as f:
        matrix = list(csv.DictReader(f))
    result = io.StringIO()
    out = csv.writer(result, lineterminator="\n")
    out.writerow(["input", "tpr0", "tpr3", "call", "supply", "requested_mV",
                  "enable", "voltage_reg", "voltage_byte", "enable_reg", "enable_byte"])
    for profile in ("pro3/dram_para", "cubie_a7a/dram_para2", "cubie_a7a/dram_para7"):
        p = [int(row[profile], 0) for row in matrix]
        assert p[1] == 9 and p[22] == 0x4040 and p[25] == 0x3800
        ref = run(image, p)
        assert [r[:2] for r in ref] == [("dcdc7", 1080), ("eldo1", 1080), ("dcdc6", 560)]
        if profile.startswith("pro3"):
            changed = [i for i in range(32) if
                       run(image, p[:22] + [p[22] ^ (1 << i)] + p[23:]) != ref]
            assert changed == [16]
            ones = run(image, p, initial=0xFF)
            for zero, full, mask in zip(ref, ones, (0x7F, 0x3F, 0x7F)):
                assert int(zero[4], 16) ^ int(full[4], 16) == (0xFF ^ mask)
        cases = [(0x4040, 0x3800), (0x4040, 0x3200)]
        if profile.startswith("pro3"):
            cases += [(0, 0x3800), (0x14040, 0x3800), (0x4040, 0),
                      (0x4040, 0x103800), (0x14040, 0x103800)]
        for tpr0, tpr3 in cases:
            p[22], p[25] = tpr0, tpr3
            for i, row in enumerate(run(image, p), 1):
                out.writerow([profile, hex(tpr0), hex(tpr3), i, *row])
    return result.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", action="store_true")
    args = parser.parse_args()
    directory = DOCS.parent / ".inputs"
    if not (directory / INPUT).is_file() and (DOCS.parent / "A733" / INPUT).is_file():
        directory = DOCS.parent / "A733"
    if not (directory / INPUT).is_file():
        parser.error("Missing pinned SD sample. Run python -B docs/tools/fetch.py history in DDR.")
    data = (directory / INPUT).read_bytes()
    if hashlib.sha256(data).hexdigest() != SHA:
        raise ValueError("Offsets apply only to the pinned ordinary SD Boot0")
    output = trace(data)
    if args.csv:
        print(output, end="")
    elif output != (DOCS / "evidence/lp5-voltage.csv").read_text(encoding="utf-8"):
        raise ValueError("SD PMIC trace differs from lp5-voltage.csv")
    else:
        print("OK lp5-voltage.csv, 32 TPR0 bit flips and three voltage masks")
