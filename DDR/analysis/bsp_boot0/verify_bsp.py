"""Offline checks for AW2501 Boot0, V0.601, and observed register annotations."""

import bisect
import csv
import importlib.util
import io
from pathlib import Path
import struct
from collections import defaultdict
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent


def load(name):
    spec = importlib.util.spec_from_file_location("aw_" + name, HERE.parent / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


v = load("verify")
t = load("trace")

BOARD = v.BSP / "spl-pub/board/a733/libsun60iw2p1_sdcard.a"
THUMB = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
THUMB.detail = True


def table(name, fields, rows):
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(fields.split())
        writer.writerows(rows)


def bl_sites(blob, target):
    for pos in range(0, len(blob) - 3, 2):
        if blob[pos + 1] & 0xF8 != 0xF0 or blob[pos + 3] & 0xD0 != 0xD0:
            continue
        op = next(THUMB.disasm(blob[pos : pos + 4], pos), None)
        if op and op.mnemonic == "bl" and op.operands[0].imm == target:
            yield pos


def entry():
    output = []
    out = output.append
    lib = list(v.objects(v.LIB))
    assert len(v.BINS) == 4
    out("AW2501 ordinary Boot0 images. Thumb addresses below are file offsets.")
    out("libdram sha256 " + v.sha(v.LIB.read_bytes()))
    for image in v.BINS:
        blob = image.read_bytes()
        loc = {}
        for name, kind, raw, refs in lib:
            if len(raw) == 4 * len(refs):
                continue
            hits = v.find(blob, raw, refs)
            if len(hits) == 1:
                loc[name] = hits[0]
        matches = sum(kind == "thumb" and name in loc for name, kind, *_ in lib)
        arrays = sum(kind == "array" and name in loc for name, kind, *_ in lib)
        assert arrays == 12
        checked = 0
        for name, kind, raw, refs in lib:
            if kind != "thumb" or name not in loc:
                continue
            for offset, target in refs:
                if target not in loc:
                    continue
                pc = loc[name] + offset
                op = next(THUMB.disasm(blob[pc : pc + 4], pc), None)
                if op and op.mnemonic in ("bl", "b.w"):
                    assert op.operands[0].imm == loc[target]
                    checked += 1
        [site] = bl_sites(blob, loc["init_DRAM"])
        out(f"\n{image.name} sha256 {v.sha(blob)}")
        out(f"unique functions {matches}, verified branches {checked}, exact arrays {arrays}")
        out(f"BL {site:#x} -> init_DRAM {loc['init_DRAM']:#x}")
        for op in THUMB.disasm(blob[site - 12 : site + 10], site - 12):
            out(f"  {op.address:05x}  {op.mnemonic:8} {op.op_str}")
        if "sdcard" in image.name:
            sd = blob
            assert site == 0x170C6 and loc["init_DRAM"] == 0x2BDC
            assert checked == 214 and matches == 46
    out("\nSD prebuilt. Getter and loader names inferred from callers, literals and behavior.")
    u32 = lambda off: struct.unpack_from("<I", sd, off)[0]
    assert u32(0x20) == u32(0x2B98) == 0x47000
    assert u32(0x2B90) + 0x400 == u32(0x2BA4) == u32(0x2AAC) == 0x830A8
    assert u32(0x2BA0) == u32(0x20) + 0x38
    assert sd[u32(0x2B94) - u32(0x20) :][:8] == b"bootpara"
    for start, end in [(0x170CA, 0x170E0), (0x2AA8, 0x2AAC), (0x2AB4, 0x2B90)]:
        for op in THUMB.disasm(sd[start:end], start):
            out(f"  {op.address:05x}  {op.mnemonic:8} {op.op_str}")
    out("SD literal words (absolute addresses)")
    for offset in (0x20, 0x2AAC, *range(0x2B90, 0x2BBC, 4)):
        addr = u32(offset)
        msg = sd[addr - u32(0x20) :].split(b"\x00")[0] if 0x5E800 <= addr < 0x5EA00 else b""
        out(f"  {offset:05x}  {addr:#010x} {msg!r}")
    out("\nELF symbols in the public SD board object and in libdram (bytes).")
    for path in (BOARD, v.LIB):
        elf = ELFFile(io.BytesIO(path.read_bytes()))
        out(f"{path.relative_to(v.BSP).as_posix()} sha256 {v.sha(path.read_bytes())}")
        for sym in elf.get_section_by_name(".symtab").iter_symbols():
            if sym.name in (
                "sunxi_bootparam_load",
                "sunxi_bootparam_get_dram_buf",
                "sunxi_fpga_dram_init",
                "sunxi_fpga_bitfile_init_dram",
                "mctl_init",
                "init_DRAM",
            ):
                out(f"  {sym.name} {sym['st_info']['bind']} {sym['st_size']}")
                if sym.name == "init_DRAM":
                    assert sym["st_size"] == (18 if path == BOARD else 308)
    (HERE / "entry_evidence.txt").write_text("\n".join(output) + "\n", encoding="utf-8")


def parameter_source():
    """Execute only the SD parameter selection, load and getter in an isolated RAM model."""
    blob = next(p for p in v.BINS if "sdcard" in p.name).read_bytes()
    assert list(bl_sites(blob, 0x42E8)) == [0x2008]
    assert blob[0x38:0xB8] == bytes(128) and blob[0x348:0x350] == b"DRAM.ext"
    groups = {
        n: struct.pack("<32I", *t.params("dram_para" + (str(n) if n else ""))[1])
        for n in (0, 1, 2, 3, 7, 10)
    }

    def index(data):
        return next(i for i, raw in groups.items() if data == raw)

    rows = []
    for adc, pin0, pin1, expected, cache in [
        (608, 0, 0, 2, "empty"),
        (608, 0, 1, 2, "empty"),
        (608, 1, 0, 10, "empty"),
        (608, 1, 1, 10, "empty"),
        (1315, 0, 0, 0, "empty"),
        (608, 0, 0, 2, "valid_group1"),
        (608, 0, 0, 2, "other_boot0"),
        (608, 0, 0, 2, "other_chip"),
        (608, 0, 0, 2, "bad_sum"),
    ]:
        m = t.Uc(t.UC_ARCH_ARM, t.UC_MODE_THUMB)
        head = 0x47000
        buf = 0x82CA8
        end = 0x90000
        m.mem_map(0x40000, 0x60000)
        m.mem_map(0x2000000, 0x1000)
        m.mem_write(head, blob)
        m.mem_write(head + 0x350, bytes([3, 1]))
        # Synthetic header following the layout consumed by the selector.
        for j, pin in enumerate([16, 17]):
            m.mem_write(head + 0x354 + 8 * j, bytes([8, pin]))
        m.mem_write(0x2000410, struct.pack("<I", (pin0 + 2 * pin1) << 16))
        for n, raw in groups.items():
            m.mem_write(head + (0x374 + (n - 1) * 128 if n else 0x38), raw)
        reads = []

        def external(m, pc, size, ctx):
            r0, r1, r2 = [m.reg_read(reg) for reg in t.ARGS[:3]]
            result = 0
            off = pc - head
            if off == 0x41BC:
                assert r0 == 1
                result = adc
            elif off == 0x168B4:
                result = 4096
            elif off == 0x169B8:
                assert r1 == 1
                reads.append(r2)
                m.mem_write(r2, bytes(sector[512 * (r0 - 4088) : 512 * (r0 - 4087)]))
                result = 1
            elif off == 0x16888:
                result = r0 + 1
            elif off == 0x262C:
                m.mem_write(r0, bytes(m.mem_read(r1, r2)))
                result = r0
            elif off == 0x2620:
                m.mem_write(r0, bytes([r1 & 255]) * r2)
                result = r0
            m.reg_write(t.ARGS[0], result)
            m.reg_write(t.UC_ARM_REG_PC, m.reg_read(t.UC_ARM_REG_LR))

        for offset in (
            0x35CC,
            0x41BC,
            0x293C,
            0x28C0,
            0x16960,
            0x168B4,
            0x169B8,
            0x16888,
            0x2620,
            0x262C,
        ):
            m.hook_add(t.UC_HOOK_CODE, external, begin=head + offset, end=head + offset)

        def call(off):
            m.reg_write(t.UC_ARM_REG_SP, 0x9FFF0)
            m.reg_write(t.UC_ARM_REG_LR, end | 1)
            m.emu_start((head + off) | 1, end, count=20000)
            assert m.reg_read(t.UC_ARM_REG_PC) == end
            return m.reg_read(t.ARGS[0])

        selector_result = call(0x42E8)
        assert selector_result == 0
        selected = index(m.mem_read(head + 0x38, 128))
        assert selected == expected
        sector = bytearray(2048)
        if cache != "empty":
            sector[:8] = b"bootpara"
            sector[0x14:0x18] = blob[12:16]
            sector[0x400:0x480] = groups[1]
            struct.pack_into("<4I", sector, 0x600, 1, 5, 9, 13)
            if cache == "other_chip":
                sector[0x600] ^= 1
            if cache == "other_boot0":
                sector[0x14] ^= 1
            # Use the image's own checksum routine on this synthetic parameter block.
            m.mem_write(buf, bytes(sector))
            for reg, val in zip(t.ARGS, [buf, 2048, 1, 0]):
                m.reg_write(reg, val)
            struct.pack_into("<I", sector, 12, call(0x29FC))
            if cache == "bad_sum":
                sector[12] ^= 1
            m.mem_write(buf, bytes(2048))
        loader_result = call(0x2AB4)
        assert loader_result == 0
        assert reads == [buf + 512 * i for i in range(4)]
        addr = call(0x2AA8)
        assert addr == buf + 0x400
        data = bytes(m.mem_read(addr, 128))
        clk, typ = struct.unpack_from("<2I", data)
        assert index(data) == (1 if cache == "valid_group1" else selected)
        rows.append([adc, pin0, pin1, selected, cache, hex(addr), index(data), clk, typ])
    table(
        "parameter_source.csv",
        "simulated_adc gpio0 gpio1 selected_header_group simulated_bootparam dram_buf effective_group dram_clk dram_type",
        rows,
    )


def register_map(events):
    accesses = defaultdict(list)
    for event in events:
        if event[9].startswith("CH"):
            accesses[int(event[10], 0)].append(event)
    result = []
    for off, hits in sorted(accesses.items()):
        rec = t.REG.get(off, {})
        note = t.NOTES.get(off, {})
        category = "instance" if rec else "generic" if note.get("generic") else "unmapped"
        # Prefer CH0 F0 for frequency banks and CH0 for global registers.
        sample = min(hits, key=lambda h: (h[4] != "W", int(h[6], 0), h[0]))
        result.append(
            [
                hex(off),
                category,
                rec.get("Register", ""),
                note.get("generic", ""),
                note.get("MemoryMapXml_line", ""),
                sample[9],
                sample[6],
                sample[4],
                sample[7],
                sample[8],
                sample[1] + "+" + sample[2],
                sample[0],
                len(hits),
                rec.get("RTL_Decode", ""),
                rec.get("C_Programming_Symbol", ""),
                rec.get("C_Offset", ""),
                " ".join(sorted({h[1] for h in hits})),
            ]
        )
    assert len(result) == 83 and sum(r[1] == "instance" for r in result) == 60
    assert [r[0] for r in result if r[1] == "unmapped"] == ["0x5b8"]
    table(
        "ddrc_crosswalk.csv",
        "offset match instance generic MemoryMapXml_line sample_bank sample_address op data mock A733_site mmio_seq accesses RTL_decode CINIT_program C_offset A733_functions",
        result,
    )


class Probe(t.Replay):
    def __init__(self, *args, **kw):
        self.writes = defaultdict(list)
        super().__init__(*args, **kw)

    def io(self, m, kind, a, s, v, ctx):
        if kind != t.UC_MEM_READ and 0xA100000 <= a < 0xB000000 and not 0xA9A0000 <= a < 0xA9C0000:
            pc = m.reg_read(t.UC_ARM_REG_PC)
            start = self.addrs[bisect.bisect_right(self.addrs, pc) - 1]
            self.writes[(self.pstate, a, self.fn[start], pc - start)].append(v)
        super().io(m, kind, a, s, v, ctx)


def experiment():
    keys, p = t.params("dram_para2")
    elf = t.compile_arm(t.LIB)
    base = Probe(elf, p).run()
    assert (base.ret, base.gcount, len(base.dfs)) == (8192, 4, 75)
    assert [s for s, _ in base.dmem_buffer] == [1, 2, 3, 0]
    assert [[str(v) for v in row] for row in base.events] == [
        list(r.values()) for r in t.csvread(HERE.parent / "lp5_mmio.csv")
    ]
    register_map(base.events)
    diff = []
    for key in (
        "dram_dx_odt",
        "dram_dx_dri",
        "dram_ca_dri",
        "dram_mr3",
        "dram_mr11",
        "dram_mr12",
        "dram_mr14",
        "dram_tpr6",
        "dram_tpr2",
    ):
        i = keys.index(key)
        q = p.copy()
        q[i] ^= 1 if key != "dram_tpr2" else 0xE00
        trial = Probe(elf, q).run()
        assert trial.ret == base.ret and trial.gcount == base.gcount
        before = len(diff)
        prefix = [key, hex(4 * i), t.hx(p[i]), t.hx(q[i])]
        for (ps, x), (pt, y) in zip(base.dmem_buffer, trial.dmem_buffer):
            assert ps == pt
            for j, (old, new) in enumerate(zip(x, y)):
                if old != new:
                    diff.append(
                        prefix
                        + [
                            ps,
                            "DMEM byte",
                            hex(j),
                            t.hx(0xA9B0000 + j),
                            "before G",
                            1,
                            hex(old),
                            hex(new),
                        ]
                    )
        for k in sorted(base.writes.keys() | trial.writes.keys(), key=str):
            ps, a, func, pc = k
            x, y = base.writes[k], trial.writes[k]
            if x == y:
                continue
            if a >= 0xA900000:
                kind, offset = "PHY CSR word", hex((a - 0xA900000) // 2)
            else:
                area, offset, reg, gen, _ = t.identify(a)
                kind = area + " " + (reg or gen)
            for j in range(max(len(x), len(y))):
                old = hex(x[j]) if j < len(x) else "-"
                new = hex(y[j]) if j < len(y) else "-"
                if old != new:
                    diff.append(
                        prefix + [ps, kind, offset, t.hx(a), func + "+" + hex(pc), j + 1, old, new]
                    )
        print(key, len(diff) - before, "changes")
    assert len(diff) == 233
    for key, start, length in (
        ("dram_mr3", 0x62, 4),
        ("dram_mr11", 0x6A, 4),
        ("dram_mr12", 0x6E, 4),
        ("dram_mr14", 0x76, 8),
    ):
        got = {(r[4], int(r[6], 0)) for r in diff if r[0] == key and r[5] == "DMEM byte"}
        assert got == {(ps, off) for ps in range(4) for off in range(start, start + length)}
    assert not any(row[0] == "dram_tpr6" for row in diff)
    table(
        "parameter_effects.csv",
        "key buf_offset input altered last_pstate target offset address site occurrence old new",
        diff,
    )
    # Repeat the LP4 rank fallback, a fixed LP4 comparison and two LP5 option tests.
    _, lp4 = t.params("dram_para10")
    scan = t.Replay(elf, lp4, fail=True, alias=True).run()
    assert (scan.inits, scan.gcount, scan.ret) == (5, 8, 1024)
    lp4[30] |= 1
    fixed = t.Replay(elf, lp4).run()
    assert fixed.ret == 8192 and len(fixed.dfs) == 63
    assert not any(r[1] == "mctl_com_set_channel_timing_after_phy" for r in fixed.callseq)
    assert t.ch_writes(fixed)[0xA110D00] == ["0xc001036f"]
    for i, bit, g_count, dfs_count, saves in [(27, 29, 4, 75, 0), (30, 2, 1, 0, 1)]:
        q = p.copy()
        q[i] &= ~(1 << bit)
        run = t.Replay(elf, q).run()
        assert (run.gcount, len(run.dfs)) == (g_count, dfs_count)
        assert sum(r[1] == "save_phy_2d_training_result" for r in run.callseq) == saves
    for kw, returned in [({"fail": True}, 0), ({"inject": (0xA9B0030, 0x404)}, 8192)]:
        test = t.Replay(elf, p, **kw).run()
        assert test.ret == returned
        if "inject" in kw:
            for address, old, new in ((0xA100D04, 0x90B, 0xD0B), (0xA100584, 0x70303, 0xB0303)):
                assert int(t.ch_writes(base)[address][-1], 16) == old
                assert int(t.ch_writes(test)[address][-1], 16) == new
        else:
            assert not any(row[1] == "mctl_dfi_init" for row in test.callseq)


if __name__ == "__main__":
    entry()
    parameter_source()
    experiment()
    print(
        "OK: BSP entry, parameter selection, DDRC map, LP4/LP5 host replay, feedback and failure path"
    )
