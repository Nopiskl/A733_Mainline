"""Compare A733 PMU inputs and replay two SD starts, using only pinned public inputs.

Run python -B docs/tools/fetch.py handoff first. MMC, SoC ID, PHY and MRR
responses are simulated. No physical device or ARC program is accessed.
"""
import argparse
from contextlib import redirect_stdout
import bisect
import hashlib
import io
from pathlib import Path
import re
import struct
import subprocess
import tempfile

import check
import fetch

t = check.load_trace()
PMU = fetch.INPUTS / "upstream/u-boot-pmu/arch/arm/mach-sunxi/pmu"

HEAD, BUF, HANDOFF = 0x47000, 0x82CA8, 0x4A1FF000
LBA, SIZE = 24496, 2048
# Marker index order matches the byte layout in ddr_info. These are synthetic.
TAPS = [0xA92009C + 2 * bank + lane * 0x200 + byte * 0x2000
        for bank in range(2) for lane in range(9) for byte in range(4)]
TAGS = bytes(range(1, 73))
MR = bytes(range(0x20, 0x28))


def word(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def checksum(data):
    assert len(data) == SIZE
    return (sum(struct.unpack("<512I", data)) - word(data, 12) + 0x5F0A6C39) & 0xFFFFFFFF


class Boot0:
    """Execute selected prebuilt SD code, with a preselected FEX group in the header."""
    def __init__(self, para, disk):
        m = self.m = t.Uc(t.UC_ARCH_ARM, t.UC_MODE_THUMB)
        m.mem_map(0x40000, 0x60000)
        m.mem_map(HANDOFF, 0x1000)
        m.mem_write(HEAD, BLOB)
        m.mem_write(HEAD + 0x38, struct.pack("<32I", *para))
        self.reads = []

        def service(m, pc, size, ctx):
            a, n, dest = [m.reg_read(r) for r in t.ARGS[:3]]
            ret = 0
            if pc == HEAD + 0x169B8:  # MMC read
                assert n == 1 and LBA <= a < LBA + 4
                self.reads.append(a)
                offset = (a - LBA) * 512
                m.mem_write(dest, disk[offset:offset + 512])
                ret = 1
            elif pc == HEAD + 0x16888:  # fixed synthetic SoC ID
                ret = a + 1
            elif pc == HEAD + 0x2620:
                m.mem_write(a, bytes([n & 255]) * dest)
                ret = a
            elif pc == HEAD + 0x262C:
                m.mem_write(a, bytes(m.mem_read(n, dest)))
                ret = a
            m.reg_write(t.ARGS[0], ret)
            m.reg_write(t.UC_ARM_REG_PC, m.reg_read(t.UC_ARM_REG_LR))

        for offset in (0x16960, 0x169B8, 0x16888, 0x2620, 0x262C, 0x293C):
            m.hook_add(t.UC_HOOK_CODE, service, begin=HEAD + offset, end=HEAD + offset)
        assert self.call(0x2AB4) == 0
        assert self.reads == list(range(LBA, LBA + 4))
        assert self.call(0x2AA8) == BUF + 0x400
        self.loaded = bytes(m.mem_read(BUF, SIZE))

    def call(self, off, arg=0):
        m = self.m
        m.reg_write(t.ARGS[0], arg)
        m.reg_write(t.UC_ARM_REG_SP, 0x9FFF0)
        m.reg_write(t.UC_ARM_REG_LR, 0x90001)
        m.emu_start((HEAD + off) | 1, 0x90000, count=40000)
        assert m.reg_read(t.UC_ARM_REG_PC) == 0x90000
        return m.reg_read(t.ARGS[0])

    def transfer(self, dram):
        self.m.mem_write(BUF + 0x400, dram)
        assert self.call(0x2DA0, HANDOFF) == 0
        block = bytes(self.m.mem_read(HANDOFF, SIZE))
        assert block[0x400:0x600] == dram and checksum(block) == word(block, 12)
        return block


class Training(t.Replay):
    def __init__(self, elf, block, fail=False):
        dram = block[0x400:0x600]
        super().__init__(elf, list(struct.unpack_from("<32I", dram)), fail=fail)
        self.m.mem_write(t.PAR, dram)
        self.writes, self.taps_read, self.mrr = [], set(), []
        self.states = []

    def enter(self, m, addr, size, ctx):
        super().enter(m, addr, size, ctx)
        if self.fn[addr] == "dwc_ddrphy_phyinit_G_execFW":
            self.states.append(bytes(int.from_bytes(m.mem_read(a, 2), "little") & 127 for a in TAPS))
        if self.fn[addr] == "save_phy_2d_training_result":
            # High bits deliberately set to test the low-seven-bit extraction.
            for a, v in zip(TAPS, TAGS):
                m.mem_write(a, struct.pack("<H", v | 0xA580))
        if self.fn[addr] == "lp5_sw_mr_rd":
            ch, rank, mr = [m.reg_read(r) for r in t.ARGS[1:]]
            if mr in (14, 15):
                k = (mr - 14) * 4 + 2 * ch + rank
                self.mrr.append(k)
                m.mem_write([0xA02002C, 0xA020040][ch], struct.pack("<I", MR[k] << 8))

    def io(self, m, kind, a, s, v, ctx):
        if 0xA900000 <= a < 0xA9A0000:
            if a in TAP_SET:
                pc = m.reg_read(t.UC_ARM_REG_PC)
                name = self.fn[self.addrs[bisect.bisect_right(self.addrs, pc) - 1]]
                if kind != t.UC_MEM_READ:
                    self.writes.append((a, self.pstate, v & 127))
                elif name == "save_phy_2d_training_result":
                    self.taps_read.add(a)
            return
        super().io(m, kind, a, s, v, ctx)

    @property
    def result(self):
        return bytes(self.m.mem_read(t.PAR, 512))


TAP_SET = set(TAPS)


def source(path):
    return (check.BSP / "src" / path).read_text(encoding="utf-8")


def extract(text, start, stop):
    left = text.index(start)
    return text[left:text.index(stop, left)]


def build_uboot():
    """Compile pinned Radxa C functions with a memory-only MMC stub and minimal runtime."""
    header = source("include/boot_param.h")
    spare = source("include/spare_head.h")
    config = source("configs/radxa-cubie-a7a_defconfig")
    mmc = source("drivers/sunxi_flash/mmc/sdmmc.c")
    flashmap = source("drivers/sunxi_flash/sunxi_flashmap.c")
    board = source("board/sunxi/board_common.c")
    front = source("common/board_f.c")
    param = source("sprite/sunxi_boot_param.c")
    assert "CONFIG_SUNXI_BOOT_PARAM=y" in config and "CONFIG_SYS_TEXT_BASE=0x4A000000" in config
    defines = "\n".join(re.findall(
        r"^#define (?:STAMP_VALUE|SUNXI_DTB_OFFSET|SUNXI_BOOTPARAM_OFFSET|SUNXI_SDMMC_PARAMETER_REGION_LBA_START)\s+.*",
        spare + "\n" + source("drivers/mmc/mmc_def.h"), re.M))
    c = r"""
typedef unsigned int uint, u32, __u32;
typedef unsigned char u8;
#define debug(...)
#define printf(...)
#define pr_err(...)
#define CONFIG_SYS_TEXT_BASE 0x4A000000U
#define CONFIG_DRAM_PARA_ADDR 0
#define WORK_MODE_USB_PRODUCT 1
#define map_sysmem(p, n) ((void *)(p))
struct {struct {int work_mode;} boot_data;} uboot_spare_head;
struct {void *boot_param; uint start_addr_sp;} ctx, *gd = &ctx;
static int strlen(const char *s) {int n=0; while(*s++) n++; return n;}
static int strncmp(const char *a,const char *b,uint n) {
    for (uint i=0;i<n;i++) {if(a[i]!=b[i]) return 1; if(!a[i]) break;} return 0;
}
static void *memcpy(void *d, const void *s, uint n) {
    for(uint i=0;i<n;i++) ((u8*)d)[i]=((const u8*)s)[i];
    return d;
}
int sunxi_flash_download_boot_param(void);
""" + defines + "\n" + header.replace("#include <common.h>", "") + "\n"
    c += extract(board, "uint sunxi_generate_checksum(", "void reset_misc(")
    c += param.split("DECLARE_GLOBAL_DATA_PTR;", 1)[1] + "\n"
    c += extract(front, "static int reserve_boot_param(", "\n#endif") + "\n"
    c += extract(flashmap, "#define MMC_BOOT_PARAM_COMMON_OFFSET", "#define UFS_BOOT_PARAM_COMMON_OFFSET")
    c += r"""
_Static_assert(sizeof(typedef_sunxi_boot_param)==2048, "size");
_Static_assert(CONFIG_SYS_TEXT_BASE + SUNXI_BOOTPARAM_OFFSET == 0x4A1FF000, "offset");
#define sunxi_flashmap_offset(type,area) DEFAULT_MMC_BOOTPARAM_COMMOM_OFFSET
struct dev {uint (*block_write)(struct dev *,uint,uint,const void *);};
static int fail_write;
static uint fake_write(struct dev *dev,uint start,uint count,const void *data) {
    volatile uint *trace=(void*)0x310000;
    trace[0]=start;
    trace[1]=count;
    if(fail_write || count!=4) return 0;
    memcpy((void*)0x311000,data,count*512);
    return count;
}
struct {struct dev block_dev;} mock={{fake_write}}, *mmc_boot=&mock;
"""
    c += extract(mmc, "static int sunxi_flash_mmc_download_boot_param(void)\n{", "\n}\n") + "\n}\n"
    c += r"""
int sunxi_flash_download_boot_param(void) {return sunxi_flash_mmc_download_boot_param();}
int replay(int fail) {
    fail_write=fail;
    gd->start_addr_sp=0x306000;
    reserve_boot_param();
    if(!gd->boot_param) return -2;
    return sunxi_bootparam_down();
}
"""
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)
        (path / "ub.c").write_text(c, encoding="utf-8")
        subprocess.run(["arm-none-eabi-gcc", "-Os", "-mthumb", "-mcpu=cortex-a7", "-nostdlib",
                        "-ffreestanding", "-Wl,-e,replay,-Ttext=0x100000,-Tdata=0x200000",
                        "ub.c", "-o", "ub.elf"], check=True, cwd=d)
        return t.ELFFile(io.BytesIO((path / "ub.elf").read_bytes()))


