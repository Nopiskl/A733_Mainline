"""Static comparison. Ignore only the four bytes of each known relocation in a Thumb function."""

import hashlib, re, io, csv
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
from pathlib import Path
from collections import Counter
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BSP = ROOT / "bsp/u-boot-aw2501"
LIB = BSP / "dramlib/sun60iw2p1/spl_libdram/libdram"
RAD = ROOT / "radxa/u-boot-dlan17/allwinner-dramlib/sun60iw2p1/spl_libdram/libdram"
DDR = ROOT / "radxa/u-boot-dlan17/awbin/a733/ddr.bin"
BINS = sorted((BSP / "device-a733/bin").glob("boot0_*_sun60iw2p1.bin"))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def write(name, header, rows):
    with (HERE / name).open("w", encoding="utf-8-sig", newline="") as f:
        c = csv.writer(f)
        c.writerow(header.split())
        c.writerows(rows)


def objects(path):
    elf = ELFFile(io.BytesIO(path.read_bytes()))
    for s in elf.get_section_by_name(".symtab").iter_symbols():
        fn = s["st_info"]["type"] == "STT_FUNC"
        if not fn and not re.match(r"(imem|dmem|pie[1-4])_lpddr[45]$", s.name):
            continue
        start = s["st_value"] & ~1 if fn else s["st_value"]
        sec = elf.get_section(s["st_shndx"])
        raw = sec.data()[start : start + s["st_size"]]
        if not raw:
            continue
        rel = elf.get_section_by_name(".rel" + sec.name)
        refs = []
        if rel:
            for r in rel.iter_relocations():
                assert r["r_info_type"] in (2, 10, 30)
                p = r["r_offset"] - start
                if 0 <= p < len(raw):
                    target = elf.get_section(rel["sh_link"]).get_symbol(r["r_info_sym"]).name
                    refs.append((p, target))
        yield s.name, "thumb" if fn else "array", raw, sorted(refs)


def find(b, raw, relocs):
    if not relocs:
        return [i.start() for i in re.finditer(re.escape(raw), b)]
    prev = 0
    chunks = []
    for pos, _ in relocs:
        chunks.append(re.escape(raw[prev:pos]))
        chunks.append(b".{4}")
        prev = pos + 4
    chunks.append(re.escape(raw[prev:]))
    pattern = b"(?=" + b"".join(chunks) + b")"
    return [i.start() for i in re.finditer(pattern, b, flags=re.DOTALL)]


def confirm_calls(result, calls, targets, contents, prefix):
    # Independently check the branch destinations at the masked call sites.
    dis = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    dis.detail = True
    checks = []
    for j, (p, data) in enumerate(zip(targets, contents)):
        loc = {r[1]: int(r[5 + j], 16) for r in result if r[0] == "thumb" and r[5 + j].startswith("0x")}
        for source, offset, dest in calls:
            if source not in loc or dest not in loc:
                continue
            pc = loc[source] + int(offset, 16)
            insn = next(dis.disasm(data[pc : pc + 4], pc), None)
            if not insn or insn.mnemonic not in ("bl", "b.w"):
                continue
            observed = insn.operands[0].imm
            checks.append(
                [
                    p.name,
                    source,
                    offset,
                    hex(pc),
                    dest,
                    hex(loc[dest]),
                    hex(observed),
                    int(loc[dest] == observed),
                ]
            )
    write(
        prefix + "_branches.csv",
        "image source fn_offset file_offset target expected observed equal",
        checks,
    )
    print(prefix, "branches", Counter((r[0], r[-1]) for r in checks))


def report(lib, targets, prefix):
    contents = [p.read_bytes() for p in targets]
    result = []
    calls = []
    totals = Counter()
    for name, kind, raw, refs in objects(lib):
        entries = []
        for p, b in zip(targets, contents):
            if len(raw) == 4 * len(refs):
                entries.append("fully masked")
                continue
            hits = find(b, raw, refs)
            if len(hits) == 1:
                totals[(p.name, kind)] += 1
            entries.append(
                "none" if not hits else hex(hits[0]) if len(hits) == 1 else f"{len(hits)} matches"
            )
        result.append([kind, name, len(raw), len(refs) * 4, sha(raw), *entries])
        calls.extend([name, hex(pos), target] for pos, target in refs if target)
    write(
        prefix + "_match.csv",
        "type symbol bytes masked_bytes sha256_raw " + " ".join(p.name for p in targets),
        sorted(result),
    )
    write(prefix + "_refs.csv", "function offset symbol", calls)
    confirm_calls(result, calls, targets, contents, prefix)
    print(prefix, Counter(r[0] for r in result), totals)
    print("not unique in first target:", [r[1] for r in result if not r[5].startswith("0x")][:20])


if __name__ == "__main__":
    inputs = []
    for p in [LIB, RAD, DDR, *BINS]:
        b = p.read_bytes()
        inputs.append(
            [
                p.relative_to(ROOT).as_posix(),
                len(b),
                "/".join(x.decode() for x in re.findall(rb"V0\.\d{3,4}(?=\0)", b)),
                sha(b),
            ]
        )
    write("inputs.csv", "file bytes version_string sha256", inputs)
    report(LIB, BINS + [DDR], "aw601")
    report(RAD, [DDR], "radxa6035")
