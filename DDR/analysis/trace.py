"""Replay A733 libdram ARM host in Unicorn. No physical I/O, no real PMU or RAM model."""

import csv, io, re, struct, subprocess, tempfile, bisect
from pathlib import Path
from collections import Counter, defaultdict
from elftools.elf.elffile import ELFFile
from unicorn import (
    Uc,
    UC_ARCH_ARM,
    UC_MODE_THUMB,
    UC_HOOK_MEM_READ,
    UC_HOOK_MEM_WRITE,
    UC_HOOK_CODE,
    UC_MEM_READ,
)
from unicorn.arm_const import (
    UC_ARM_REG_PC,
    UC_ARM_REG_SP,
    UC_ARM_REG_LR,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BSP = ROOT / "bsp/u-boot-aw2501"
LIB = BSP / "dramlib/sun60iw2p1/spl_libdram/libdram"
RAD = ROOT / "radxa/u-boot-dlan17/allwinner-dramlib/sun60iw2p1/spl_libdram/libdram"
ARGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
PAR = 0x300000
END = 0x380000


def hx(v):
    return f"0x{v:08x}"


def csvfile(name, cols, rows):
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols.split())
        w.writerows(rows)


def csvread(p):
    with p.open(encoding="utf-8-sig", errors="replace", newline="") as f:
        return list(csv.DictReader(f))


# Only annotate offsets seen in the archived MMIO and DFS traces.
# Names and source locations are historical annotations, not measured values.
NOTES = {int(r["offset"], 0): r for r in csvread(HERE.parent / "references/observed.csv")}
REG = {k: r for k, r in NOTES.items() if r["Register"]}
GEN = defaultdict(set)
for off, note in NOTES.items():
    if note["generic"]:
        GEN[off].update(note["generic"].split("/"))


def identify(a):
    for ch, base in enumerate((0xA100000, 0xA500000)):
        if 0 <= a - base < 0x400000:
            bank, off = divmod(a - base, 0x100000)
            if bank and off >= 0x10000:
                continue
            rec = REG.get(off, {})
            area = f"CH{ch}" + (f"/F{bank}" if off < 0x10000 else "")
            return (
                area,
                hex(off),
                rec.get("Register", ""),
                "/".join(sorted(GEN[off])),
                rec.get("C_Offset", ""),
            )
    return ("PHY" if a >= 0xA900000 else "SoC", "", "", "", "")


def params(key):
    s = (BSP / "device-a733/configs/cubie_a7a/sys_config.fex").read_bytes().decode("latin1")
    t = s.split("[" + key + "]", 1)[1].split("[", 1)[0]
    items = re.findall(r"(?m)^\s*(dram_\w+)\s*=\s*(0[xX][\da-fA-F]+|\d+)", t)
    keys = [k for k, v in items]
    assert len(items) == 32 and [keys[i] for i in (0, 1, 6, 7, 24, 27, 30)] == [
        "dram_clk",
        "dram_type",
        "dram_para1",
        "dram_para2",
        "dram_tpr2",
        "dram_tpr10",
        "dram_tpr13",
    ]
    return keys, [int(v, 0) for k, v in items]


def compile_arm(lib):
    # Relocate the original Thumb sections with the ARM toolchain. BSP calls are stubs.
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        (tmp / "external.c").write_text(
            """
int printf(const char *s, ...) {return 0;}
int set_ddr_voltage_ext(const char *name,int mv,int flag){return 0;}
void sunxi_smc_en_with_glitch_workaround(void){}
void udelay(unsigned int n){}
void *memset(unsigned char *p,int x,unsigned n){for(unsigned i=0;i<n;i++)p[i]=x;return p;}
void *memcpy(unsigned char *p,const unsigned char*q,unsigned n){for(unsigned i=0;i<n;i++)p[i]=q[i];return p;}
"""
        )
        subprocess.run(
            [
                "arm-none-eabi-gcc",
                "-mthumb",
                "-mcpu=cortex-a7",
                "-mfloat-abi=soft",
                "-Os",
                "-nostdlib",
                "-ffreestanding",
                "-fno-short-enums",
                "-Wl,-z,noexecstack,-e,init_DRAM,-Ttext=0x100000,-Tdata=0x200000",
                "external.c",
                str(lib),
                "-lgcc",
                "-o",
                "host.elf",
            ],
            cwd=tmp,
            check=True,
        )
        return ELFFile(io.BytesIO((tmp / "host.elf").read_bytes()))


