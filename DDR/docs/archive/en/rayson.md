# Rayson RS1G32LO5D2FDB-31BT on A733

[Engineering guide](README.md) · [中文评审](../06-rayson.md) · [Annotated FEX](../../../work/RS1G32LO5D2FDB-31BT.fex) · [Values only](../../../work/RS1G32LO5D2FDB-31BT-no-comments.fex) · [Test record](experiment-template.md)

**Status — single-frequency candidate for offline review.** No physical board, validated boot image, PMU execution or temperature and stress results are available. The [manufacturer listing](https://www.szrayson.com/product_23/137.html) places the exact `-31BT` suffix in the LPDDR5 6400 class. The initial 3600 MT/s target is a bring-up choice. The [Rev. 1.1 datasheet](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) has two discrepancies to resolve with the supplier before relying on this configuration.

## Before power-on

1. Confirm the suffix, die revision and LPDDR5 compatibility. Pages 4, 6 and 11 refer to LPDDR5. The MR8 entry on page 15 describes LPDDR5X. Obtain the applicable errata and later read MR5, MR6 and MR8 on both channels.
2. Check the single-rank ball map. Page 7 labels R10 as CS1_B while the single-rank note on page 8 lists CS1 as NC. Verify both CS0 signals, reset, reserved balls, ZQ_A with the specified 240 Ω ±1% connection to VDDQ and the actual CA/DQ/DMI/RDQS/WCK mapping.
3. Trace the actual PMIC outputs to VDD1, VDD2H/L and VDDQ. Verify tolerance, ramp sequence and MR13 supply mode. The library requests DCDC7 and ELDO1 at 1080 mV each, and DCDC6 at 500 mV with this input. Output names on another board cannot identify the target nets. The [A7A and PRO3 comparison](power-and-training.md#power) explains why the ELDO1 setting may be 1075 mV and why `0x3200` does not address VDD2L.
4. Verify the Boot0 template, active FEX group and cached data. Preserve the existing image and a recovery path. The two FEX files are independent `[dram_para]` sections.

## Deriving the candidate

The manual gives a single 4 GiB package, two x16 channels and one rank each. In BG mode, two BG bits, two BA bits, 16 row bits and ten effective column bits including burst addressing give `2^(2+2+16+10) × 16 × 2` bits. The corresponding geometry words are `0xa10a` and `1`. A configuration of the same capacity can use different rank and row counts.

[A7A group 7](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L261) matches this organization. The candidate changes four of its 32 inputs. It retains all 14 MR inputs. Check the [exact word matrix](../../evidence/matrix.csv) and [read sites and write-back](../../evidence/reads.csv). Each entry has a four-byte little-endian slot at `4 × index`.

| Word | Field without `dram_` | How to interpret this candidate |
| ---: | --- | --- |
| 0 | `clk` | **2400 → 1800**. WCK 1800 MHz, 4:1 ratio, CK 450 MHz, target 3600 MT/s. |
| 1 | `type` | 9 selects the V0.601 LPDDR5 path. 8 selects its LPDDR4 family path. |
| 2–4 | `dx_odt / dx_dri / ca_dri` | Inherited SoC receive termination, output drive and command/address settings. See the bit experiment below. |
| 5 | `para0` | Zero placeholder. No read observed on this path. |
| 6–7 | `para1 / para2` | Geometry and topology as above. `para2[31]` can override size. Successful replay yields `0x10000001`. |
| 8 | `mr0` | Zero placeholder, no observed read. |
| 9–10 | `mr1 / mr2` | Input zeros. The host ORs timing codes into these words, yielding `0x80 / 0x88`. Check latency compatibility at the target frequency. |
| 11 | `mr3` | `0x06` selects BG with DBI off. The drive code is inherited. |
| 12–14 | `mr4 / mr5 / mr6` | Slots for temperature/refresh, manufacturer and revision. No reads of these FEX slots in this run. |
| 15–16 | `mr11 / mr12` | DRAM-side termination and initial CA Vref. Both need board validation. |
| 17 | `mr13` | Check the VDD2 arrangement and bit 7. |
| 18 | `mr14` | The first training message uses `0x34` for both MR14 and MR15. |
| 19–21 | `mr16 / mr17 / mr22` | Initial FSP0, ODT controls and link ECC off. The MR17 message is `06 2e 06 2e`. |
| 22–23 | `tpr0 / tpr1` | `tpr0[16]` changes rail requests. `tpr1[31]` affects saved training data. The lower constants are incompletely understood. |
| 24 | `tpr2` | **0x170b0703 → 0**. Multi-frequency divider table. Unread in this single-state case. |
| 25 | `tpr3` | **0x3800 → 0x3200**. DCDC6 request falls from 560 to 500 mV. Other fields affect PMIC selection and data mapping. |
| 26 | `tpr6` | `[14:8] = 0x35` affects PHY programming. The physical quantity remains unresolved. |
| 27 | `tpr10` | `0x325f0000` supplies SequenceCtrl `0x125f` and permits saving. With bit 30 clear, bit 29 clears after save. Bit 31 needs more work. |
| 28–29 | `tpr11 / tpr12` | Zero placeholders. No reads observed. |
| 30 | `tpr13` | **0x65 → 0x61**. Bit 0 skips geometry discovery, bit 2 disables DFS when clear, bit 6 enables CH1. PHY training still runs. Bit 5 remains unresolved. |
| 31 | `tpr14` | Zero placeholder. No read observed. |

The [pre-G DMEM table](../../evidence/dmem.csv) uses the community ABI as a decoding aid. These bytes show what the host prepared. The final device state requires an actual mode-register read. The [variation table](../../evidence/changes.csv) includes deliberately synthetic inputs for comparing branches. Keep them off the board.

## Electrical evidence and open questions

Seven LPDDR5 groups across three BSP configurations share `0x0e0e0e0e`, `0x0f0f0f0f` and `0xec030e0f`. These are common board inputs. During [96 single-bit trials](../../evidence/phy-bits.csv), the two DX words changed C-phase P0 CSR writes under masks `0x0f0f0f0f` each. CA showed `0xff030f0f`. Later PIE writes can overwrite fields. Hardware reset values, calibrated impedance in ohms and board margin remain unverified.

At CK 450 MHz, 280 ns corresponds to 126 cycles. The observed refresh field in `RFSHSET1TMG1` is 171 cycles under the reference interpretation. `RFSHSET1TMG2` gives 41 and 4 cycles for the 90 ns and 7.5 ns checks in the selected mode. [Controller observations](../../evidence/controller.csv) include both channels. Verify real refresh mode, RFM, MR27/MR57 and temperature behavior on the target.

## What to collect next

Keep a [separate test record](experiment-template.md) for each change. Capture the entry buffer, every training result, DMEM before the next state, and controller timing changes. Confirm address boundaries and aliasing across the full capacity, per-channel behavior, load, repeated cold and warm boots, retention and temperature. Qualify DFS separately after the single-state baseline is stable. See [the full field table](../04-fex.md) and [MR and TPR experiments](../05-mr-tpr.md) for more detail.