def uboot(elf, block, fail=False):
    m = t.Uc(t.UC_ARCH_ARM, t.UC_MODE_THUMB)
    m.mem_map(0x100000, 0x300000)
    m.mem_map(HANDOFF, 0x1000)
    m.mem_write(HANDOFF, block)
    for seg in elf.iter_segments():
        if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
            m.mem_write(seg["p_vaddr"], seg.data())
    m.reg_write(t.ARGS[0], int(fail))
    m.reg_write(t.UC_ARM_REG_SP, 0x37FFF0)
    m.reg_write(t.UC_ARM_REG_LR, t.END | 1)
    m.emu_start(elf["e_entry"] | 1, t.END, count=200000)
    assert m.reg_read(t.UC_ARM_REG_PC) == t.END
    rc = m.reg_read(t.ARGS[0])
    start, count = struct.unpack("<II", m.mem_read(0x310000, 8))
    if count:
        assert (start, count) == (LBA, 4)
    return rc, count, bytes(m.mem_read(0x311000, SIZE))


def a7a(name):
    group = check.sections(check.CONFIG / "cubie_a7a/sys_config.fex")[name]
    assert list(group) == check.KEYS
    return list(group.values())


def message_template():
    """Compile the pinned C initializer. The dual-rank 3600 MT/s case leaves its fields unchanged."""
    start = "static const struct pmu_message_block dram_pmu_msg_block"
    table = extract(check.TABLE.read_text(encoding="utf-8"), start, "\n};")
    src = '#include "sunxi_pmu_abi.h"\n' + table + '\n};\n'
    src += '_Static_assert(sizeof(dram_pmu_msg_block)==0x106, "message size");\n'
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "msg.c").write_text(src, encoding="utf-8")
        subprocess.run(["arm-none-eabi-gcc", "-I", str(PMU), "-c", "msg.c", "-o", "msg.o"],
                       check=True, cwd=d)
        subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", "--only-section=.init.rodata",
                        "msg.o", "msg.bin"], check=True, cwd=d)
        msg = (root / "msg.bin").read_bytes()
    assert len(msg) == 262 and msg[16:18] == b"\x5f\x12"
    return msg