class Replay:
    def __init__(self, elf, para, fail=False, alias=False, inject=None):
        m = self.m = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        m.mem_map(0x100000, 0x300000)
        m.mem_map(0x2000000, 0x200000)
        m.mem_map(0x3000000, 0x100000)
        m.mem_map(0x7000000, 0x100000)
        m.mem_map(0xA000000, 0x1000000)
        for seg in elf.iter_segments():
            if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
                m.mem_write(seg["p_vaddr"], seg.data())
        self.fn = {
            s["st_value"] & ~1: s.name
            for s in elf.get_section_by_name(".symtab").iter_symbols()
            if s["st_info"]["type"] == "STT_FUNC" and s["st_size"]
        }
        self.addrs = sorted(self.fn)
        self.start = {n: k for k, n in self.fn.items()}
        self.log = []
        self.events = []
        self.phy = Counter()
        self.pstate = "-"
        self.seen = Counter()
        self.fail = fail
        self.alias = alias
        self.inject = inject
        self.gcount = 0
        self.seq = 0
        self.ram = Counter()
        self.p = para.copy()
        self.dfs = []
        self.probes = []
        self.params = []
        self.inits = 0
        self.phy_addresses = defaultdict(list)
        self.dmem_buffer = []
        self.callseq = []
        m.mem_write(PAR, struct.pack("<32I", *para))
        for addr in self.addrs:
            if not self.fn[addr].startswith("__") and self.fn[addr] not in (
                "memcpy",
                "memset",
                "udelay",
            ):
                m.hook_add(UC_HOOK_CODE, self.enter, begin=addr, end=addr)
        m.hook_add(UC_HOOK_MEM_WRITE | UC_HOOK_MEM_READ, self.io, begin=0x2000000, end=0xAFFFFFF)
        m.hook_add(UC_HOOK_MEM_WRITE | UC_HOOK_MEM_READ, self.dram, begin=0x40000000, end=0xFFFFFFFF)

    def enter(self, m, addr, size, _):
        name = self.fn[addr]
        a, b, c, d = [m.reg_read(r) for r in ARGS]
        self.callseq.append([self.seq, name, *[hx(reg) for reg in (a, b, c, d)]])
        if name == "mctl_core_init":
            self.inits += 1
            self.pstate = "-"
            self.params.append(struct.unpack("<32I", m.mem_read(PAR, 128)))
        if name == "dfs_cmd_cfg":
            self.dfs.append([len(self.dfs), a, b, hex(c), hx(d), *identify(0xA100000 + c)[2:4]])
        if name == "dwc_ddrphy_phyinit_G_execFW":
            self.dmem_buffer.append((self.pstate, bytes(m.mem_read(0xA9B0000, 0x10000))))
        if name == "printf" or name == "set_ddr_voltage_ext":
            fmt = bytes(m.mem_read(a, 170)).split(b"\0")[0].decode("ascii", "replace").strip()
            if name == "printf":
                args = [b, c, d, int.from_bytes(m.mem_read(m.reg_read(UC_ARM_REG_SP), 4), "little")]
                if "%s" in fmt:
                    args[0] = bytes(m.mem_read(b, 30)).split(b"\0")[0].decode()
                fmt = fmt % tuple(args[: len(re.findall(r"%[dxsu]", fmt))])
            else:
                fmt += f" {b} mV enable={c}"
            self.log.append(f"{name}: {fmt}")
        else:
            if name == "ddrphy_phyinit_C_initPhyConfigPsLoop":
                self.pstate = a
            if name == "dwc_ddrphy_phyinit_G_execFW":
                self.gcount += 1
            if name == "mctl_dfi_init":
                self.pstate = "-"
            self.log.append(f"{name}({a:#x}, {b:#x}, {c:#x}, {d:#x})")

    def dram(self, m, kind, a, s, v, _):
        self.ram[("R" if kind == UC_MEM_READ else "W", a & ~0x3FFF)] += 1
        pc = m.reg_read(UC_ARM_REG_PC)
        if self.alias and kind == UC_MEM_READ and 0 <= pc - self.start["auto_scan_dram_size"] < 0x23A:
            d = a - 0x40000000
            if d % 64 == 0:
                self.probes.append(hex(d))
            if (d & ~63) in (0x1000, 0x8000000):
                m.mem_write(a, bytes(m.mem_read(0x40000000 + (d % 64), s)))

    def io(self, m, kind, a, s, v, _):
        self.seq += 1
        pc = m.reg_read(UC_ARM_REG_PC)
        fa = self.addrs[bisect.bisect_right(self.addrs, pc) - 1]
        fn = self.fn[fa]
        read = kind == UC_MEM_READ
        act = "R" if read else "W"
        mock = ""
        if read:
            v = int.from_bytes(m.mem_read(a, s), "little")
            k = (pc, a)
            self.seen[k] += 1
            if self.seen[k] > 10000:
                raise RuntimeError(f"poll {fn}+{pc-fa:x} {a:x}={v:x}")
            off = a - (0xA510000 if a >= 0xA510000 else 0xA110000)
            if a == 0x02002020 and fn == "_ccm_set_pll_ddr_clk" and v & 0x20000000:
                v |= 1 << 28
                mock = "PLL lock"
            elif a == 0x0AAA0008 and fn.endswith("G_execFW"):
                v = int(pc - fa >= 0x40)
                mock = "mailbox status"
            elif a in (0xAAA0064, 0xAAA0068) and fn.endswith("G_execFW"):
                v = (0xFF if self.fail and self.gcount == 1 else 7) if a == 0xAAA0064 else 0
                mock = "PMU reply"
            elif self.inject and fn == "mctl_com_set_channel_timing_after_phy" and a == self.inject[0]:
                v = self.inject[1]
                mock = "synthetic DMEM"
            elif off == 0xB88:
                v = 0x36000000
                mock = "queues/pipes empty"
            elif off == 0xC84:
                v = int.from_bytes(m.mem_read(a - 4, 4), "little") & 1
                mock = "SWCTL ack"
            elif off in (0x514, 0x14):
                v = 1
                mock = "ready"
            elif off == 0x80 and v >> 31:
                v &= 0x7FFFFFFF
                mock = "MR done"
            if mock:
                m.mem_write(a, v.to_bytes(s, "little"))
        if a >= 0xA900000:
            self.phy[(fn, self.pstate, act, s)] += 1
            self.phy_addresses[(fn, self.pstate, act, s)].append(a)
            if (
                a not in (0xAAA0000, 0xAAA0132, 0xAAA0062, 0xAAA0066, 0xAAA0008, 0xAAA0064, 0xAAA0068)
                and fn != "mctl_com_set_channel_timing_after_phy"
            ):
                return
        self.events.append(
            [self.seq, fn, hex(pc - fa), self.pstate, act, s, hx(a), hx(v), mock, *identify(a)]
        )

    def run(self):
        m = self.m
        m.mem_map(0x40000000, 0x100000)
        for i in range(20, 32):
            m.mem_map(0x40000000 + (1 << i), 0x4000)
        for reg, v in (
            (ARGS[0], 0),
            (ARGS[1], PAR),
            (UC_ARM_REG_SP, 0x37FFF0),
            (UC_ARM_REG_LR, END | 1),
        ):
            m.reg_write(reg, v)
        try:
            m.emu_start(self.start["init_DRAM"] | 1, END, count=7000000)
            assert m.reg_read(UC_ARM_REG_PC) == END, "instruction limit"
        except Exception:
            pc = m.reg_read(UC_ARM_REG_PC)
            fa = self.addrs[bisect.bisect_right(self.addrs, pc) - 1]
            print(
                "at",
                self.fn[fa],
                hex(pc - fa),
                self.log[-6:],
                self.events[-2:],
                self.seen.most_common(3),
            )
            raise
        self.out = list(struct.unpack("<32I", m.mem_read(PAR, 128)))
        self.ret = m.reg_read(ARGS[0])
        return self


