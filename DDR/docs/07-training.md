# 07 What does A733 training produce, and how does U-Boot preserve it?

[English contents](README.md) · [简体中文](zh-CN/07-training.md)

A signal travels from a DRAM pin to the SoC. When should the PHY sample it? Too early and the level may still be settling. Too late and the next bit may already be arriving. Even at the same frequency a neighboring line may need a different delay. Training sends and receives real patterns to find usable timing and voltage windows on this board, with this device and frequency, and chooses operating points with margin.

Some results go straight into the PHY. Others feed back to the controller. Allwinner's `libdram` reads a smaller subset for BSP U-Boot to save. Follow those three paths and it becomes clear why a second boot can receive training data and still run four rounds.

## How does one round start?

This C reconstruction follows the [V0.601 ARM execution order](../analysis/lp5_calls.csv) on the usual LPDDR5 path. It omits extra arguments, diagnostics and polling details. Here PMU means the microcontroller inside the PHY that executes training firmware. The board's power chip is the PMIC.

```c
int mctl_phy_init(dram_para_t *p)
{
    static const unsigned order[] = { 1, 2, 3, 0 };
    unsigned first = (p->dram_tpr13 & BIT(2)) ? 0 : 3;

    ddrphy_phyinit_C_initPhyConfig(p);
    dwc_ddrphy_phyinit_D_loadIMEM(p);
    for (unsigned i = first; i < 4; ++i) {
        unsigned ps = order[i];
        ddrphy_phyinit_C_initPhyConfigPsLoop(ps, p);
        dwc_ddrphy_phyinit_E_setDfiClk(ps, p);
        dwc_ddrphy_phyinit_F_loadDMEM(ps, p);
        mctl_phy_set_address_remapping(p);
        mctl_phy_set_data_remapping(p);

        unsigned status = dwc_ddrphy_phyinit_G_execFW(ps);
        if (status != 0x07)
            return 0;
        dwc_ddrphy_phyinit_I_loadPIEImagePsLoop(ps, p);
    }
    ddrphy_phyinit_I_loadPIEImage(p);
    return 1;
}
```

The host loads IMEM once. At each state it sets the clock, initial codes, pin maps and DMEM message, then starts the PMU. A reply of `0x07` means that round succeeded. Injecting `0xff` into the first round fails that core initialization attempt. [Success and failure cases](../analysis/cases.csv)

For an example of what happens inside firmware, consider the community CA search. Suppose one CA line passes continuously from delay code 12 through 24. Choosing 18 leaves margin on both sides. Another line can use a different center if its passing range differs. This illustrates the goal of training. The vendor firmware's choice between multiple windows must be distinguished from the [community algorithm](08-pmu.md).

## Which results are used immediately?

The PHY can use calibrated sampling points directly. Delay differences between read and write paths also affect when the controller can issue the next transfer. `mctl_com_set_channel_timing_after_phy` reads feedback from DMEM and PHY registers and updates the DDRC. Read-to-write turnaround is one example. [Injected feedback tests](../analysis/feedback.csv)

After the DFI handshake, multi-state profiles also prepare DFS switching commands. For each of the two A7A groups the first and second boots generated identical lists of 75 commands. Those support runtime frequency switching. The 80 bytes saved in Bootparam have a separate origin.

<a id="save"></a>

## Four rounds produce just one 80-byte record

