# How the A733 brings up LPDDR5

[All nine chapters](../README.md) · [中文正文](../zh-CN/README.md) · [Sources and input hashes](../../references/README.md)

## Which code runs when the board starts?

The [Cubie A7A SD target](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L101-L107) copies a prebuilt Boot0 and updates its board parameters. That explains why a board can boot even though the public A733 object in `spl-pub` contains a short `init_DRAM` that returns zero. The [nboot source](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73-L85) shows how the caller passes the argument. The packaged SD image establishes which implementation receives it.

The V0.601 ELF preserves function boundaries and relocation records. Of the 308 bytes in `init_DRAM`, 76 belong to relocations. The remaining 232 bytes match one location in the SD image, file offset `0x2bdc`. Decoding the linked calls leads to `dram_vol_set` and `mctl_core_init` at the independently matched addresses. The [function matches](../../analysis/aw601_match.csv) and [decoded branches](../../analysis/aw601_branches.csv) describe these two checks.

Boot0 selects a parameter group and then tries to load a 2048-byte Bootparam block. A valid block can supersede the group just selected. Consequently, the group printed at boot and the data received by `init_DRAM` can differ.

## How do we know which instruction changed a timing field?

In the A7A group 2 replay, `mctl_com_set_channel_timing` passes the constant 42 to `auto_cal_timing` at offset `+0x470`. At the F0 count clock of 450 MHz, 42 ns takes 18.9 cycles. Rounding up gives a tRAS minimum of 19. The preceding call rounds 21 ns up to 10 cycles. The controller receives their sum of 29 for tRC. At 100 MHz the two calls round to 5 and 3. Rounding their combined 63 ns just once would give 7 and miss the actual value of 8.

In a [second replay](../evidence/lp5-timing.csv), only CH0 received 52 in place of 42. Its F0 counters changed to 24 and 34. CH1 retained 19 and 29. Both runs used the same FEX and library. The temporary change was made to a CPU register inside the emulator.

The [six A7A runs](../evidence/lp5-scan.csv) also distinguish two failures that both return zero. With fixed geometry the first PMU error stops initialization before any training data is saved. With automatic scanning the same error can cause a single-rank retry. A bit flip in the final memory check also causes a zero return, even though the size and training results have already been written to SRAM. The simulated PMU replies, memory aliases and bit flip only test the ARM control flow.

## Why does changing one parameter sometimes have no effect?

In the [PRO3 example](../04-fex.md), a four-state run reads 24 of 32 words. Only MR1, MR2, PARA2 and TPR10 receive writes to the base table. MR1 and MR2 acquire forced bits before training. PARA2 receives the calculated size. TPR10 records how later boots should choose initial values.

For example, writing zero or eight to MR2 produces the same message byte. MR17 illustrates a different behavior. Two slots acquire additional bits while the input word itself stays unchanged.

```c
p->dram_mr2 |= 0x88;
for (unsigned i = 0; i < 4; ++i)
    msg->mr17[i] = p->dram_mr17 | ((i & 1) ? 0x28 : 0);
```

The [PRO3 access trace](../evidence/pro3-parameters.csv) records eight writes each to MR1 and MR2, one per channel and timing group. It also shows why a final snapshot can be misleading. With `TPR10=0x20000000`, the DMEM loader first writes `0x231f0000` back into the parameter buffer. After saving the results, `init_DRAM` clears bit 29 to leave `0x031f0000`. Starting from zero produces the same final word in a single write and skips the save.

Training can find a sampling point within a working signal window. It relies on the correct supply rails, signal routing, geometry and protocol being in place. The [MR14 experiment](../evidence/training-mr14.csv) shows that even the source of an initial voltage reference depends on the selected frequency state and the previous boot.

## What survives a power cycle?

The ARM code programs the controller and PHY, loads ARC instructions into IMEM, and supplies state-specific data through DMEM. On the four-state path the PMU runs at P1, P2, P3 and P0. The host consumes timing feedback immediately. After all four runs it can also save 72 seven-bit PHY codes and eight MR14/15 readbacks in the 80 bytes following the basic parameters.

Boot0 passes the basic words to the U-Boot header and a full copy of Bootparam to a separate location. [BSP U-Boot](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111) sets TPR1 bit 31 when processing an update request. The [MMC callback](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_flash/mmc/sdmmc.c#L126-L141) writes four sectors at LBA 24496 in the examined SD layout. On the next boot the saved PHY codes can be applied at every frequency state. Only P0 uses the saved MR data in the tested configuration. Both boots still start the PMU four times. The [two-boot experiment](../evidence/bootparam.txt) used synthetic readbacks and simulated storage.

For example, the seven low bits read at `0x0a92009c` occupy byte `0x80` in `ddr_info`. The start of `ddr_info` is at byte `0x400` of Bootparam. The saved byte therefore reaches `0x4a1ff480` before U-Boot relocation and LBA 24498 at offset `0x80` in the simulated SD image. On the next boot, each frequency state first writes the common `0x35` value and then restores the saved byte.

## What changes in the community implementation?

The [community host driver](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924-L974) expands register tables, patches a message template and launches ARC firmware. The four per-lane entries beginning at [PHY address 0x0a92009c](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L208) cover 144 addresses. With the AC and DBYTE entries the set reaches 156, exactly the addresses affected by TPR6 in the V0.601 tests. The host still tries rank configurations and can repeat initialization for 12 Gbit dies. This driver has no observed counterpart to the BSP Bootparam persistence path.

The [community ARC program](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1684) implements its own calibration algorithms. In one controlled single-state comparison, all 262 input bytes matched the community template. The original A7A profiles differed by 6 and 23 bytes at P0. The [message comparison](../evidence/pmu-compat.csv) ends before ARC execution. Identical training results and drop-in compatibility remain unproven. These community commits are distinct from the [official snapshot](https://github.com/u-boot/u-boot/blob/af98660d5964864feb70e7a7b5d963725e11c1fd/arch/arm/mach-sunxi/Makefile) used for comparison.

## Why does ELDO1 differ from the schematic?

For the examined PRO3 and A7A wiring, DCDC7 feeds VDD2H, ELDO1 feeds VDD2L, and DCDC6 feeds both SoC DRAML and DRAM VDDQ. TPR3 bit 20 selects the regulator mapping. TPR0 bit 16 chooses a single request for the first two outputs. TPR3 bits 15 through 8 specify the third in 10 mV units.

An ELDO1 request of 1080 mV becomes 1075 mV with the [driver’s 25 mV step](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L107). The 175 mV difference from the schematic’s 900 mV comes from the shared request policy. Changing TPR3 from `0x3800` to `0x3200` changes DCDC6 from 560 to 500 mV while leaving ELDO1 alone. The [A7A schematic](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4) identifies the connections. Actual pin voltages during training and frequency changes still require measurements.

[The voltage trace](../09-power.md) · [中文供电分析](../zh-CN/09-power.md) · [Earlier studies and experiments](../archive/README.md)
