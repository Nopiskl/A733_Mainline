"""Verify V0.601 training inputs, result storage and the community PHY table.

Run from DDR after 'python docs/tools/fetch.py history'. This executes ARM
code with simulated replies. No ARC firmware or physical PMIC is exercised.
"""
import argparse
import bisect
import re
from collections import defaultdict
from pathlib import Path

import check
import fetch


def community():
    """Expand only 0x35 writes in the pinned pre-DMEM table.

    The two strides and loop bounds follow dram_sun60i_a733.c at 32a54a0203d7.
    Rows carry original source line numbers so each address is traceable.
    """
    rows = {}
    active = False
    for n, line in enumerate(check.TABLE.read_text(encoding="utf-8").splitlines(), 1):
        if "dram_phy_pre_dmem_regs[]" in line:
            active = True
        if not active:
            continue
        if line.startswith("};"):
            break
        m = re.search(r"\{\s*PHY_BCAST_(\w+) \| (0x\w+), 0x0035 \}", line)
        if not m:
            continue
        tag, base = m.groups()
        slices, lanes = {"AC": (2, 1), "DBYTE": (4, 1), "9LANE": (4, 9)}[tag]
        for group in range(slices):
            for lane in range(lanes):
                addr = int(base, 16) + 0x2000 * group + 0x200 * lane
                assert addr not in rows
                rows[addr] = [n, tag, group, lane if lanes > 1 else ""]
    assert len(rows) == 156
    return rows


