# 04 What each of the 32 LPDDR5 words in sys_config.fex controls

[English contents](README.md) · [简体中文](zh-CN/04-fex.md)

With [Allwinner's main PRO3 group](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex#L118-L150), V0.601 in the standard SD Boot0 read **24 of the 32 words** and wrote to **four**. Only one of the four directly controls saving training results. The individual channel, rank and lane readbacks live beyond the table.

### Two easy naming traps in FEX

`[dram_para2]` and `dram_para2 = 0x1001` can appear just a few lines apart. Brackets identify an entire board profile containing 32 words starting with `dram_clk`. Without brackets, `dram_para2` is the eighth word inside that profile. It describes width, ranks and capacity. Selecting group 2 has no inherent connection to selecting two ranks.

Likewise, `dram_mr14` uses the LPDDR5 MR14 encoding to supply an initial DQ receiver reference voltage to the chip. `dram_tpr14` is an Allwinner parameter name. The A733 reads MR14 here and skips TPR14 entirely. The shared suffix tells us nothing about their functions.

Follow `dram_mr14` through the buffers. Slot 18, counting from zero, is `18 × 4 = 0x48` bytes from `buf`. ARM expands that input into two sets of DMEM slots at `+0x76` and `+0x7a`. After training, readbacks land at `buf+0xc8` and `buf+0xcc`. One MR has three sets of locations for table input, firmware input and saved output. Compare the [message offsets](evidence/dmem.csv) with the [save layout](07-training.md#save).

## Reading, overriding and writing back are separate operations

With `dram_mr2=0`, the library reads the word and forces two bits. The word in the buffer becomes `0x88`. The training message also receives `0x88`. With `dram_mr17=6`, it reads the word but changes only two message slots to `0x2e`. Comparing the buffer before and after the call would miss that second operation.

Each index means `((uint32_t *)buf)[index]`, four bytes per word. MR fields and reference voltages follow [JESD209-5C section 6.3.1](https://studylib.net/doc/28318785/jedec-jesd209-5c%EF%BC%9A2023-low-power-double-data-rate-5-lpddr5-). The read and override columns describe the V0.601 ARM replay. **✅** means read on this run. **✅ conditional** means read here but skipped in some other boot states. **❌** means unread here. In the last column **✅** marks an observed write to the base 32 words by V0.601. A dash means no write. MR message bytes and capacity halfwords are hexadecimal. “Message” refers to the PHY input before training. The final MR readback can differ.

Find any row by `slot` in the [PRO3 access trace](evidence/pro3-parameters.csv). The first 32 rows share one boot. The last three vary only TPR10. Slot `25`, `dram_tpr3`, has three read sites in voltage selection, PHY configuration and data remapping. The schematic explains the first of these. Following the code explains the other two.

<a id="basic"></a>

| Slot | sys_config field | PRO3 input | Read | Meaning and effect | How the library handles it | Base word and saved results |
| ---: | --- | --- | :---: | --- | --- | --- |
| 0 | `dram_clk` | `0x00000960` | ✅ | Target clock in MHz. Drives the PLL, controller timings and PHY training rate. A single-state change from 1800 to 2400 raises the message rate from 3600 to 4800 MT/s with MR1/MR2 still `0x80/0x88`. Multiple states also use TPR2. | Per-state division and a separate message rate floor | — |
| 1 | `dram_type` | `0x00000009` | ✅ | `9` selects LPDDR5. The protocol determines the voltage path, controller setup, PHY firmware and MR encodings. | Type unchanged here | — |
| 2 | `dram_dx_odt` | `0x0e0e0e0e` | ✅ | SoC receiver termination during reads. Bytes from low to high select DBYTE0 through DBYTE3. Only each low nibble counts. `0x0e0e0e0e` selects E throughout. | Initial ODT codes, mask `0x0f0f0f0f` | — |
| 3 | `dram_dx_dri` | `0x0f0f0f0f` | ✅ | SoC output drive during writes. Same byte layout. `0x0f0f0f0f` selects F throughout. A low nibble changes the corresponding data group. | Initial drive codes, mask `0x0f0f0f0f` | — |
| 4 | `dram_ca_dri` | `0xec030e0f` | ✅ | Command/address drive shared by two PHY instances. `[3:0]`, `[11:8]`, `[17:16]`, `[27:24]` and `[31:28]` of `0xec030e0f` are F, E, 3, C and E. PIE loading later clears registers associated with the last group. | Mask `0xff030f0f`, partially cleared during PIE loading | — |
| 5 | `dram_para0` | `0x00000000` | ❌ | Occupies a slot. No observed role in capacity or timing on this path. | No visible effect | — |
| 6 | `dram_para1` | `0x0000a10a` | ✅ | `[3:0]` effective column bits, `[11:4]` row bits, `[13:12]` bank bits, `[15:14]` bank group bits. `0xa10a` gives 10, 16, 2 and 2. Removing one row bit halves calculated capacity, all else equal. | Generates ADDRMAP fields. Scanning can update this word. | Unchanged here, writable during scans |
| 7 | `dram_para2` | `0x00001001` | ✅ | In these messages bit 0 set gives CH0 width 16, clear gives 32. Bit 12 selects one rank when clear and two when set. Bit 31 selects an explicit size in MiB from `[30:16]`. Otherwise the computed size fills the upper half. | Override or compute from geometry | ✅ Upper half `2000`, or 8192 MiB |
| 8 | `dram_mr0` | `0x00000000` | ❌ | Device capabilities. A table value cannot add hardware features. | Skipped | — |
| 9 | `dram_mr1` | `0x00000000` | ✅ | `[7:4]` write latency (WL) code with `[6:4]` adjustable. `[3]` selects differential or single-ended CK. `[2:0]` describe read-only capabilities even if changed in the message. | Force bit 7, `00 → 80` | ✅ Bit 7 set before training |
| 10 | `dram_mr2` | `0x00000000` | ✅ | `[3:0]` select read latency and the interval from read burst end to precharge. `[7:4]` select write recovery nWR. Only `[2:0]` and `[6:4]` can vary. Decode with the frequency ratio and operating mode. | Force bits 7 and 3, `00 → 88` | ✅ Bits 7 and 3 set before training |
| 11 | `dram_mr3` | `0x00000006` | ✅ | `[2:0]` device pull-down drive strength (PDDS), `[4:3]` bank organization, `[5]` WL set A/B, `[6]` read DBI, `[7]` write DBI. `06` selects bank groups, set A and no data bus inversion in either direction. | Message `06 → 06` | — |
| 12 | `dram_mr4` | `0x00000000` | ❌ | Device temperature and refresh information. This input did not change the refresh configuration here. | Skipped | — |
| 13 | `dram_mr5` | `0x00000000` | ❌ | Manufacturer ID. Entering an ID cannot change the device's identity. | Skipped | — |
| 14 | `dram_mr6` | `0x00000000` | ❌ | Device revision. Editing the field cannot emulate another silicon revision. | Skipped | — |
| 15 | `dram_mr11` | `0x00000012` | ✅ | `[2:0]` device DQ termination, `[3]` non-target rank termination, `[6:4]` CA termination. Keep `[7]` at 0 for standard LPDDR5. `12` selects DQ code 2, CA code 1 and non-target termination off. | Message `12 → 12`. Also affects PHY setup. | — |
| 16 | `dram_mr12` | `0x00000044` | ✅ | `[6:0]` set the CA receiver threshold. `[7]` selects the byte, 0 for x16. Standard table 87 maps `0x44` to 44% of VDDQ. | Initial message `44 → 44`. No matching save slot found. | — |
| 17 | `dram_mr13` | `0x00000000` | ✅ | `[7]` VDD2 supply mode, 0 dual and 1 single. `[6]` command bus training, `[5]` data mask disable, `[4]` DMI behavior, `[2]` Vref test output, `[1:0]` temperature offset. `[3]` reserved. | Message `00 → 00`. No PMIC control. | — |
| 18 | `dram_mr14` | `0x00000034` | ✅ conditional | `[6:0]` set device DQ Vref for writes. On x16, `[7]` determines whether the upper byte follows MR14 or uses MR15. One table word supplies both initial values. Table 92 maps `0x34` to 36% of VDDQ. | [Source selection](05-mr-tpr.md#mr14) initially fills MR14 and MR15 with `34` | Word unchanged, eight readback bytes stored separately |
| 19 | `dram_mr16` | `0x00000000` | ✅ | `[1:0]` frequency set point (FSP) to write, `[3:2]` active FSP, `[5:4]` command bus training, `[6]` fast Vref response, `[7]` training sample phase. | Initial `00`. Save path separately issues `05` and `04`. | — |
| 20 | `dram_mr17` | `0x00000006` | ✅ | `[2:0]` tell the device the SoC termination code for output-high calibration. `[3]`, `[4]` and `[5]` disable CK, CS and CA termination respectively. Bits `[7:6]` apply to x8 byte mode. An x16 part ignores them. The host also sets mask `0x28` in message bytes 2 and 4. | Second and fourth slots OR in `0x28`, giving `06 2e 06 2e` | — |
| 21 | `dram_mr22` | `0x00000000` | ✅ | `[5:4]` write link ECC, `[7:6]` read link ECC. Each uses `00` for off and `01` for on. Low four bits reserved. Requires matching host and device support. On-die ECC is separate. | Message `00 → 00` | — |
| 22 | `dram_tpr0` | `0x00004040` | ✅ | `[16]` clear requests 1080 mV on both first outputs, set requests 1200 mV. `0x4040 → 0` leaves requests unchanged. `0x4040 → 0x14040` switches both. No separate ELDO1 voltage field. | Bit 16 selects two [fixed levels](09-power.md) | — |
| 23 | `dram_tpr1` | `0x00000000` | ✅ | `[31]` set skips `save_phy_2d_training_result` and changes the source of MR14/15. PHY firmware still runs. With the bit clear, saving also depends on `TPR10[29]`. | Bit 31 affects reuse and saving | Library leaves it alone. U-Boot sets bit 31 on update. |
| 24 | `dram_tpr2` | `0x170b0703` | ✅ conditional | Bytes from low to high correspond to P0 through P3. The low five bits per byte encode divisors. With `TPR13[2]=0` changing this word adds no states. | Five bits per byte, skipped for a single state | — |
| 25 | `dram_tpr3` | `0x00003800` | ✅ | `[15:8]` VDDQ request, `[19:16]` data routing, `[20]` regulator mapping. The LPDDR5 voltage code skips the low byte. This word also describes board wiring. | Third request in 10 mV units, zero defaults to 500 mV | — |
| 26 | `dram_tpr6` | `0x00003514` | ✅ | Initial PHY code. `0x3514 → 0x3414` changes 156 addresses at P0. `0x3514 → 0x3515` does not have that effect. Physical units remain unconfirmed. | Uses `[14:8]`. Saved values overwrite some initial writes during reuse. | Word unchanged, 72 readbacks stored separately |
| 27 | `dram_tpr10` | `0x325f0000` | ✅ | `[28:16]` training steps, `[29]` initial values and saving, `[30]` retain bit 29 after saving, `[31]` DFI timing, training message and MR15 source. | With zero steps, F writes `0x031f` back into `[28:16]`. Upper bits separately affect source and timing. | ✅ Becomes `0x125f0000` after saving |
| 28 | `dram_tpr11` | `0x00000000` | ❌ | Changing this word alone produced no observed change in software outputs. Purpose unconfirmed. | No visible effect | — |
| 29 | `dram_tpr12` | `0x00000000` | ❌ | Changing this word alone produced no observed change in software outputs. Purpose unconfirmed. | No visible effect | — |
| 30 | `dram_tpr13` | `0x00000065` | ✅ | `[0]` skip probing, `[2]` multiple states, `[6]` second channel, `[15:14]` scan flags, `[18:16]` special density and mapping. | Selects paths by bit. [Scanning can update flags](05-mr-tpr.md#freq). | Unchanged here, writable during scans |
| 31 | `dram_tpr14` | `0x00000000` | ❌ | No observed effect when varied alone. Separate from the DQ voltage input `dram_mr14`. | No visible effect | — |

## Why do some traces show 23 or 22 reads?

In the [access records](evidence/training-paths.csv), A7A groups 0, 1, 2, 3 and 7 and the main PRO3 group all run four states. Each skips PARA0, MR0, MR4, MR5, MR6, TPR11, TPR12 and TPR14. The single-state Rayson sample also skips TPR2, leaving 23 words. Single-state PERF1 skips MR14 as well, reads 22 and never enters the save function. Branches change which words are read. The base table stays 128 bytes long.

## How can we establish that a word was read?

One tempting test is to change a number and compare the final capacity. MR11 or a reference voltage can change while capacity stays exactly the same. So the experiments moved the observation point back to the instruction fetching the input.

The [buffer callback](tools/training.py#L55-L70) watches only the first 128 bytes from `p`, logging reads and writes separately. One instruction might fetch a single byte or span two neighboring parameters. Counting just the starting address would miss the second slot. The C equivalent expands the range as follows.

```c
unsigned first = (address - buf_base) / 4;
unsigned last  = (address - buf_base + access_bytes - 1) / 4;
for (unsigned i = first; i <= last; ++i) {
    if (is_read)
        read_slot[i] = true;
    else
        written_slot[i] = true;
}
```

This establishes that a slot was fetched. To determine which bits matter, follow the shifts, masks and tests and change one bit to check the output. In the [single-state access trace](evidence/reads.csv), `dram_para1` appears in address mapping, capacity calculation and logging near the entry point. One site controls host address decoding, one computes a return value and one prints information. A lone `ldr` cannot distinguish them.

Another control is to XOR one word at a time with `0x01010101` and compare voltage requests, controller writes, pre-training messages, switching commands, save counts and returned size. In the [individual changes](evidence/changes.csv), MR0, 4, 5 and 6 show no such differences. Changing just bit 0 of MR1 or MR2 immediately changes the message. Unread words still occupy four bytes. Removing them from the structure would shift all subsequent fields.

## Why do so many MR and TPR fields stay the same across capacities?

Among the [five A7A LPDDR5 profiles](evidence/matrix.csv), group 0 is labeled 4 GB and group 1 is labeled 6 GB. All 14 MR inputs agree. Only PARA1 and TPR13 differ.

| Field | Group 0 | Group 1 | Effect on capacity |
| --- | --- | --- | --- |
| PARA1 | `0xa0fa` | `0xa10a` | Row bits increase from 15 to 16, doubling the initial binary capacity |
| PARA2 | `0x1001` | `0x1001` | Channel width and rank encoding stay the same |
| TPR13 | `0x65` | `0x10065` | Group 1 applies three-quarter density |
| Returned size | 4096 MiB | 6144 MiB | `4096 × 2 × 3 / 4 = 6144` |

This capacity change affects the controller's address organization. More memory need not change DQ drive strength, device termination or protocol modes. A board with different routing may need its electrical settings revisited even with identical capacity.

Now count just the **14 MRs and ten TPRs** in groups 0, 1, 2, 3 and 7. The denominator here is 24 MR/TPR fields. The earlier count of 24 referred to words read out of all 32. The numbers happen to coincide.

| Across five groups | Fields | Read in those groups? |
| --- | --- | --- |
| Six vary | MR11, 14, 17 and TPR2, 10, 13 | All read |
| Eleven stay identical | MR1, 2, 3, 12, 13, 16, 22 and TPR0, 1, 3, 6 | All read |
| Seven always zero and skipped | MR0, 4, 5, 6 and TPR11, 12, 14 | All unread |

A zero in every profile can mean two things. MR13 uses zero as a mode selection that goes into the message. MR5 is never fetched here. Comparing profiles and access sites together distinguishes the two.

## Why does one DQ line need several settings?

On reads the DRAM drives the line at a strength selected by MR3 and the SoC terminates it using `dram_dx_odt`. On writes the SoC drives it using `dram_dx_dri`. MR11 selects DRAM termination and MR14/15 set the input threshold. CA uses `dram_ca_dri`, MR11, MR12 and MR17. Changing MR11 cannot replace changing SoC output drive. The [96 bit tests](evidence/phy-bits.csv) establish the active fields, but cannot convert every SoC code to ohms.

The BA and BG fields in PARA1 also matter individually. Changing `0xa10a` to `0x610a` removes one BG bit and leaves BG_B1 unmapped in `ADDRMAP4`. Forcing the old capacity cannot add the missing address bit. [Register references](../references/ddr54.md)

### Why do several boards share 0x0e0e0e0e, 0x0f0f0f0f and 0xec030e0f?

Flip bit 0 of `0x0e0e0e0e` and the low byte changes from E to F. Writes to PHY halfword addresses `0x10048`, `0x1004a` and `0x1004b` all change from `0x0e00` to `0x0f00`. Restore the baseline and flip bit 4. Nothing changes. Flip bit 8 instead and the affected addresses move to `0x11048`, `0x1104a` and `0x1104b`. Each byte controls its own group and the high nibble is discarded.

The [bit trace](evidence/phy-bits.csv) uses PHY halfword addresses. Searching the ARM log for `0x10048` will miss its CPU byte address, `0x0a900000 + 2 × 0x10048 = 0x0a920090`. Convert `0x11048` the same way and the gap is `0x2000`, the spacing between DBYTEs.

Flipping bit 0 of `dram_dx_dri` changes four writes in the first group from `0x0f0f` to `0x0e0e`. Flipping bit 0 of `dram_ca_dri` affects both CA instances starting at `0x30040` and `0x31040`. The three similar-looking hex words control different groupings of data and command/address signals.

The reference boards share SoC starting codes. With the same PHY and similar layouts and loads, a validated starting point can be useful on several boards. Counting occurrences in FEX files cannot validate new routing. `0x0e` does not mean 14 Ω, and training is under no obligation to choose a new drive or termination code after a part change.

## What actually survives training?

The main PRO3 run made 18 writes to the first 32 words and changed four words. `mctl_com_set_channel_timing` wrote MR1 and MR2 eight times each. `init_DRAM` wrote TPR10 and PARA2 once each. TPR10 records the post-save choice and the upper half of PARA2 records capacity. A zero step mask causes [an extra write from F](05-mr-tpr.md#tpr10). None of these describes an individual lane's trained position. The 72 PHY codes and eight MR readbacks stored separately hold the detailed results, with different reuse conditions.

Of the 24 inputs read, **only MR14 and TPR6 have corresponding post-training readbacks that we could trace**. MR12 supplies an initial CA reference without a comparable save slot. Of the other 21 fields, six concern drive and termination, six describe board and device configuration, five control protocol timing or modes and four govern scanning, frequency and saving. Training can search for a usable sampling point under those conditions. There is no evidence it can select all the conditions on the board's behalf.

[Forced bits and input selection](05-mr-tpr.md) explains how identical inputs can yield different messages. [Training and writeback](07-training.md) follows those results across boots.

[Parameter matrix](evidence/matrix.csv) · [Message bytes](evidence/dmem.csv) · [MR14 source experiment](evidence/training-mr14.csv) · [Contents](README.md)