def sdata():
    """Read constant writes in pmu_sdata_init only. No ARC code executes here."""
    text = (PMU / "pmu_train.c").read_text(encoding="utf-8")
    body = extract(text, "static void pmu_sdata_init(void)", "\n}")
    regs = (PMU / "dwc_ddrphy_pmu_regs.h").read_text(encoding="utf-8")
    pattern = (r"dmem_write(8|32)\((PMU_DMEM_\w+)(?: \+ ((?:0x)?[\da-f]+)U)?, "
               r"(0x[\da-f]+|\d+)UL?\);")
    stores = re.findall(pattern, body)
    assert len(stores) == body.count("dmem_write") == 12
    expected = {}
    for width, key, add, value in stores:
        base = re.search(r"#define\s+" + key + r"\s+(0x[\da-f]+)", regs)[1]
        off = (int(base, 0) & 0xFFFF) + int(add or "0", 0)
        data = int(value, 0).to_bytes(int(width) // 8, "little")
        expected.update(enumerate(data, off))
    assert len(expected) == 30
    return expected


def compare(elf):
    reference, constants = message_template(), sdata()
    raw = BLOB[0x27968:0x27968 + 1334]  # dmem_lpddr5 in analysis/aw601_match.csv
    rows = [["A7A_profile", "pstate", "rate_MT_s", "seq", "different_bytes_of_262",
             "message_sha256", "nonzero_after_262", "matching_sdata_bytes",
             "different_byte_offsets_hex"]]
    adjusted = a7a("dram_para")
    adjusted[0], adjusted[30] = 1800, 0x61
    for name, params, diff_count in (("dram_para", a7a("dram_para"), 6),
                                     ("dram_para2", a7a("dram_para2"), 23),
                                     ("dram_para_single_3600", adjusted, 0)):
        trial = t.Replay(elf, params).run()
        assert trial.ret > 0
        for ps, data in trial.dmem_buffer:
            msg = data[:len(reference)]
            diffs = [f"{i:03x}" for i, (a, b) in enumerate(zip(reference, msg)) if a != b]
            assert data[0x46A:0x9A0] == raw
            assert all(data[i] == v for i, v in constants.items())
            assert msg[16:18] == b"\x5f\x12"
            if ps == 0:
                assert len(diffs) == diff_count
            rows.append([name, ps, int.from_bytes(msg[6:8], "little"), "0x125f", len(diffs),
                         hashlib.sha256(msg).hexdigest(), sum(bool(v) for v in data[262:]),
                         len(constants), " ".join(diffs)])
    assert len(rows) == 10 and rows[-1][1] == 0 and msg == reference
    for mask in (0x127F, 0x1A5F, 0x1FFF):
        params = a7a("dram_para2")
        params[27] = (params[27] & ~0x1FFF0000) | (mask << 16)
        trial = t.Replay(elf, params).run()
        assert sequence(trial) == [mask] * 4
    return check.csv_text(rows)


def sequence(x):
    return [int.from_bytes(d[16:18], "little") for _, d in x.dmem_buffer]


def report(stage, x, writes):
    print(f"  {stage}: {x.ret} MiB, TPR1={x.out[23]:#010x}, TPR10={x.out[27]:#010x}, "
          f"PHY save reads={len(x.taps_read)}, MMC write count (sectors)={writes}")
    for ps, d in x.dmem_buffer:
        print(f"    P{ps} seq={word(d, 16) & 65535:#06x} +ce={d[0xce]} MR14/15={d[0x76:0x7e].hex(' ')}")
    print("    PHY writes to the 72 tracked addresses per Pstate:", dict(t.Counter(ps for _, ps, _ in x.writes)))


def run_pair(elf, ub, key, size):
    p = a7a(key)
    print(key, "simulated SD / synthetic readbacks")
    first = Boot0(p, bytes(SIZE))
    assert word(first.loaded, 24) == 1 and first.loaded[0x480:0x4D0] == bytes(80)
    x = Training(elf, first.loaded).run()
    assert x.ret == size and x.taps_read == TAP_SET and x.mrr == list(range(8))
    assert x.result[128:208] == TAGS + MR and x.out[27] == p[27] & ~(1 << 29)
    assert [ps for ps, _ in x.dmem_buffer] == [1, 2, 3, 0]
    assert [d[0xCE] for ps, d in x.dmem_buffer] == [1, 1, 1, 0]
    assert all(d[0x76:0x7E] == bytes([p[18]]) * 8 for _, d in x.dmem_buffer)
    data = first.transfer(x.result)
    rc, n, disk = uboot(ub, data)
    assert rc == 0 and n == 4 and checksum(disk) == word(disk, 12)
    assert disk[0x480:0x4D0] == TAGS + MR and word(disk, 0x45C) == 0x80000000
    assert word(disk, 24) == 0 and word(disk, 0x46C) == x.out[27]
    assert {i for i in range(SIZE) if data[i] != disk[i]} <= {12, 13, 14, 15, 24, 0x45F}
    report("cold", x, n)

    second = Boot0(p, disk)
    assert second.loaded == disk
    y = Training(elf, second.loaded).run()
    assert y.ret == size and not y.taps_read and not y.mrr and y.result[128:208] == TAGS + MR
    assert sequence(x) == sequence(y) == [0x125F] * 4
    assert [d[0xCE] for ps, d in y.dmem_buffer] == [1] * 4
    assert [ps for ps, _ in y.dmem_buffer] == [1, 2, 3, 0]
    assert all(a == b for (_, a), (_, b) in zip(x.dmem_buffer[:3], y.dmem_buffer[:3]))
    assert all(snapshot == TAGS for snapshot in y.states)
    for ps in (1, 2, 3, 0):
        for address, tag in zip(TAPS, TAGS):
            assert [v for a, s, v in x.writes if a == address and s == ps] == [0x35]
            assert [v for a, s, v in y.writes if a == address and s == ps] == [0x35, tag]
    assert x.dfs == y.dfs
    print("    Identical host DFS command lists, count:", len(x.dfs))
    expected = MR[:4] * 2 if p[27] >> 31 else MR
    assert y.dmem_buffer[-1][1][0x76:0x7E] == expected
    rc, n, _ = uboot(ub, second.transfer(y.result))
    assert (rc, n) == (0xFFFFFFFF, 0)
    report("cached", y, n)
    print("    Stored 72 PHY + 8 MR bytes verified. Both Boot0 loads used", second.reads)

    # Format succeeded, yet the outer function ignores a failed block_write().
    assert uboot(ub, data, fail=True) == (0, 4, bytes(SIZE))
    damaged = bytearray(disk)
    damaged[0x480] ^= 1
    assert Boot0(p, bytes(damaged)).loaded == first.loaded
    assert uboot(ub, bytes(damaged))[:2] == (0xFFFFFFFE, 0)  # harness rejected invalid handoff
    for offset in (0x14, 0x600):
        wrong_id = bytearray(disk)
        wrong_id[offset] ^= 1
        struct.pack_into("<I", wrong_id, 12, checksum(wrong_id))
        assert Boot0(p, bytes(wrong_id)).loaded == first.loaded
    failed = Training(elf, second.loaded, fail=True).run()
    assert failed.ret == 0 and failed.gcount == 1 and not failed.taps_read
    print("    Invalid checksum / Boot0 ID / chip ID -> fallback. Mocked failed write -> outer rc=0.")
    print("    Valid cache + failed first G -> init_DRAM returned 0.")
    if key == "dram_para":
        # Keep bit29 set across save. U-Boot will still mark TPR1[31] on its copy.
        keep = p.copy()
        keep[27] |= 1 << 30
        alt = Boot0(keep, bytes(SIZE))
        fresh = Training(elf, alt.loaded).run()
        assert fresh.out[27] == 0x725F0000 and fresh.taps_read == TAP_SET
        _, _, kept = uboot(ub, alt.transfer(fresh.result))
        again = Training(elf, Boot0(keep, kept).loaded).run()
        assert not again.taps_read and again.out[23] == 0x80000000
        assert all(v == bytes([0x35]) * 72 for v in again.states)
        assert again.dmem_buffer[-1][1][0x76:0x7E] == bytes([0x2E]) * 8
        assert again.dmem_buffer[-1][1][0xCE] == 0
        print("    TPR10[30]=1: saved but used FEX-derived PHY/MR inputs on next boot.")
    if key == "dram_para2":
        # Isolate TPR10[31] after Boot0 load, holding all other fields fixed.
        changed = bytearray(second.loaded)
        changed[0x46F] ^= 0x80
        z = Training(elf, bytes(changed)).run()
        assert z.dmem_buffer[-1][1][0x76:0x7E] == MR
        print("    Cleared TPR10[31] only -> P0 MR14/15 now uses both sets of markers.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--export", type=Path, help="write both reports to a new directory")
    args = cli.parse_args()
    if not __debug__:
        cli.error("run without -O")
    fetch.check("handoff")
    BLOB = (check.BSP / "device-a733/bin/boot0_sdcard_sun60iw2p1.bin").read_bytes()
    elf = t.compile_arm(check.LIB)
    messages = compare(elf)
    ub = build_uboot()
    output = io.StringIO()
    with redirect_stdout(output):
        run_pair(elf, ub, "dram_para", 4096)
        run_pair(elf, ub, "dram_para2", 8192)
        print("PASS (host-side emulation only)")
    if args.export:
        args.export.mkdir(parents=True, exist_ok=False)
    for name, text in (("pmu-compat.csv", messages), ("bootparam.txt", output.getvalue())):
        if args.export:
            (args.export / name).write_text(text, encoding="utf-8", newline="\n")
        else:
            assert text == (check.DOC / "evidence" / name).read_text(encoding="utf-8"), name
        print("OK", name)