After successful core initialization [init_DRAM](03-init.md) checks `TPR1[31]==0 && TPR10[29]==1`. Only then does it call `save_phy_2d_training_result` once. `p` points at [ddr_info](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/boot_param.h#L29). The first 128 bytes are the 32 base words. The training results start immediately afterward. Offsets below are hexadecimal.

| Byte offset from p | From Bootparam | Contents | Use on a later cache hit |
| --- | --- | --- | --- |
| `00–7f` | `400–47f` | Parameters and updated fields | Rebuild controller, PHY and message settings |
| `80–a3` | `480–4a3` | First 36 seven-bit PHY codes | Replace 36 initial codes |
| `a4–c7` | `4a4–4c7` | Second 36 seven-bit PHY codes | Replace another 36 initial codes |
| `c8–cb` | `4c8–4cb` | Four MR14 readbacks | P0 MR14 and, in some configurations, MR15 |
| `cc–cf` | `4cc–4cf` | Four MR15 readbacks | Independent use at P0 depends on TPR10[31] |

Combining the [MR transactions during saving](../analysis/lp5_calls.csv#L357-L369) with the [PHY addresses](evidence/tpr6.csv) gives the following layout. This dual-channel, dual-rank example omits PHY access arbitration. `read_mr` and `write_mr` stand for `lp5_sw_mr_rd/wr`.

```c
void save_phy_2d_training_result(dram_para_t *p)
{
    uint8_t *b = (uint8_t *)p;
    for (unsigned lane = 0; lane < 9; ++lane)
        for (unsigned group = 0; group < 2; ++group)
            for (unsigned db = 0; db < 4; ++db) {
                uintptr_t a = 0x0a92009c + 2 * group
                            + lane * 0x200 + db * 0x2000;
                b[0x80 + 36 * group + 4 * lane + db] = readw(a) & 0x7f;
            }

    for (unsigned ch = 0; ch < 2; ++ch)
        write_mr(ch, 16, 0x05);
    for (unsigned mr = 14; mr <= 15; ++mr)
        for (unsigned ch = 0; ch < 2; ++ch)
            for (unsigned rank = 0; rank < 2; ++rank)
                b[0xc8 + 4 * (mr - 14) + 2 * ch + rank] =
                    read_mr(ch, rank, mr);
    for (unsigned ch = 0; ch < 2; ++ch)
        write_mr(ch, 16, 0x04);
}
```

For each lane the code reads four DBYTEs from the first group and then four from the second. In memory each group occupies a contiguous range. On the first lane, `0x0a92009c` and `0x0a92009e` are just two bytes apart. Their saved bytes at `p+0x80` and `p+0xa4` are 36 bytes apart. MR14 and MR15 each use CH0/R0, CH0/R1, CH1/R0, CH1/R1 order. The trace shows a single record across all four states. It gives no direct voltage or time conversion for the seven-bit codes.

### How do we know which lane supplied a byte?

If every register returned `0x35`, even reversing the two groups would look correct. The [first experiment](tools/training.py) numbers reads in execution order and deliberately sets bit 7. The first eight values are `81 82 83 84 85 86 87 88`. A plain copy would retain the top bit. Keeping just seven bits leaves `01 02 03 04 05 06 07 08`, which need not be adjacent in storage.

| Address and lane | Read number | Injected halfword | Observed byte |
| --- | ---: | --- | --- |
| `0x0a92009c`, DBYTE0 lane 0, first group | 1 | `0081` | `01` at `p+0x80` |
| `0x0a92209c`, DBYTE1 lane 0, first group | 2 | `0082` | `02` at `p+0x81` |
| `0x0a92009e`, DBYTE0 lane 0, second group | 5 | `0085` | `05` at `p+0xa4` |
| `0x0a92029c`, DBYTE0 lane 1, first group | 9 | `0089` | `09` at `p+0x84` |

That is why tag 5 ends up later in memory than tag 9 in the [address map](evidence/tpr6.csv). The neighboring `0x0a9200a0` and `0x0a9200a2` also change with TPR6 but the save function never reads them. This distinguishes the 156 addresses influenced by TPR6 from the 72 restored on a later boot. Lane here means a PHY position. Pin remapping determines the corresponding package DQ.

The two-boot experiment below assigns markers `01…48` directly in expected **storage order** so the entire block is easy to compare. At `p+0xa4` the read-order experiment therefore shows `05` and the storage-order experiment shows `25`. Both test the same layout.

## The U-Boot header holds 32 words. Where do the other 80 bytes go?

Boot0 passes two copies of different lengths. The public [update_uboot_info](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L148) conditionally compiles the full-block transfer. Both transfers are visible in the standard SD image.

Consider these adjacent lines on the U-Boot path in [nboot/main/boot0_main.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L158-L168).

```c
#ifdef CFG_SUNXI_BOOT_PARAM
    sunxi_bootparam_format_and_transfer(
        (void *)(uboot_base + SUNXI_BOOTPARAM_OFFSET));
#endif
    header->boot_data.boot_package_size = toc1_head->valid_len;
    header->boot_data.dram_scan_size = dram_size;
    memcpy((void *)header->boot_data.dram_para,
           (void *)sunxi_bootparam_get_dram_buf(), 32 * sizeof(int));
```

The last `memcpy` really does stop at `p+0x7f`. The earlier call explicitly supplies only a destination. Its length becomes clear when we trace the sources, destinations and sizes in the SD image. The extra 80 bytes travel in the first transfer.

| Boot0 file offset | Destination and contents |
| --- | --- |
| `0x17156–0x17164` | Recompute the checksum of all 2048 bytes starting at `0x82ca8` and copy them, including the extension, to `uboot_base + 0x1ff000`. |
| `0x1716c` and `0x17174–0x17180` | Update the size and copy only the 128 basic bytes from `0x830a8` to `uboot_base + 0x30`. |

The A7A [U-Boot base](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/configs/radxa-cubie-a7a_defconfig#L4) is `0x4a000000`. Adding [SUNXI_BOOTPARAM_OFFSET](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/spare_head.h#L79-L80) gives `0x4a1ff000`. Before relocation [reserve_boot_param](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/common/board_f.c#L487-L510) checks the `bootpara` magic and checksum, reserves the full block and points `gd->boot_param` to it. Looking only at `dram_para` in the header will miss the extension.

## Who actually asks the card to write?

On normal startup [board_late_init](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/board/sunxi/board_common.c#L739-L781) calls [sunxi_bootparam_down](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111). Combining the formatting decisions with the call to the storage layer gives this simplified flow.

```c
int sunxi_bootparam_down(void)
{
    typedef_sunxi_boot_param *bp = gd->boot_param;
    if (sunxi_bootparam_check_magic(bp) < 0)
        return -1;
    if (!(bp->header.transfer_flag && BOOTPARAM_DOWNLOAD_MASK))
        return -1;
#ifndef ALWAYS_DRAM_TRAINING
    ((uint32_t *)bp->ddr_info)[23] |= BIT(31);
#endif
    bp->header.transfer_flag &= ~BOOTPARAM_DOWNLOAD_MASK;
    sunxi_flash_download_boot_param();
    return 0;
}
```

The source tests with logical AND `&&`. With a nonzero mask it accepts any nonzero field. The clear operation uses a bitwise mask to clear bit 0. **libdram clears TPR10[29]. Later, U-Boot sets TPR1[31].** They happen at different stages.

[Storage dispatch](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/sunxi_flash.c#L117-L120) reaches the [MMC callback](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/mmc/sdmmc.c#L126-L141), which recomputes the checksum and calls `block_write`. From the [reference sector](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/mmc/mmc_def.h#L42) and [flash map](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/sunxi_flashmap.c#L72-L75), this SD layout starts at `24504 - 8 = 24496` and occupies four 512-byte sectors. Boot0 reads LBAs 24496 through 24499 next time. The separate Bootparam area changes while the FEX and Boot0 header remain intact.

### Follow the first byte all the way to the card

Use the standard SD load address and A7A U-Boot base. The byte read at `0x0a92009c` has offset `0x400 + 0x80 = 0x480` within Bootparam. Copying the whole block preserves that relative position.

| Stage | Location of this byte |
| --- | --- |
| Boot0 saves in SRAM | `0x82ca8 + 0x480 = 0x83128`, also `0x830a8 + 0x80` |
| U-Boot before relocation | `0x4a1ff000 + 0x480 = 0x4a1ff480` |
| After U-Boot reserves the block | `(uint8_t *)gd->boot_param + 0x480`. The pointer may have moved from the previous base. |
| SD write | `24496 × 512 + 0x480 = 0xbf6480`, or `+0x80` in LBA 24498 |
| Next SD load | `((uint8_t *)bp->ddr_info)[0x80]`, later restored to `0x0a92009c` |

Adding `0x80` directly to `24496` would mix bytes and sectors. Another `0x400` bytes precede the DDR area. The second group starts at `0xbf64a4`, MR14 at `0xbf64c8` and MR15 at `0xbf64cc`, all relative to the beginning of the card in this layout. The experiment uses an in-memory array for storage.

Here is the [MMC callback's key test](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/mmc/sdmmc.c#L126-L141) with shorter variable names.

```c
bp->header.check_sum = sunxi_generate_checksum(
    bp, sizeof(typedef_sunxi_boot_param), 1, bp->header.check_sum);
if (!dev->block_write(dev, sunxi_flashmap_offset(FLASHMAP_SDMMC, BOOT_PARAM_COMMON),
                      BOOT_PARAM_SIZE / 512, bp))
    return -1;
return 0;
```

Zero blocks written means failure. There is no equality check against four. One layer up, `sunxi_bootparam_down` calls the download interface and returns zero without propagating its result. Entering the update branch, writing all four sectors and successfully adopting the block next time are three separate events. A successful outer return alone cannot establish all three. The next test feeds the simulated write back into Boot0.

<a id="reuse"></a>

## Does training still run on the second boot?

The [two-boot experiment](tools/handoff.py) injects `01…48` for PHY readbacks, `20 21 22 23` for MR14 and `24 25 26 27` for MR15. These hex values track provenance only. The test executes Boot0 loading and transfer routines, V0.601 ARM code and reserve/write functions extracted and compiled from BSP source. Storage, chip identity and training replies are modeled. [Trace of both starts](evidence/bootparam.txt)

| Observation | A7A group 0 | A7A group 2 |
| --- | --- | --- |
| First TPR10 input → after save | `325f0000 → 125f0000` | `b25f0000 → 925f0000` |
| TPR1 before U-Boot writes | `0 → 80000000` | `0 → 80000000` |
| PMU order on both boots | P1, P2, P3, P0 | P1, P2, P3, P0 |
| Second boot P1–P3 MR14/15 | Table `2e` | Table `1d` |
| Second boot P0 MR14 | `20 21 22 23` | `20 21 22 23` |
| Second boot P0 MR15 | `24 25 26 27` | `20 21 22 23` |
| Save calls and sectors requested | 1 → 0 calls, 4 → 0 sectors | Same |

Group 2 really did save all four MR15 readbacks. Clear only `TPR10[31]` on the next entry and P0 uses those distinct tags again. The 72 PHY codes behave differently. All four states write `0x35` first, then overwrite it with the same historical set. Immediately before the PMU starts, all 72 low-seven-bit values match.

Both boots use `SequenceCtrl=0x125f`. DMEM `+0xce` changes from `1, 1, 1, 0` to all ones. The [community firmware](08-pmu.md) uses this byte to change some checks. U-Boot's “not training” comment therefore cannot mean the PMU never starts. The ARM trace leaves open which operations the original ARC skips and how much time it saves.

Several controls help define reuse. Setting only `TPR10[30]` still allows saving but the next start uses table values. An invalid checksum, Boot0 identifier or chip ID falls back to header parameters. A valid cache with a failed first training round returns zero from `init_DRAM`. A simulated write failure can still produce zero from the outer download function.

### How can we distinguish reuse from another save?

Look at the [write counts for consecutive starts](evidence/bootparam.txt). The first boot writes each of the 72 addresses once per state. The second makes 144 writes per state. The higher count actually reveals reuse. The common `0x35` goes in first, then individual saved values overwrite it. `dram_tpr6` remains `0x3514`. Checking only the FEX or the first write makes the two runs look identical.

Now follow data in the other direction. The first boot reads those 72 positions and both sets of MRs near the end. U-Boot then requests a four-sector write. The second boot enters G four times again but makes neither the save reads nor a new write request. It used the previous result without producing another persistent record.

Cache validation fails before `init_DRAM`, when the header is still available as a fallback. A PMU error with a valid cache happens inside the library. The tested fixed-geometry A7A path did not discard the cache and retry from the header. A [possible single-rank retry during automatic scanning](03-init.md) belongs to the organization probe and is independent of cache validation.

## Does community U-Boot write the same record?

The [community host's finishing sequence](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L799-L814) also writes `05` to MR16, operates on MR14 and MR15 and writes `04` to MR16. The zero arguments in the middle are easy to misread.

```c
mctl_write_mr_all(0U, 16, 0x05);
mctl_write_mr_all(1U, 14, 0x00);
mctl_write_mr_all(1U, 15, 0x00);
mctl_write_mr_all(0U, 16, 0x04);
```

This excerpt from Alastair D'Silva's A733 driver (GPL-2.0+) omits error checks. The [helper](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L390-L419) writes its first argument into the command-type field. Type 1 in the two middle commands matches the read encoding in [mctl_read_mr](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L994). This path waits for command completion without collecting and packing the four channel/rank results. The argument `0x00` does not establish that trained Vref was cleared.

Community SPL uses the trained PHY and finishes controller setup during this boot. The examined [A733 driver](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1269) has no observed counterpart to the 80-byte save, later U-Boot card write and restoration on the next boot. The [official snapshot](https://github.com/u-boot/u-boot/blob/af98660d5964864feb70e7a7b5d963725e11c1fd/arch/arm/mach-sunxi/Makefile) used here also lacks this A733-specific implementation.

[Contents](README.md) · [Parameter conditions](05-mr-tpr.md) · [Vendor and community PMUs](08-pmu.md)