def ch_writes(x):
    d = defaultdict(list)
    for row in x.events:
        if row[4] == "W" and row[9].startswith("CH0"):
            d[int(row[6], 0)].append(row[7])
    return d


def field_names():
    out = defaultdict(list)
    # Candidate fields for the nine changes observed in the feedback experiments.
    out["RANKTMG0"] = [(0, 8, "diff_rank_rd_gap"), (8, 8, "diff_rank_wr_gap")]
    out["RANKTMG1"] = [(8, 8, "rd2wr_dr"), (0, 8, "wr2rd_dr")]
    out["DRAMSET1TMG2"] = [(8, 8, "rd2wr"), (0, 8, "wr2rd")]
    out["DRAMSET1TMG24"] = [(16, 8, "rd2wr_s")]
    out["DRAMSET1TMG9"] = [(0, 8, "wr2rd_s")]
    out["DFITMG1"] = [(16, 5, "dfi_t_wrdata_delay")]
    return out


def different_fields(fields, reg, before, after):
    result = []
    for j, n, name in fields[reg]:
        lo = (before >> j) & ((1 << n) - 1)
        hi = (after >> j) & ((1 << n) - 1)
        if lo != hi:
            result.append(f"{name}[{j+n-1}:{j}] {lo}->{hi}")
    return " / ".join(result)


