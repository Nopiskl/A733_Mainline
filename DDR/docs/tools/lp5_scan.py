"""Trace V0.601 LPDDR5 scan attempts and the point at which failures propagate.

Run from DDR with the pinned history inputs and the normal analysis dependencies.
All status, aliasing and data errors in this trace are synthetic.
"""

import argparse
import csv
import io
from pathlib import Path

import check

CASES = (
    # case, TPR13, first PMU fails, alias two test windows, corrupt test word
    ("fixed",         0x0065, False, False, False),
    ("fixed_pmu_err", 0x0065, True,  False, False),
    ("scan_retry",    0x0064, True,  True,  False),
    ("scan",          0x0064, False, True,  False),
    ("size_only",     0x4064, False, True,  False),
    ("test_err",      0x0065, False, False, True),
)


def trace():
    t = check.load_trace()
    elf = t.compile_arm(check.LIB)
    values = check.sections(check.CONFIG / "cubie_a7a/sys_config.fex")["dram_para2"]
    words = [values[k] for k in check.KEYS]
    if (words[0], words[1], words[6], words[7], words[30]) != (1800, 9, 0xa10a, 0x1001, 0x65):
        raise ValueError("Expected the AW2501 Cubie A7A LPDDR5 group 2")

    class Scan(t.Replay):
        def __init__(self, params, fail, alias, corrupt):
            self.corrupt = corrupt
            self.flipped = False
            super().__init__(elf, params, fail=fail, alias=alias)

        def dram(self, m, kind, addr, size, v, ctx):
            super().dram(m, kind, addr, size, v, ctx)
            pc = m.reg_read(t.UC_ARM_REG_PC)
            if (self.corrupt and not self.flipped and kind == t.UC_MEM_READ and
                    addr == 0x40000000 and pc in self._test_reads):
                m.mem_write(addr, bytes([m.mem_read(addr, 1)[0] ^ 1]))
                self.flipped = True

        @property
        def _test_reads(self):
            start = self.start["dramc_simple_wr_test"]
            return range(start, start + 0x74)

    output = io.StringIO()
    rows = csv.writer(output, lineterminator="\n")
    rows.writerow(["case", "input_tpr13", "first_pmu_error", "synthetic_alias", "test_bit_flip",
                   "core_entry", "para1", "para2", "tpr13", "pstates_this_attempt",
                   "total_pmu_runs", "save_calls", "return_MiB", "final_para2", "final_tpr13"])
    for name, tpr13, fail, alias, corrupt in CASES:
        p = words.copy()
        p[30] = tpr13
        run = Scan(p, fail, alias, corrupt).run()
        states = []
        saves = 0
        for _, fn, arg0, *_ in run.callseq:
            if fn == "mctl_core_init":
                states.append([])
            elif fn == "dwc_ddrphy_phyinit_G_execFW":
                states[-1].append(str(int(arg0, 16)))
            elif fn == "save_phy_2d_training_result":
                saves += 1
        if run.flipped != corrupt or len(states) != len(run.params):
            raise ValueError(f"{name}: unexpected execution path")
        for n, (params, ps) in enumerate(zip(run.params, states), 1):
            rows.writerow([name, hex(tpr13), int(fail), int(alias), int(run.flipped),
                           n, hex(params[6]), hex(params[7]), hex(params[30]), " ".join(ps),
                           run.gcount, saves, run.ret, hex(run.out[7]), hex(run.out[30])])
    return output.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", action="store_true", help="print instead of comparing")
    args = parser.parse_args()
    content = trace()
    path = Path(__file__).resolve().parents[1] / "evidence/lp5-scan.csv"
    if args.csv:
        print(content, end="")
    elif content != path.read_text(encoding="utf-8"):
        raise ValueError("Trace differs from lp5-scan.csv")
    else:
        print("OK lp5-scan.csv, six simulated LPDDR5 starts")
