"""Capture PRO3 parameter accesses and DMEM SequenceCtrl at each PMU entry.

Uses the V0.601 ARM replay from analysis/trace.py. No hardware I/O.
The reference table is grouped by slot, not sorted by execution time.
"""

import argparse
import bisect
import csv
import io
from pathlib import Path

import check


def trace():
    t = check.load_trace()
    elf = t.compile_arm(check.LIB)
    params = check.sections(check.CONFIG / "pro3/sys_config.fex")["dram_para"]
    words = [params[key] for key in check.KEYS]
    if (words[1], words[27], words[30]) != (9, 0x325F0000, 0x65):
        raise ValueError("Expected the pinned PRO3 main group")
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["input_tpr10", "slot", "field", "input", "output",
                     "read_sites", "write_sites_and_values_in_order", "pmu_state_and_sequence"])
    for index, value in enumerate((words[27], 0x20000000, 0, 0x60000000)):
        p = words.copy()
        p[27] = value
        run = t.Replay(elf, p)
        reads = [dict() for _ in p]
        writes = [[] for _ in p]
        stages = []

        def watch(cpu, access, address, size, val, _):
            pc = cpu.reg_read(t.UC_ARM_REG_PC)
            start = run.addrs[bisect.bisect_right(run.addrs, pc) - 1]
            site = f"{run.fn[start]}+{pc-start:#x}"
            for slot in range((address-t.PAR)//4, (address-t.PAR+size-1)//4+1):
                if access == t.UC_MEM_READ:
                    reads[slot][site] = None
                else:
                    writes[slot].append(f"{site}={val:#010x}")

        def pmu(cpu, pc, size, _):
            seq = int.from_bytes(cpu.mem_read(0x0A9B0010, 2), "little")
            stages.append(f"P{run.pstate}={seq:#06x}")

        run.m.hook_add(t.UC_HOOK_MEM_READ | t.UC_HOOK_MEM_WRITE, watch,
                       begin=t.PAR, end=t.PAR+127)
        entry = run.start["dwc_ddrphy_phyinit_G_execFW"]
        run.m.hook_add(t.UC_HOOK_CODE, pmu, begin=entry, end=entry)
        run.run()
        if run.ret != 8192 or len(stages) != 4:
            raise ValueError("Unexpected PRO3 flow")
        for n in (range(32) if index == 0 else [27]):
            writer.writerow([f"{value:#010x}", n, check.KEYS[n], f"{p[n]:#010x}",
                             f"{run.out[n]:#010x}", " ".join(reads[n]), " ".join(writes[n]),
                             " ".join(stages) if n == 27 else ""])
    return buf.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", action="store_true", help="print instead of comparing")
    args = parser.parse_args()
    content = trace()
    path = Path(__file__).resolve().parents[1] / "evidence/pro3-parameters.csv"
    if args.csv:
        print(content, end="")
    elif content != path.read_text(encoding="utf-8"):
        raise ValueError("PRO3 parameter trace differs from its reference")
    else:
        print("OK pro3-parameters.csv, 32 slots and three additional TPR10 conditions")