def dump_details(x, prefix):
    csvfile(
        prefix + "_mmio.csv",
        "seq function fn_offset last_pstate op bytes physical_address value simulated_input area normalized_offset DDR54_instance generic_map DDR54_C_offset",
        x.events,
    )
    csvfile(prefix + "_calls.csv", "after_mmio_seq function r0 r1 r2 r3", x.callseq)
    csvfile(
        prefix + "_phy.csv",
        "function last_pstate op bytes count min_addr max_addr unique_addresses",
        [(*k, len(v), hx(min(v)), hx(max(v)), len(set(v))) for k, v in x.phy_addresses.items()],
    )


def compare_tables(x):
    # Compare only first programmed value, not writes to a live chip.
    table = (ROOT / "upstream/u-boot-a733/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h").read_text(
        encoding="utf-8"
    )
    txt = table.split("dram_umctl2_ch_regs[]", 1)[1].split("};", 1)[0]
    aw = {}
    for row in x.events:
        if row[4] == "W" and row[9].startswith("CH0"):
            aw.setdefault(int(row[6], 0), row[7])
        if row[1] == "ddrphy_phyinit_C_initPhyConfig":
            break
    rows = []
    for a, b in re.findall(r"\{\s*(0x[\da-f]+),\s*(0x[\da-f]+)\s*\}", txt):
        addr, val = int(a, 0), int(b, 0)
        first = addr not in {r[0] for r in rows}
        inst, gen = identify(addr)[2:4]
        match = (
            "repeat"
            if not first
            else "not seen" if addr not in aw else "same" if aw[addr] == hx(val) else "different"
        )
        rows.append([addr, inst or gen, hx(val), aw.get(addr, ""), match])
    csvfile(
        "community_table.csv",
        "address name community_raw_entry AW_first_write comparison",
        [[hx(r[0]), *r[1:]] for r in rows],
    )
    print("community raw table", Counter(r[-1] for r in rows))