def run_checks():
    t = check.load_trace()
    elf = t.compile_arm(check.LIB)

    class Probe(t.Replay):
        def __init__(self, params, mark=False, extension=b""):
            assert list(params) == check.KEYS
            super().__init__(elf, list(params.values()))
            self.mark = mark
            self.saved = []
            self.writes = defaultdict(list)
            self.read_slots = set()
            self.write_slots = set()
            self.m.hook_add(t.UC_HOOK_MEM_READ | t.UC_HOOK_MEM_WRITE, self.buf,
                            begin=t.PAR, end=t.PAR + 127)
            # Additional short-test addresses for non-binary capacities.
            for base in (0xA0000000, 0x70000000, 0x58000000, 0xD0000000):
                self.m.mem_map(base, 0x4000)
            if extension:
                self.m.mem_write(t.PAR + 128, extension)

        def buf(self, m, kind, a, size, val, ctx):
            slots = self.read_slots if kind == t.UC_MEM_READ else self.write_slots
            for i in range((a - t.PAR) // 4, (a - t.PAR + size - 1) // 4 + 1):
                slots.add(check.SHORT[i])

        def io(self, m, kind, a, size, val, ctx):
            if 0xA900000 <= a < 0xA9A0000:
                pc = m.reg_read(t.UC_ARM_REG_PC)
                fn = self.fn[self.addrs[bisect.bisect_right(self.addrs, pc) - 1]]
                if kind != t.UC_MEM_READ:
                    self.writes[a].append((fn, self.pstate, val))
                elif fn == "save_phy_2d_training_result":
                    self.saved.append(a)
                    if self.mark:
                        # Bit 7 must be discarded. Keep a unique low-seven-bit tag.
                        m.mem_write(a, (0x80 + len(self.saved)).to_bytes(size, "little"))
            elif self.mark and kind == t.UC_MEM_READ and a < 0xA900000:
                # V0.601 Thumb instruction loading the MRR result from bits 15:8.
                if m.reg_read(t.UC_ARM_REG_PC) == self.start["lp5_sw_mr_rd"] + 0x4A:
                    _, name, _, ch, rank, mr = self.callseq[-1]
                    assert name == "lp5_sw_mr_rd"
                    tag = {14: 0x31, 15: 0x41}[int(mr, 0)] + 2 * int(ch, 0) + int(rank, 0)
                    m.mem_write(a, (tag << 8).to_bytes(size, "little"))
            return super().io(m, kind, a, size, val, ctx)

    table = community()
    pro3 = None
    expected_save = {a for a, row in table.items() if row[0] in (208, 209)}
    assert len(expected_save) == 72
    paths = [["input", "type", "G_order", "read_count", "unread", "written",
              "tpr6_changed_addresses", "common_with_community", "saved_PHY_addresses"]]
    for board in ("cubie_a7a", "pro3", "perf1", "Rayson"):
        file = (check.WORK / (check.PART + ".fex") if board == "Rayson"
                else check.CONFIG / board / "sys_config.fex")
        for name, p in check.sections(file).items():
            if board == "pro3" and name == "dram_para":
                pro3 = p
            if p["dram_type"] != 9:
                continue
            base = Probe(p).run()
            missing = [k for k in check.SHORT if k not in base.read_slots]
            changed = None
            if board in ("cubie_a7a", "pro3"):
                assert p["dram_tpr6"] == 0x3514
                assert missing == ["para0", "mr0", "mr4", "mr5", "mr6", "tpr11", "tpr12", "tpr14"]
                assert base.write_slots == {"mr1", "mr2", "para2", "tpr10"}
                alt = Probe({**p, "dram_tpr6": 0x3414}).run()
                changed = {a for a in base.writes.keys() | alt.writes.keys()
                           if base.writes.get(a) != alt.writes.get(a)}
                assert changed == table.keys(), (board, name)
                assert set(base.saved) == expected_save and len(base.saved) == 72
                for a in changed:
                    for run, value in ((base, 0x35), (alt, 0x34)):
                        assert ("ddrphy_phyinit_C_initPhyConfigPsLoop", 0, value) in run.writes[a]
            paths.append([board + "/" + name, p["dram_type"],
                          " ".join(str(i) for i, _ in base.dmem_buffer), len(base.read_slots),
                          " ".join(missing), " ".join(sorted(base.write_slots)),
                          len(changed) if changed is not None else "",
                          len(changed & table.keys()) if changed is not None else "",
                          len(base.saved)])
    assert len(paths) == 9 and sum(r[6] == 156 for r in paths[1:]) == 6

    assert pro3 is not None
    marked = Probe(pro3, mark=True).run()
    ext = bytes(marked.m.mem_read(t.PAR + 128, 80))
    assert sorted(ext[:72]) == list(range(1, 73))
    assert ext[72:] == bytes.fromhex("31 32 33 34 41 42 43 44")
    assert not marked.write_slots.intersection({"mr12", "mr14", "tpr6"})
    assert set(marked.saved) == expected_save

    branches = [["TPR1_bit31", "TPR10_bit29", "TPR10_bit31", "MR14_slot_read",
                 "save_calls", "P1_MR14_15", "P2_MR14_15", "P3_MR14_15", "P0_MR14_15"]]
    default = bytes([pro3["dram_mr14"]] * 8)
    for flag31, flag29, high in [(0, 1, 0), (0, 0, 0), (1, 1, 0), (1, 0, 0), (1, 0, 1)]:
        args = {
            **pro3,
            "dram_tpr1": flag31 << 31,
            "dram_tpr10": 0x125F0000 | (flag29 << 29) | (high << 31),
        }
        trial = Probe(args, extension=ext).run()
        assert [i for i, _ in trial.dmem_buffer] == [1, 2, 3, 0]
        msg = [d[0x76:0x7E] for i, d in trial.dmem_buffer]
        saved = sum(r[1] == "save_phy_2d_training_result" for r in trial.callseq)
        assert saved == int(flag29 and not flag31)
        assert ("mr14" in trial.read_slots) == bool(flag31 or flag29)
        expected = [default if flag31 or flag29 else bytes(8)] * 4
        if flag31 and not flag29:
            expected[-1] = ext[72:76] * 2 if high else ext[72:]
            if not high:
                for i, addr in enumerate(marked.saved, 1):
                    assert trial.writes[addr][-1][2] & 0x7F == i
        assert msg == expected
        branches.append([flag31, flag29, high, int("mr14" in trial.read_slots), saved,
                         *(d.hex(" ") for d in msg)])

    mapping = [["ARM_address", "table_line", "broadcast", "slice", "lane",
                "P0_baseline", "P0_variant", "PRO3_synthetic_tag", "PRO3_buf_offset"]]
    for addr, row in sorted(table.items()):
        tag = marked.saved.index(addr) + 1 if addr in expected_save else None
        mapping.append([f"0x{addr:08x}", *row, "0x35", "0x34", tag or "",
                        hex(128 + ext[:72].index(tag)) if tag else ""])
    return {"training-paths.csv": paths, "training-mr14.csv": branches, "tpr6.csv": mapping}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="create a new directory instead of comparing")
    args = parser.parse_args()
    if not __debug__:
        parser.error("run without -O")
    fetch.check("history")
    tables = run_checks()
    if args.export:
        args.export.mkdir(parents=True, exist_ok=False)
    for name, rows in tables.items():
        expected = check.csv_text(rows)
        if args.export:
            (args.export / name).write_text(expected, encoding="utf-8-sig", newline="\n")
        else:
            assert expected == (check.DOC / "evidence" / name).read_text(encoding="utf-8-sig"), name
        print("OK", name, len(rows) - 1, "rows")
