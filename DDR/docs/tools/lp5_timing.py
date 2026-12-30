"""Replay the two A7A group 2 timing calls that feed tRAS(min) and tRC.

Only the emulator's r0 at one call site in CH0 is changed. Files, FEX values
and the code of the library remain untouched. CH1 serves as a control.
"""

import argparse
import csv
import io
from pathlib import Path

import check


def trace():
    t = check.load_trace()
    elf = t.compile_arm(check.LIB)
    group = check.sections(check.CONFIG / "cubie_a7a/sys_config.fex")["dram_para2"]
    words = [group[key] for key in check.KEYS]
    output = io.StringIO()
    rows = csv.writer(output, lineterminator="\n")
    rows.writerow(["case", "channel", "freq_group", "count_clock_MHz", "arg0_at_45e",
                   "arg0_at_470", "DRAMSET1TMG0_addr", "DRAMSET1TMG0", "DRAMSET1TMG1",
                   "tRAS_min_cycles", "tRC_cycles"])
    for test in ("baseline", "ch0_52"):
        run = t.Replay(elf, words)
        origin = run.start["mctl_com_set_channel_timing"]
        entry = run.start["auto_cal_timing"]
        args = {0x45e: [], 0x470: []}

        def timing(cpu, pc, size, user):
            call = (cpu.reg_read(t.UC_ARM_REG_LR) & ~1) - 4 - origin
            if call not in args:
                return
            value, freq = (cpu.reg_read(reg) for reg in t.ARGS[:2])
            if value != {0x45e: 21, 0x470: 42}[call]:
                raise ValueError("Unexpected operand at timing call")
            if test == "ch0_52" and call == 0x470 and len(args[call]) < 4:
                value = 52
                cpu.reg_write(t.ARGS[0], value)
            args[call].append((value, freq))

        run.m.hook_add(t.UC_HOOK_CODE, timing, begin=entry, end=entry)
        run.run()
        if run.ret != 8192 or any(len(a) != 8 for a in args.values()):
            raise ValueError("Unexpected A7A four-state flow")
        for i, ((rp_ns, rate), (ras_ns, freq)) in enumerate(zip(args[0x45e], args[0x470])):
            channel, f = i // 4, 3 - i % 4
            addr = 0x0a100000 + channel * 0x400000 + f * 0x100000
            reg0 = int.from_bytes(run.m.mem_read(addr, 4), "little")
            reg1 = int.from_bytes(run.m.mem_read(addr + 4, 4), "little")
            ras = max(3, (ras_ns * freq + 999) // 1000)
            rc = ras + max(2, (rp_ns * rate + 999) // 1000)
            if rate != freq or (reg0 & 255, reg1 & 255) != (ras, rc):
                raise ValueError(f"Timing mismatch in {test} CH{channel}/F{f}")
            rows.writerow([test, channel, f, freq, rp_ns, ras_ns, f"{addr:#010x}",
                           f"{reg0:#010x}", f"{reg1:#010x}", reg0 & 255, reg1 & 255])
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", action="store_true", help="print instead of comparing")
    args = parser.parse_args()
    content = trace()
    path = Path(__file__).resolve().parents[1] / "evidence/lp5-timing.csv"
    if args.csv:
        print(content, end="")
    elif content != path.read_text(encoding="utf-8"):
        raise ValueError("Timing trace differs from its reference")
    else:
        print("OK lp5-timing.csv, two channels, four frequency groups, two replays")