def main():
    elf = compile_arm(LIB)
    newer = compile_arm(RAD)
    keys, lp5 = params("dram_para2")
    lp4 = params("dram_para10")[1]

    def change(p, i, mask):
        altered = p.copy()
        altered[i] ^= mask
        return altered

    runs = [
        ("lp5", "dram_para2", elf, lp5, {}, 8192),
        ("lp5_2400", "dram_para", elf, params("dram_para")[1], {}, 4096),
        ("lp4_fixed", "dram_para10 / bit0 set", elf, change(lp4, 30, 1), {}, 8192),
        (
            "lp4_scan",
            "dram_para10 / synthetic rank failure and aliasing",
            elf,
            lp4,
            dict(fail=True, alias=True),
            1024,
        ),
        ("one_freq", "dram_para2 / tpr13 bit2 clear", elf, change(lp5, 30, 4), {}, 8192),
        ("no_save", "dram_para2 / tpr10 bit29 clear", elf, change(lp5, 27, 1 << 29), {}, 8192),
        ("fail", "dram_para2 / first PMU result 0xff", elf, lp5, dict(fail=True), 0),
        ("one_channel", "dram_para2 / tpr13 bit6 clear", elf, change(lp5, 30, 0x40), {}, 4096),
        ("divisor", "dram_para2 / tpr2 byte1=0x0b", elf, change(lp5, 24, 0x0E00), {}, 8192),
        ("size_override", "dram_para2 / para2=0x90001001", elf, change(lp5, 7, 0x90000000), {}, 4096),
        ("three_quarters", "dram_para2 / tpr13 bit16 set", elf, change(lp5, 30, 0x10000), {}, 6144),
        ("radxa", "dram_para2 / alternate library", newer, lp5, {}, 8192),
    ]
    scenarios = []
    logs = []
    parameter_rows = []
    summary = {}
    scans = []
    for case, desc, host, p, opts, expected in runs:
        x = Replay(host, p, **opts).run()
        assert x.ret == expected, (case, x.ret)
        summary[case] = x
        print(
            case, x.ret, "MiB", x.inits, "core calls", x.gcount, "PMU calls", len(x.dfs), "DFS commands"
        )
        mstr = "/".join(ch_writes(x)[0xA110000])
        info = [l for l in x.log if l.startswith(("printf:", "set_ddr_voltage_ext:"))]
        order = " ".join(
            re.search(r"Pstate (\d+) training, frequency is (\d+)", l).expand(r"\1@\2")
            for l in info
            if "frequency is" in l
        )
        scenarios.append(
            [
                case,
                desc,
                info[0].split()[-1],
                x.inits,
                x.gcount,
                mstr,
                order,
                len(x.dfs),
                sum("save_phy_2d_training_result" in s for s in x.log),
                x.ret,
                *[hx(x.out[k]) for k in (6, 7, 30)],
            ]
        )
        logs.extend(
            [
                "[" + case + "] " + desc,
                *info,
                ("simulated read offsets in auto_scan_dram_size: " + " ".join(x.probes)).rstrip(),
                "ARM return (MiB): " + str(x.ret),
                "",
            ]
        )
        for i, values in enumerate(x.params, 1):
            scans.append([case, i, *[hx(values[k]) for k in (6, 7, 24, 27, 30)]])
        for i, key in enumerate(keys):
            parameter_rows.append([case, hex(i * 4), key, hx(p[i]), hx(x.out[i])])
        if case in ("lp5", "lp4_fixed", "lp4_scan", "radxa"):
            dump_details(x, case)
        if case == "divisor":
            assert "1@600" in order
        if case == "size_override":
            assert not any(l.startswith("DRAMC_get_dram_size") for l in x.log)
        if case == "one_channel":
            assert sum(l.startswith("mctl_com_init(") for l in x.log) == 1
    csvfile(
        "cases.csv",
        "case input version cores PMU_runs MSTR0_ch0 finished_or_attempted_Pstate_MHz dfs_cmds save_2d_calls return_MiB para1_out para2_out tpr13_out",
        scenarios,
    )
    csvfile("params.csv", "case offset FEX_key input output", parameter_rows)
    csvfile("core_entries.csv", "case attempt para1 para2 tpr2 tpr10 tpr13", scans)
    (HERE / "simulated.log").write_text("\n".join(logs), encoding="utf-8")
    base = summary["lp5"]
    other = summary["radxa"]
    assert ch_writes(base)[0xA110000] == ["0x03081008"] and ch_writes(summary["lp4_fixed"])[
        0xA110000
    ] == ["0x03081002"]
    assert summary["lp4_scan"].out[6:8] == [0x30FA, 0x4000001]
    assert summary["one_freq"].gcount == 1 and not summary["one_freq"].dfs
    assert summary["fail"].gcount == 1 and not any(
        e[1] == "mctl_dfi_init" for e in summary["fail"].events
    )
    csvfile("dfs.csv", "entry r0 rw r2_offset r3_data DDR54_instance generic_map", base.dfs)
    deltas = []
    for tag in ["lp5", "lp4_fixed"]:
        records = summary[tag].dmem_buffer
        assert [idx for idx, _ in records] == [1, 2, 3, 0]
        for i in range(0, 65536, 2):
            vals = [int.from_bytes(raw[i : i + 2], "little") for idx, raw in records]
            if len(set(vals)) > 1:
                deltas.append([tag, hex(i), hx(0x0A9B0000 + i), *[hex(v) for v in vals]])
    csvfile("dmem_deltas.csv", "case byte_offset physical_address P1 P2 P3 P0", deltas)
    all_offsets = {}
    for row in base.events:
        if row[9].startswith("CH"):
            all_offsets.setdefault(row[10], []).append(row)
    rows = []
    for off, events in sorted(all_offsets.items(), key=lambda p: int(p[0], 0)):
        sample = events[0]
        rows.append(
            [
                off,
                *sample[11:],
                len(events),
                ",".join(sorted({r[9] for r in events})),
                ",".join(sorted({r[1] for r in events})),
            ]
        )
    print(
        "normalized controller offsets",
        len(rows),
        Counter("instance" if r[1] else "generic" if r[2] else "unknown" for r in rows),
    )
    csvfile(
        "registers.csv", "offset DDR54_instance generic_map C_offset accesses areas functions", rows
    )
    compare_tables(base)
    a, b = ch_writes(base), ch_writes(other)
    csvfile(
        "versions.csv",
        "address DDR54_instance generic_map V0601_writes V06035_writes",
        [
            [hx(i), *identify(i)[2:4], "/".join(a[i]), "/".join(b[i])]
            for i in sorted(set(a) | set(b))
            if a[i] != b[i]
        ],
    )
    changes = []
    fields = field_names()
    for off in (0x26, 0x28, 0x2C, 0x30):
        source = 0xA9B0000 + off
        trial = Replay(elf, lp5, inject=(source, 0x404)).run()
        assert trial.ret == 8192

        def selected(run):
            return {
                int(e[6], 0): int(e[7], 0)
                for e in run.events
                if e[1] == "mctl_com_set_channel_timing_after_phy"
                and e[4] == "W"
                and e[9].startswith("CH0")
            }

        old, new = selected(base), selected(trial)
        assert old.keys() == new.keys()
        for i in old:
            if new[i] != old[i]:
                r, g = identify(i)[2:4]
                changes.append(
                    [
                        hx(source),
                        "0x0000",
                        "0x0404",
                        hx(i),
                        r or g,
                        hx(old[i]),
                        hx(new[i]),
                        different_fields(fields, r or g, old[i], new[i]),
                    ]
                )
    assert len(changes) == 9
    csvfile(
        "feedback.csv",
        "synthetic_DMEM_addr default injected controller_addr register before after field_candidate",
        changes,
    )


if __name__ == "__main__":
    main()
