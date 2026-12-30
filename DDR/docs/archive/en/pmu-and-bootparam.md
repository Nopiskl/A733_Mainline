[Guide](README.md) · [Training](power-and-training.md#community) · [Reproduce](replay.md#handoff) · [中文 · PMU](../13-pmu-compat.md) · [中文 · Bootparam](../14-bootparam.md)

# A733 LPDDR5 training messages and cached results

**One controlled A7A profile matches the community SPL's entire 262-byte input message. Interchangeability with the V0.601 firmware remains unverified.** The second experiment follows 80 bytes of synthetic calibration results through Boot0, BSP U-Boot, a simulated SD write and the next startup. It explains why a board that reuses training results can still report four rounds of PMU training.

The tests use the ordinary AW2501 SD Boot0, V0.601 ARM object, Radxa U-Boot `4c7078cfdf7f`, community ARM driver `32a54a0203d7` and community ARC code `57c2d3202c9d`. These revisions and results are specific to the [pinned inputs](../../../references/inputs.csv). The experiments run selected ARM routines with simulated peripherals. Neither ARC firmware ran here.

## What the PMU receives

The ARM host programs clocks and PHY registers, loads a program into IMEM, fills DMEM and starts the ARC EM4 inside the PHY. `SequenceCtrl` is a bitmap that selects stages. The [community firmware](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/doc/board/allwinner/a733-pmu.rst#L16-L37) implements the algorithm independently in C. Its dispatcher interprets inputs and runs its own training code.

The [comparison](../../tools/handoff.py#L249) compiles the [message structure](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L110) with the [community initializer](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307). The reference is 3600 MT/s with dual rank and pin swizzling enabled. Under those conditions [the host adjustments](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924-L956) leave the initializer unchanged. Physical pin permutations and other PHY state are separate inputs.

| A7A profile | PMU launch order | P0 rate | Bytes differing from reference at P0 |
| --- | --- | ---: | ---: |
| Group 0, original | P1, P2, P3, P0 | 4800 MT/s | 6 / 262 |
| Group 2, original | P1, P2, P3, P0 | 3600 MT/s | 23 / 262 |
| Group 0 with only `dram_clk=1800` and `dram_tpr13=0x61` changed in memory | P0 | 3600 MT/s | **0 / 262** |

The [nine pre-execution snapshots](../../evidence/pmu-compat.csv) list differing byte offsets, counts and hashes. The matched message has SHA-256 `95835c8ecc84ff66c4c7bbbe4a562bc4222b77bdbb43187fc6e2d30770e8c3d5`. Group 2 differs even at the same rate because its Pstate flags, MR settings and CA Vref differ.

Three more observations help evaluate a firmware substitution.

- **Initialization data.** Each Boot0 snapshot contains the 1,334-byte [LPDDR5 data array](../../../analysis/aw601_match.csv#L3) at DMEM byte offset `0x46a`. The region beyond the 262-byte message contains 636 nonzero bytes. The community [host clears this region](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L436-L448) and ARC [initializes some data later](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1663-L1679). All 30 bytes from the four scalars, five-byte command table and 21-byte sequence map match at their respective offsets across all nine snapshots. The other data still needs tracing.
- **Stage selection.** Both use `0x125f` for these profiles. V0.601 also forwards test masks `0x127f`, `0x1a5f` and `0x1fff` from TPR10 bits 28–16 to DMEM `+0x10` in all four group 2 rounds. The [community definitions](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L88-L107) and [dispatcher](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1735) show no independent stages for bits 5 and 11. The vendor firmware may reserve those bits. The host trace alone cannot determine whether the vendor ARC acts on these bits.
- **Feedback.** Conditional [community writes](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1473-L1546) overlap the [vendor host reads](../../../analysis/lp5_mmio.csv#L810). The four channel 0 ranges are `0x26–27`, `0x28–2b`, `0x2c–2f` and `0x30–31`. Channel 1 adds `0x1b` bytes. Injecting `0x0404` at `+0x28` moved the candidate read-to-write field in RANKTMG1 from 19 to 23 in the [host experiment](../../../analysis/feedback.csv#L3). That verifies consumption of a synthetic result. Actual ARC calculations and signal margins still require measurement.

A substitution test should hold the board, host, wiring, clocks, supplies, PHY state and message constant. Account for which side initializes DMEM. Establish a baseline over multiple cold starts, then compare the two firmwares on mailbox status, per-channel feedback, PHY calibration, MR readback, final DDRC timings and memory stability. Include the cached path below.

<a id="cache"></a>

## How calibration survives a reboot

On the [A7A configuration](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/configs/radxa-cubie-a7a_defconfig#L109-L113), an empty or invalid Bootparam makes Boot0 copy 128 bytes from the selected header group and request a write. V0.601 saves results after the four PMU launches when TPR1 bit 31 is clear and TPR10 bit 29 is set. Unless bit 30 is set, it clears TPR10 bit 29 after saving.

| Bootparam offset | Offset in `ddr_info` | Contents |
| --- | --- | --- |
| `0x018` | — | Update request in bit 0 of `transfer_flag` |
| `0x400–47f` | `0x00–7f` | 32 parameter words including host changes. TPR1 and TPR10 are words 23 and 27 |
| `0x480–4a3` | `0x80–a3` | Nine lanes × four DBYTEs, low seven bits of each halfword starting at `0x0a92009c` |
| `0x4a4–4c7` | `0xa4–c7` | Another 36 values starting at `0x0a92009e` |
| `0x4c8–4cf` | `0xc8–cf` | Four MR14 readbacks followed by four MR15 readbacks |
| `0x600–60f` | — | Four SoC identity words checked by this Boot0 |

The [address table](../../evidence/tpr6.csv) uses lane stride `0x200` and DBYTE stride `0x2000`. Each MR is packed in CH0/R0, CH0/R1, CH1/R0, CH1/R1 order. The [save routine](../../../analysis/lp5_calls.csv#L357) issues MR16=`0x05` before reading MR14 and MR15 and MR16=`0x04` afterwards.

1. **Boot0 transfers two copies.** At SD image offsets `0x17156–0x17164` it calls `0x2da0` to checksum and copy all 2 KiB to `uboot_base + 0x1ff000`, normally `0x4a1ff000`. The separate 128-byte copy at `0x17174–0x17180` goes into the U-Boot header and omits the training extension.
2. **BSP U-Boot preserves and updates the full copy.** [reserve_boot_param](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/common/board_f.c#L487-L510) checks its checksum and magic, then preserves it in `gd->boot_param`. During normal boot, [board_late_init](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/board/sunxi/board_common.c#L739-L781) calls [sunxi_bootparam_down](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111). The read test accepts any nonzero request field. The default path sets TPR1 bit 31 and clears request bit 0.
3. **The MMC callback recomputes the checksum.** [The write](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/mmc/sdmmc.c#L126-L141) requests four 512-byte sectors starting at [24504](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/mmc/mmc_def.h#L42) [minus eight](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/sunxi_flashmap.c#L72-L75). Boot0 also reads LBAs 24496–24499 in this SD layout. Other media require their own mapping.
4. **On the next boot**, valid magic, Boot0 checksum identity, block checksum and chip identity let Boot0 retain `ddr_info`. If the request remains clear, U-Boot skips the next write. When the kernel FDT contains `/dram`, [the fixup](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/board/sunxi/board_helper.c#L75-L111) can expose the working copy through `dram_para00` to `dram_para95`. These properties do not establish that the write succeeded.

## What changes on a cache hit?

The [two-start replay](../../evidence/bootparam.txt) tags 72 PHY values and eight MR reads. The program passes the resulting bytes through the actual Boot0 load and transfer routines, selected compiled Radxa C functions and an in-memory MMC device. It preselects each FEX group and uses a fixed simulated chip identity. A separate [selection test](../../../analysis/bsp_boot0/parameter_source.csv) covers ADC and GPIO behavior.

| Observation | Group 0 | Group 2 |
| --- | --- | --- |
| TPR10 before and after saving | `325f0000 → 125f0000` | `b25f0000 → 925f0000` |
| Cached P1–P3 MR14/15 | Eight copies of `2e` | Eight copies of `1d` |
| Cached P0 MR14 | `20 21 22 23` | `20 21 22 23` |
| Cached P0 MR15 | `24 25 26 27` | `20 21 22 23` |
| Saves and sector writes, first → next | 1 → 0 saves, 4 → 0 sectors | Same |

Both groups initially store all eight MR markers. Clearing only TPR10 bit 31 after loading group 2 makes P0 use the independent MR15 markers. In a separate group 0 test, setting TPR10 bit 30 kept bit 29 set. The next boot used the original PHY and MR seeds despite successful storage.

On a regular cache hit, all four rounds first program `0x35`, then restore the same 72 cached PHY codes before PMU launch. Only P0 switches to the saved MR data. The P1/P2/P3/P0 values at DMEM `+0xce` change from `1,1,1,0` to `1,1,1,1`. The [community ARC code](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L3575-L3593) uses this byte to control some margin checks. The vendor host still launches all four rounds with `0x125f`. The host's 75 DFS commands match across both starts for each profile.

**Failure cases matter.** An invalid checksum or a changed Boot0 or chip identifier triggers parameter fallback. A valid cache followed by a simulated failure at the first PMU launch instead returns zero from `init_DRAM`. The outer U-Boot function also returns success when a simulated MMC write fails because it discards the callback's result. For board debugging, compare a read-only media snapshot with the next Boot0 input, including the extension. Real persistence, ARC behavior and any change in boot time remain unmeasured.
