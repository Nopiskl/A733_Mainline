[Engineering guide](README.md) · [Replay](replay.md#training) · [中文供电](../09-power.md) · [32 项参数](../10-parameters.md) · [社区训练](../11-training.md) · [问答](../12-discussion.md)

# A733 LPDDR5 power, configuration and PHY training

**Establish the boot image and the 32 input words first.** A working memory test does not establish the voltage at a DRAM ball. An ARM write to a training message does not establish which command the PHY later issued. This guide distinguishes the two when reviewing the Rayson candidate or porting an existing board.

<a id="power"></a>

## Which firmware and supply rails apply?

Radxa's [A7A](https://docs.radxa.com/en/cubie/a7a/hardware-use/hardware-info) uses LPDDR5. Its AW2501 configuration also carries group 10 for the A7Z LPDDR4 family. Without a valid cached parameter set, the selection experiment with ADC1 at 608 mV chose group 2 for PH16 low and group 10 for PH16 high. Check the final buffer after Bootparam loading. The [release comparison](../09-power.md#evidence) includes the exact boot-block lengths and hashes. R6 CLI and KDE shared an ordinary V0.601 Boot0 block. The R9 KDE sample embedded [V0.6036](../../../../u-boot/awbin/a733/ddr.bin) in SPL. These observations apply to the specified samples.

The [A7A v1.10 schematic, pp. 4–6](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4) and PRO3 LPDDR5 drawing route DCDC7 to VDD2H and ELDO1 through RP198 to VDD2L. DCDC6 supplies the SoC's VCC-DRAML and the DRAM's VDDQ via RP15, with RP20 open. The [A733 design guide](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram) gives the nominal supply levels. Confirm the actual assembly before using these connections on another PCB.

| Input and firmware | DCDC7 / VDD2H | ELDO1 / VDD2L | DCDC6 / VDDQ and DRAML |
| --- | ---: | ---: | ---: |
| Schematic nominal, mV | 1050 | 900 | 500 |
| PRO3 main or R6 A7A group 2, V0.601 | 1080 → 1080 | 1080 → 1075 | 560 → 560 |
| Same PRO3 input, LPDDR5-V0.12 SD template | 1050 → 1050 | 900 → 900 | 560 → 560 |
| R9 A7A group 2, V0.6036 | 1120 → 1120 | 1120 → 1100 | 560 → 560 |

Arrows show the ARM request and decoded PMIC setting in mV from separate Boot0 driver experiments. ELDO1 uses 25 mV steps in this range. The [driver](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117) rounds down. For 1080 mV the code is `(1080 - 500) // 25 = 23`. This explains a 5 mV difference. The remaining 175 mV above the nominal 900 requires investigation.

- V0.601 with `type=9` and `TPR3[20]=0` uses `TPR0[16]` to request either 1080 or 1200 on both rails. Clearing `0x4040` leaves bit 16 clear. No independent 900 mV choice was observed. The LPDDR5-V0.12 PRO3 run skipped this input. V0.6036 also used `TPR0[27:20]` in the R9 case.
- `TPR3[15:8]` is the third request in 10 mV steps, with 500 as the zero fallback. Changing `0x3800` to `0x3200` selects 500 in place of 560 for **both I/O loads**. ELDO1 is unchanged. Preserve bits 19–16 for mapping and bit 20 for PMIC selection.
- Both V0.601 samples passed `MR13=00` and `MR19=10` in hexadecimal to the PHY. These suggest dual supplies and the high-speed core operating point. Clock changes can occur while the switched circuitry remains on VDD2H. This could hide a supply issue during a short test. It does not establish automatic voltage compensation or the manufacturer's intent.

For [Rayson](rayson.md), 1075 mV would exceed the stated 970 mV independent VDD2L maximum by 105 mV if actually present under that condition. Equal requests cannot establish compliance with a single-supply configuration. Verify the populated device, its required mode, power sequencing, MR13 and MR19 writes and simultaneous VDD2H/L and VDDQ waveforms. LPDDR5 MR13 is write-only. A later [Linux regulator report](https://forum.radxa.com/t/cubie-a7a-v1-10-which-lpddr5-part-is-used-and-why-is-eldo1-vdd2l-at-1-075-v/31924) cannot establish the waveform during training.

<a id="inputs"></a>

## Which of the 32 words does training adjust?

The five A7A LPDDR5 groups and PRO3 main each read 24 words and skip eight. Across A7A's 24 MR/TPR fields, six vary, eleven remain identical yet are read, and seven are skipped. For a single frequency, Rayson also skips TPR2. PERF1 skips both TPR2 and MR14. See the [per-path data](../../evidence/training-paths.csv) and [full field description](../10-parameters.md).

| Fields in the six multi-frequency cases | What the evidence supports |
| --- | --- |
| MR14, TPR6 | Conditional seeds with corresponding readback paths. The saved results can differ by location. ARM did not replace the input slots with those results. |
| MR12 | CA reference voltage in the input message. The vendor firmware's actual sweep remains unknown. |
| DX_ODT, DX_DRI, CA_DRI, MR3, MR11, MR17 | Drive, termination and modes affect the available margin. There is no evidence of a search for the best combination of board settings. |
| CLK, TYPE, PARA1, PARA2, TPR0, TPR3 | Rate, protocol, geometry, rails and wiring. Geometry probing is a separate step. |
| MR1, MR2, MR13, MR16, MR22 | Timing and protocol selections that must agree across the controller, PHY and memory device. |
| TPR1, TPR2, TPR10, TPR13 | Steps, frequency selection, result handling, discovery and channels. |
| PARA0, MR0, MR4, MR5, MR6, TPR11, TPR12, TPR14 | No input reads in these paths. Keep the layout intact. |

The [V881 tuning guide](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/en/hardware/dram/ddr-param/) explains electrical concepts. Use the A733 host trace to establish each TPR field. Board-dependent settings can vary with stuffing and routing. Keeping coordinated protocol operations in the library reduces the number of independent settings. The code gives no basis for attributing this choice to an intention to restrict customers.

**Examples of fixed values.** V0.601 ORs LPDDR5 MR1 with `0x80` and MR2 with `0x88`. LPDDR4 MR2 becomes `(input & ~0x7f) | 0x3f`. Separate sweeps of all 256 input bytes produced 64 outputs on PERF1 LPDDR5 and two on EVB1 LPDDR4. During the save routine LPDDR5 MR16 follows `05 → 04` around MR14/15 reads. LPDDR4 MR13 follows `c8 → 80` around MR14 reads. Clearing the sequence field requests a fallback. PRO3 used `0x031f` on all four launches. A7Z used `0x031f` first, then `0x021f`.

## Where do the results go?

With the tested PRO3 settings, the ARM save routine stores 72 seven-bit PHY readings at `buf+0x80…0xc7`, four MR14 bytes at `+0xc8` and four MR15 bytes at `+0xcc`. The four input slots written were PARA2, MR1, MR2 and TPR10. The [marker experiment](replay.md#training) manually carries the extension to a new invocation. Persistence across power loss requires separate evidence.

| TPR1 bit 31 | TPR10 bit 29 | MR14/15 source at P1–P3 | P0 | Save after success |
| ---: | ---: | --- | --- | --- |
| 0 | 1 | Table | Table | Yes |
| 0 | 0 | Host skips fill | Host skips fill | No |
| 1 | 1 | Table | Table | No |
| 1 | 0 | Table | Extension | No |

With TPR10 bit 31 set in the last case, P0 duplicates the first four extension MR bytes. A skipped fill leaves zeros in the model. It does not establish zero Vref on a device. See the [five message traces](../../evidence/training-mr14.csv).

<a id="community"></a>

## How does the community implementation train memory?

The [SPL host](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924) sets up both controllers and the PHY. It loads the ARC EM4 executable into IMEM, writes a board-specific message into DMEM, applies pin mappings and releases the embedded CPU. It services the mailbox until success (`0x07`), fatal error (`0xff`) or timeout. Success leads to PIE loading, controller updates and normal mode. A failed dual-rank attempt can trigger a single-rank retry. A 12 Gbit die density can trigger another initialization with a different address map.

The [PMU dispatcher](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1684) selects steps and applies further conditions. The code searches CA timing windows, aligns WCK to CK using 15 phase samples and provides data self-test, deskew and weighted two-dimensional eye calculations. A bad starting point may prevent even the first test transfer. No input is guaranteed to be automatically corrected. The [source walkthrough](../11-training.md) traces actual calls, including the bit 6 path through step 19. The [v2 author report](https://lore-kernel.gnuweeb.org/u-boot/20261212222452.2930528-1-alastair%40d-silva.org/) covers Orange Pi 4 Pro at 3600 MT/s. This project has not validated the two patches together on hardware.

The community table and A7A group 0 share MR11, MR12, MR14/15 and `SequenceCtrl=0x125f`. Expanding the table's `0x35` broadcasts gives **156 addresses**. Each of the six V0.601 multi-frequency cases changes exactly those addresses when TPR6 changes from `0x3514` to `0x3414`. Two table lines account for all 72 PHY addresses read by the save function. [Address-by-address data](../../evidence/tpr6.csv) establish the overlap. The physical units of TPR6 and equivalence of the firmware algorithms remain open questions.

See [PMU compatibility and Bootparam](pmu-and-bootparam.md) for a byte comparison of the community message and the V0.601 host inputs, including what changes after U-Boot saves calibration data.
