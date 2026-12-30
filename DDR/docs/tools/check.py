"""Read-only A733 handoff checks. Optional export creates a new directory only."""

import argparse
import bisect
import csv
import hashlib
import importlib.util
import io
import re
import shutil
import subprocess
import sys
import tempfile

import fetch
from pathlib import Path

DOC = Path(__file__).resolve().parents[1]
ROOT = DOC.parent
AW = fetch.INPUTS
AN = ROOT / "analysis"
BSP = AW / "bsp/u-boot-aw2501"
CONFIG = BSP / "device-a733/configs"
PART = "RS1G32LO5D2FDB-31BT"
WORK = ROOT / "work"
LIB = BSP / "dramlib/sun60iw2p1/spl_libdram/libdram"
TABLE = AW / "upstream/u-boot-a733/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h"
KEYS = [
    "dram_" + k
    for k in (
        "clk type dx_odt dx_dri ca_dri para0 para1 para2 mr0 mr1 mr2 mr3 mr4 mr5 mr6 "
        "mr11 mr12 mr13 mr14 mr16 mr17 mr22 tpr0 tpr1 tpr2 tpr3 tpr6 tpr10 tpr11 tpr12 tpr13 tpr14"
    ).split()
]
SHORT = [k[5:] for k in KEYS]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sections(path):
    # Only the numbered/un-numbered DRAM groups, never commented samples.
    section = None
    result = {}
    for n, raw in enumerate(path.read_bytes().decode("utf-8-sig", "replace").splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        if line.startswith("["):
            section = line[1:-1] if re.fullmatch(r"\[dram_para[0-9]*\]", line) else None
            if section:
                if section in result:
                    raise ValueError(f"{path}:{n} duplicate section")
                result[section] = {}
        elif section:
            key, _, value = line.partition("=")
            key = key.strip()
            if key in result[section]:
                raise ValueError(f"{path}:{n} duplicate {key}")
            result[section][key] = int(value.strip(), 0)
    return result


def csv_text(rows):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(rows)
    return buf.getvalue()


def matrix(history):
    if history:
        groups = {}
        for board in ("cubie_a7a", "perf1", "pro3"):
            path = CONFIG / board / "sys_config.fex"
            for name, values in sections(path).items():
                if values.get("dram_type") == 9:
                    assert list(values) == KEYS, (path, name)
                    groups[f"{board}/{name}"] = list(values.values())
    else:
        with (DOC / "evidence/matrix.csv").open(encoding="utf-8-sig") as stream:
            snapshot = list(csv.DictReader(stream))
        groups = {
            key: [int(r[key], 0) for r in snapshot] for key in snapshot[0] if "/" in key
        }
    assert len(groups) == 7, list(groups)
    tables = []
    for suffix in [".fex", "-no-comments.fex"]:
        parsed = sections(WORK / (PART + suffix))
        assert list(parsed) == ["dram_para"] and list(parsed["dram_para"]) == KEYS, suffix
        tables.append(list(parsed["dram_para"].values()))
    values = tables[0]
    assert values == tables[1], "Rayson FEX pair differs"
    base = groups["cubie_a7a/dram_para7"]
    diff = {k: v for k, old, v in zip(SHORT, base, values) if old != v}
    assert diff == dict(clk=1800, tpr2=0, tpr3=0x3200, tpr13=0x61), diff
    groups["Rayson"] = values
    rows = [["index", "buf_offset", "field", *groups]]
    for i, key in enumerate(KEYS):
        rows.append([i, hex(i * 4), key, *(f"0x{g[i]:08x}" for g in groups.values())])
    print("OK FEX pair: 32 words, 7 BSP LP5 groups, 4 differences vs A7A group 7")
    return values, csv_text(rows)


def archive_inputs():
    with (AN / "inputs.csv").open(encoding="utf-8-sig") as fd:
        files = list(csv.DictReader(fd))
    assert len(files) == 7
    for row in files:
        path = AW / row["file"]
        assert digest(path) == row["sha256"], path
    print("OK 7 archived binary hashes")
    return [AW / r["file"] for r in files]


def rebuild_archive(files):
    # Keep the original *.csv, *.log and entry_evidence.txt untouched.
    sources = (
        files
        + [ROOT / "references/observed.csv"]
        + [
            TABLE,
            CONFIG / "cubie_a7a/sys_config.fex",
            BSP / "spl-pub/board/a733/libsun60iw2p1_sdcard.a",
            AN / "verify.py",
            AN / "trace.py",
            AN / "bsp_boot0/verify_bsp.py",
        ]
    )
    with tempfile.TemporaryDirectory() as temp:
        dest = Path(temp)
        for src in sources:
            dst = dest / src.relative_to(AW if src.is_relative_to(AW) else ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        run = dest / "analysis"
        for script in ["verify.py", "trace.py", "bsp_boot0/verify_bsp.py"]:
            args = [sys.executable, "-B", str(run / script)]
            subprocess.run(args, check=True, cwd=dest)
        old = {
            p.relative_to(AN)
            for p in AN.rglob("*")
            if p.suffix in (".csv", ".txt", ".log") and p.name != "requirements.txt"
        }
        new = {p.relative_to(run) for p in run.rglob("*") if p.suffix in (".csv", ".txt", ".log")}
        assert old <= new, ("missing output", old - new)

        def content(path):
            return path.read_text(encoding="utf-8-sig")

        delta = [str(p) for p in sorted(new) if p not in old or content(AN / p) != content(run / p)]
        assert not delta, ("archive differs", delta)
        print(f"OK {len(old)} historical outputs reproduced in temporary directory")


def load_trace():
    spec = importlib.util.spec_from_file_location("a733_trace", AN / "trace.py")
    t = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(t)
    return t


def replay(values, sweep):
    t = load_trace()
    elf = t.compile_arm(LIB)

    class Probe(t.Replay):
        def __init__(self, params, fail=False):
            super().__init__(elf, params, fail=fail)
            self.reads = [set() for k in KEYS]
            self.csr = {}
            self.remap = {}
            self.m.hook_add(t.UC_HOOK_MEM_READ, self.observe, begin=t.PAR, end=t.PAR + 127)
            # The 3 GiB short test accesses base + 1536 MiB.
            self.m.mem_map(0xA0000000, 0x4000)

        def site(self, m):
            pc = m.reg_read(t.UC_ARM_REG_PC)
            base = self.addrs[bisect.bisect_right(self.addrs, pc) - 1]
            return self.fn[base], pc - base

        def observe(self, m, kind, addr, size, val, ctx):
            fn, off = self.site(m)
            for i in range((addr - t.PAR) // 4, (addr + size - 1 - t.PAR) // 4 + 1):
                self.reads[i].add((fn, off))

        def io(self, m, kind, a, s, val, ctx):
            if kind != t.UC_MEM_READ and 0xA900000 <= a < 0xA9A0000:
                fn, _ = self.site(m)
                word = (a - 0xA900000) // 2
                if fn == "ddrphy_phyinit_C_initPhyConfigPsLoop":
                    self.csr[(self.pstate, word)] = val
                if fn == "mctl_phy_set_data_remapping":
                    self.remap[(self.pstate, word)] = val
            return super().io(m, kind, a, s, val, ctx)

    def run(fail=False, **settings):
        v = values.copy()
        for name, value in settings.items():
            v[SHORT.index(name)] = value
        return Probe(v, fail).run()

    base = run()
    assert (base.ret, base.inits, base.gcount, len(base.dfs)) == (4096, 1, 1, 0)
    assert base.out[7] == 0x10000001 and base.out[27] == 0x125F0000
    assert [SHORT[i] for i, r in enumerate(base.reads) if not r] == [
        "para0",
        "mr0",
        "mr4",
        "mr5",
        "mr6",
        "tpr2",
        "tpr11",
        "tpr12",
        "tpr14",
    ]
    assert base.out[9:11] == [0x80, 0x88]
    assert [line.split()[1:3] for line in base.log if line.startswith("set_ddr_voltage_ext:")] == [
        ["dcdc7", "1080"],
        ["eldo1", "1080"],
        ["dcdc6", "500"],
    ]
    ps, d = base.dmem_buffer[0]
    assert ps == 0 and d[6:9] == bytes.fromhex("10 0e 04")
    assert d[0x10:0x12] == bytes.fromhex("5f 12")
    assert d[0x24:0x26] == d[0x3F:0x41] == bytes([16, 1])
    assert d[0x76:0x7E] == bytes([0x34] * 8)
    assert d[0x82:0x86] == bytes.fromhex("06 2e 06 2e")
    names = (
        "MSTR0",
        "ADDRMAP3",
        "ADDRMAP4",
        "ADDRMAP5",
        "ADDRMAP7",
        "RFMMOD0",
        "RFSHSET1TMG1",
        "RFSHSET1TMG2",
    )
    expected = (
        0x01081008,
        0x003F0909,
        0x101,
        0x1F020202,
        0x1F1F0808,
        0x0A090E01,
        0x00AB00AB,
        0x04290000,
    )
    regs = [["channel", "register", "address", "last_ARM_write", "function", "offset"]]
    for ch in ("CH0", "CH1"):
        for name, value in zip(names, expected):
            row = [
                e
                for e in base.events
                if e[4] == "W" and e[9] in (ch, ch + "/F0") and name in e[11:13]
            ][-1]
            assert int(row[7], 0) == value, row
            regs.append([ch, name, row[6], row[7], row[1], row[2]])
    slots = [["field", "offset", "input", "output", "read_sites_function_plus_thumb_offset"]]
    for i, sites in enumerate(base.reads):
        slots.append(
            [
                KEYS[i],
                hex(i * 4),
                hex(values[i]),
                hex(base.out[i]),
                " ".join(f"{fn}+{off:#x}" for fn, off in sorted(sites)),
            ]
        )
    mr = [["MR", "DMEM_byte_offset", "P0_before_G_bytes"]]
    for i, n in enumerate(
        [1, 2, 3, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 24, 25, 26, 27, 28]
    ):
        start = 0x5A + i * 4
        mr.append([n, hex(start), d[start : start + 4].hex(" ")])
    bad = run(fail=True)
    assert bad.ret == 0 and bad.gcount == 1 and not bad.dfs
    assert not any(
        s.startswith(("mctl_dfi_init(", "save_phy_2d_training_result(")) for s in bad.log
    )
    print("OK V0.601 ARM replay: P0 only, 4096 MiB (mocked PMU), failure 0xff -> 0")
    result = {
        "reads.csv": csv_text(slots),
        "dmem.csv": csv_text(mr),
        "controller.csv": csv_text(regs),
    }
    if not sweep:
        return result

    changes = [
        [
            "case",
            "return_MiB",
            "G_Pstate_rate",
            "DFS_slots",
            "save_calls",
            "tpr10_out",
            "voltage_requests_mV",
            "DMEM_before_first_G_changed_offsets_first_16",
            "common_P0_CSR_changed",
            "common_P0_DQ_mapping_changed",
        ]
    ]

    def compare(a, b):
        return sum(a[k] != b[k] for k in a.keys() & b.keys() if k[0] == 0)

    def record(name, other):
        rates = [f"P{state}={int.from_bytes(h[6:8], 'little')}" for state, h in other.dmem_buffer]
        save = sum(s.startswith("save_phy_2d_training_result(") for s in other.log)
        rails = [
            s.split()[1] + "=" + s.split()[2]
            for s in other.log
            if s.startswith("set_ddr_voltage_ext:")
        ]
        offsets = [hex(j) for j, (a, b) in enumerate(zip(d, other.dmem_buffer[0][1])) if a != b]
        changes.append(
            [
                name,
                other.ret,
                " ".join(rates),
                len(other.dfs),
                save,
                hex(other.out[27]),
                " ".join(rails),
                " ".join(offsets[:16]),
                compare(base.csr, other.csr),
                compare(base.remap, other.remap),
            ]
        )

    record("base", base)
    record("first_reply=0xff", bad)
    tests = [(SHORT[i], values[i] ^ 1) for i in range(8, 22)]
    tests += [
        ("clk", 2400),
        ("tpr0", 0),
        ("tpr0", 0x14040),
        ("tpr1", 0x80000000),
        ("tpr2", 0x11080503),
        ("tpr3", 0),
        ("tpr3", 0x3800),
        ("tpr3", 0x13200),
        ("tpr3", 0x103200),
        ("tpr6", 0x3515),
        ("tpr6", 0x3414),
        ("tpr10", 0x325B0000),
        ("tpr10", 0x20000000),
        ("tpr10", 0x125F0000),
        ("tpr10", 0x725F0000),
        ("tpr11", 1),
        ("tpr12", 1),
        ("tpr13", 0x41),
        ("tpr13", 0x21),
        ("tpr13", 0x10061),
        ("tpr13", 0x20061),
        ("tpr13", 0x40061),
        ("tpr14", 1),
    ]
    for key, val in tests:
        record(f"{key}={val:#x}", run(**{key: val}))
    record("tpr13=0x65 tpr2=0x11080503", run(tpr13=0x65, tpr2=0x11080503))
    result["changes.csv"] = csv_text(changes)
    bits = [["field", "bit_flipped", "P0_CSR_count", "word:old>new"]]
    for key in SHORT[2:5]:
        mask = 0
        for bit in range(32):
            y = run(**{key: values[SHORT.index(key)] ^ (1 << bit)})
            assert base.csr.keys() == y.csr.keys()
            diffs = [
                f"{k[1]:#x}:{v:#x}>{y.csr[k]:#x}"
                for k, v in sorted(base.csr.items())
                if k[0] == 0 and y.csr[k] != v
            ]
            bits.append([key, bit, len(diffs), " ".join(diffs)])
            if diffs:
                mask |= 1 << bit
        assert mask == (0xFF030F0F if key == "ca_dri" else 0x0F0F0F0F), (key, hex(mask))
        print(f"OK C PsLoop {key} observed mask {mask:#010x}", flush=True)
    result["phy-bits.csv"] = csv_text(bits)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--replay", action="store_true", help="Rayson success and failure")
    ap.add_argument("--sweep", action="store_true", help="include 96 DX/CA bits and MR/TPR cases")
    ap.add_argument(
        "--history", action="store_true", help="also regenerate historical reports in TEMP"
    )
    ap.add_argument(
        "--export", type=Path, help="create a new evidence folder instead of comparing CSV"
    )
    args = ap.parse_args()
    if not __debug__:
        ap.error("checks need assertions, run without -O")
    if args.history:
        fetch.check("history")
    elif args.replay or args.sweep:
        fetch.check("replay")
    values, text = matrix(args.history)
    data = {"matrix.csv": text}
    if args.replay or args.sweep:
        data.update(replay(values, args.sweep))
    if args.history:
        rebuild_archive(archive_inputs())
    if args.export:
        args.export.mkdir(parents=True, exist_ok=False)
        for name, text in data.items():
            (args.export / name).write_text(text, encoding="utf-8-sig", newline="\n")
        print("Created", args.export)
    else:
        for name, text in data.items():
            assert text == (DOC / "evidence" / name).read_text(encoding="utf-8-sig"), name
        print(f"OK {len(data)} evidence file(s) matched")


if __name__ == "__main__":
    main()
