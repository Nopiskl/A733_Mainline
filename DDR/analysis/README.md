# Comparing Allwinner A733 libdram with DWC DDR54

[English chapters](../docs/README.md) · [简体中文](README.zh-CN.md)

**What the library does.** Allwinner V0.601 combines three jobs in one relocatable ARM object. The ARM code uses board parameters to configure the power rails, clocks, dual-channel controller and PHY. It loads LPDDR4 or LPDDR5 firmware into the PHY microcontroller. It then reads the training results, adjusts controller timing, completes the DFI handshake and prepares commands for runtime frequency changes. One detail matters especially when porting this code. Data flows back from PHY DMEM to the controller after training. Section 4 shows how to verify that path by changing a single return value.

**Evidence.** The subject is [AW2501 libdram](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram). The comparisons use [Radxa libdram](https://github.com/radxa/allwinner-dramlib/blob/b1c31a940733da15a127be74dc9cb90bdd01a516/sun60iw2p1/spl_libdram/libdram) and a DWC DDR54 reference instance. Three kinds of evidence appear below.

- **Static analysis** uses ELF symbols, relocations, Thumb instructions and comparisons with boot images. Function offsets are relative to the function entry. Image offsets are relative to the start of the file.
- **Replay** runs the original ARM instructions in Unicorn. Software supplies hardware readiness, PMU responses and memory accesses. Voltages are requests from the program and capacities are its return values. The replay drives no hardware and does not execute the training firmware inside the PHY.
- **Reference comparisons** use DWC instance tables, generic LPDDR tables and CINIT. Matching addresses, bit operations and timing help establish interface compatibility. They cannot identify the exact IP revision or all the options Allwinner selected for A733.

[Results](cases.csv) · [Parameter inputs and writeback](params.csv) · [Controller registers](registers.csv) · [Training feedback experiment](feedback.csv) · [Vendor releases](versions.csv) · [Community table differences](community_table.csv) · [Simulated UART output](simulated.log)

## 1. How does the library relate to the Boot0 images?

The [input manifest and SHA-256 hashes](inputs.csv) distinguish three version strings. AW2501 reports `V0.601`, a separate Radxa ELF reports `V0.6035`, and the [ddr.bin](https://github.com/radxa-pkg/u-boot-dlan17/blob/b0091d2f63b8bc867a639d72862de253458de5ff/awbin/a733/ddr.bin) packaged by dlan17 reports `V0.6036`. The ARM replay runs the first two ELFs. The third image is a separate comparison sample.

V0.601 has 52 function symbols with recorded sizes. After masking the four bytes at each relocated Thumb call, tail branch or absolute address, 46 functions match uniquely in each standard SD, NAND and SPI NOR Boot0 image. UFS has 45 matches. In the SD image, we independently decoded 214 direct branches whose source and destination both had unique matches. Every target agreed. The count excludes functions that were too short, entirely masked, ambiguous or missing. The separate images with `_lpddr5` in their names are outside this comparison.

| SD Boot0 file offset | V0.601 symbol | What to check |
| --- | --- | --- |
| `0x2bdc` | `init_DRAM` | Entry point. The BL at file offset `0x2c68` targets `0x10a2c` |
| `0x10a2c` / `0x10754` | `mctl_core_init` / `mctl_channel_init` | Top-level clock and channel setup |
| `0xf18c` | `mctl_com_set_channel_timing` | Controller timing before PHY initialization |
| `0xe840` / `0x8338` | `mctl_phy_init` / `dwc_ddrphy_phyinit_G_execFW` | Training across frequency states and mailbox handling |
| `0x101c0` | `mctl_com_set_channel_timing_after_phy` | All 980 bytes match, with no relocations |
| `0x47fc` | `mctl_dfi_init` | DFI handshake |

Each memory type has IMEM, DMEM and four PIE arrays. All 12 arrays appear byte for byte in the four standard Boot0 images and in dlan17's `ddr.bin`. ARM configuration logic can still change between releases.

| Type | IMEM bytes | DMEM template bytes | PIE 1 / 2 / 3 / 4 bytes |
| --- | ---: | ---: | --- |
| LPDDR4 | 51,672 | 220 | 1,152 / 960 / 2,202 / 2,154 |
| LPDDR5 | 64,160 | 1,334 | 4,512 / 3,696 / 2,580 / 2,532 |

[Matches by symbol](aw601_match.csv) · [Branch targets](aw601_branches.csv) · [Relocation references](aw601_refs.csv) · [V0.6035 versus ddr.bin](radxa6035_match.csv)

## 2. From board parameters to the controller

Lines 73–78 of the [Boot0 entry point](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c) show the FPGA and non-FPGA build paths. The public A733 configuration defaults to FPGA. The standard Radxa prebuilt image contains `init_DRAM(0, buf)`. See the [BSP entry and parameter selection analysis](bsp_boot0/README.md). For replay we took each group of 32 words in the order they appear in the [Cubie A7A configuration](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex). The section name `[dram_para2]` and its member `dram_para2` refer to different things. We checked field offsets against memory instructions, log output and one-variable experiments. This replay did not run the packer or simulate board identification. The layout in the older [dram_v1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/arch/dram_v1.h) differs, so casting the whole buffer to that structure would misinterpret it. Some accesses also extend beyond 128 bytes. For example, a conditional LPDDR4 path starting at `init_DRAM+0x46` writes to `buf+0xc8`.

| Offset from buf | Field | What the replay shows |
| --- | --- | --- |
| `0x00 / 0x04` | `dram_clk / dram_type` | Type 8 selects LPDDR4 and 9 selects LPDDR5. `dram_vol_set` requests voltages via an external PMIC function. The LP5 baseline requests 1080 mV each on dcdc7 and eldo1, and 560 mV on dcdc6. The LP4 sample requests 1100 mV on dcdc7 and 800 mV on dcdc6. These values describe the two inputs tested. |
| `0x18 / 0x1c` | `dram_para1 / dram_para2` | Geometry, ranks, bus configuration and capacity. In the samples, `para2[12]` distinguishes one rank from two. `para2[31]` permits an explicit capacity. |
| `0x60` | `dram_tpr2` | The low five bits of each byte encode one divider. P0 occupies the least significant byte. |
| `0x6c` | `dram_tpr10` | If the top bit of the word at byte offset `0x5c` is clear and bit 29 here is set, the library calls `save_phy_2d_training_result` after core initialization. With bit 30 clear, it clears bit 29. Clearing bit 29 in the experiment still produced four PMU calls, so it cannot serve as a global training switch. |
| `0x78` | `dram_tpr13` | A clear bit 0 enables initial probing. Bit 2 selects multiple frequency states and DFS. Bit 6 determines whether the main setup loop handles the second channel. Some functions still access CH1 with bit 6 clear. Setting bit 14 skips rank detection. |

`init_DRAM+0x68` sets voltages, `+0x9c` starts optional probing and `+0x8c` calls the final core initialization. `mctl_sys_init` handles the PLL, MBUS, reset and clock gates. `_ccm_set_pll_ddr_clk` calculates `floor(clk/24)-1`, writes the multiplier field at `0x02002020` and polls bit 28. The 1800 MHz sample uses `0x4a`. `mctl_channel_init` then handles SoC integration registers such as `0x0a020010/14` and `0x07010250`.

On each channel, `mctl_com_set_bus_config → mctl_com_init` sets the main operating mode, ODT, address mapping, refresh, ZQ and per-frequency timing. For the positive inputs tested, `auto_cal_timing` calculates `ceil(time × frequency / 1000)`. The LP5 baseline uses frequency arguments of 100, 200, 300 and 450. The controller timing writes run from F3 down to F0. PHY training later follows a different order.

### Matching the DWC addresses

The [reference notes](../references/ddr54.md#readme) identify `DWC_ddrctl_ddr54 1.41a-lca02`. This RTL instance enables DDR4/DDR5. Start with the [instance registers](../references/ddr54.md#registers) and [fields](../references/ddr54.md#fields), then check the [generic MemoryMapXml.csv](../references/ddr54.md#memorymapxml) for conditional LPDDR entries. The A733 channel and frequency strides come from the access instructions and repeated writes. Other channel addresses in the generic table can differ.

| Region | A733 address calculation | Example |
| --- | --- | --- |
| Common registers per channel | `B = 0x0a100000 + ch × 0x400000` plus the DWC CH0 offset | MSTR0 at B+0x10000 gives `0x0a110000` and `0x0a510000` |
| Frequency timing | `B + f × 0x100000 + offset within FREQ0` | CH0 DRAMSET1TMG0 at `0x0a100000 / 0x0a200000 / 0x0a300000 / 0x0a400000` |
| Address mapping | `B + 0x30000 + offset within group` | `0x0a130004` is ADDRMAP1 and `0x0a13001c` is ADDRMAP7 |
| PHY | `0x0a900000 + 2 × CSR word address` with 16-bit accesses | IMEM `0x0a9a0000`, DMEM `0x0a9b0000`, APBONLY `0x0aaa0000` |

Folding all channels and frequency banks onto CH0/F0 leaves **83 controller offsets** in the LP5 baseline. The instance describes 60, the generic table alone identifies 22, and neither names `0x5b8`. At that offset `mctl_com_set_channel_timing+0x92c` writes `0x147` in all eight combinations of two channels and four frequency states. This count excludes the PHY, CCU, SoC peripherals and DFS command storage. Some bits in the 82 named registers remain unverified.

## 3. How do the ARM host and PHY microcontroller divide the work?

Starting at line 561, the DWC [LPDDR sequence](../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) configures the controller, initializes the PHY, processes the results and starts DFI. Compare lines 66–180 of the [PHY software sequence](../references/ddr54.md#dwc-ddrphy-phyinit-sequence) with the ARM calls in V0.601.

1. `ddrphy_phyinit_C_initPhyConfig` sets common CSRs. Phase D selects the LP4 or LP5 IMEM image. It loads once per core initialization and writes 32,768 halfwords including zero padding. Section 1 lists unpadded sizes.
2. In multi-frequency mode the order is **P1 → P2 → P3 → P0**. Each state runs the phase C PsLoop, E to switch the DFI clock, F to build and write DMEM, CA/DQ remapping, G to start the firmware and I to load that state's PIE. The common PIE follows the loop. The baseline writes 14 halfwords for CA and 32 for DQ remapping per state.
3. Phase E changes `[12:8]` in both DFIMISC registers and the low five bits of `0x02002c00`. The logged frequency is `floor(4 × dram_clk / (1 + ((tpr2 >> (8 × P)) & 31)))`. With `0x11080503` and 1800, that gives 1200, 800, 400 and 1800 MHz. Changing only the P1 code from 5 to 11 gives 600 MHz for P1. Clearing `tpr13[2]` runs only P0 and reduces the DFS command count from 75 to zero.
4. Phase F patches the DMEM template. Just before G the halfword at DMEM byte offset `+6` is 2400, 1600, 1600 and 3600 in training order. Both F functions impose a lower bound of 1600 on that argument. This explains why the 400 MHz log entry does not produce 800. The [per-state DMEM differences](dmem_deltas.csv) compare ARM writes before the PMU starts.
5. Phase G sets `0x0aaa0000` to 1 and writes `9 → 1 → 0` to `0x0aaa0132` to control reset and halt. It polls `0x0aaa0008`, combines the reads from `0x0aaa0064 / 68` into a 32-bit status, acknowledges via `0x0aaa0062` and halts the microcontroller again. `mctl_phy_init` compares the full status with 7. Supplying `0xff` as the first response in the fixed configuration makes the ARM code return 0 before DFI. The probe path can try another rank configuration.

See lines 8, 50, 413, 423, 430, 438, 1009 and 18069 of the [PHY CSR definitions](../references/ddr54.md#dwc-ddrphy-csr-all-cdefines) and lines 46–59 of [G_execFW](../references/ddr54.md#dwc-ddrphy-phyinit-g-execfw). Converting `tAPBONLY=0xd0000` and `MicroReset=0x99` from halfword offsets gives exactly `0x0aaa0132`. These matches identify a common host interface. Determining how the PMU scans the eye, chooses Vref or adjusts taps requires evidence from that firmware or hardware measurements. The community PMU source alone cannot establish those details.

## 4. How a PHY result changes the controller

`mctl_channel_init+0x116` calls the PHY. On success, memory type 9 calls `mctl_com_set_channel_timing_after_phy` at `+0x126` and again at `+0x132` for a second channel. This function reads several DMEM halfwords, compares bytes and takes the larger values. It waits for OPCTRLCAM `[26:25]` and `[29:28]` to both read 3, then updates timing via SWCTL/SWSTAT. Type 8 skips both calls.

Each row is a separate replay. We changed one halfword from `0x0000` to `0x0404` only when the post-processing function read it. The table shows changes on CH0 in field counts, using names from the generic DWC table. These are synthetic inputs.

| Simulated read address | Affected fields | Change in counts |
| --- | --- | --- |
| `0x0a9b0026` | RANKTMG0.diff_rank_rd_gap | 11 → 15 |
| `0x0a9b0028` | RANKTMG1.rd2wr_dr, DRAMSET1TMG2.rd2wr, DRAMSET1TMG24.rd2wr_s | 19 → 23, 17 → 21, 15 → 19 |
| `0x0a9b002c` | RANKTMG1.wr2rd_dr, DRAMSET1TMG2.wr2rd, DRAMSET1TMG9.wr2rd_s | 34 → 38, 18 → 22, 13 → 17 |
| `0x0a9b0030` | RANKTMG0.diff_rank_wr_gap, DFITMG1.dfi_t_wrdata_delay | 9 → 13, 7 → 11 |

In the last case, `0x0a100d04` changes from `0x0000090b` to `0x00000d0b` and `0x0a100584` from `0x00070303` to `0x000b0303`. The changed input explains both differences. Even without knowing the firmware algorithm, we can see what a fixed register table alone would miss. [All nine field changes](feedback.csv)

## 5. DFI, frequency switching, saved results and capacity

**Entering normal operation.** Compare lines 121–220 of the [generic DWC sequence](../references/ddr54.md#dwc-ddrctl-cinit-common-sequences). V0.601 runs each step of `mctl_dfi_init` across the channels. The table shows key CH0 writes in the baseline. Filter [lp5_mmio.csv](lp5_mmio.csv) by function name for the complete access order.

| Step | Access and meaning |
| --- | --- |
| Submit the request | `SWCTL 0x0a110c80 ← 0`, `DFIMISC 0x0a110510 ← 0x11015 → 0x11035`, then `SWCTL ← 1`. Bit 5 is dfi_init_start. |
| Wait for acknowledgment | Poll `SWSTAT 0x0a110c84[0]` and `DFISTAT 0x0a110514[0]`. There is also an intervening SoC operation at `0x07010250`. |
| Enter normal operation | Reopen the SWCTL update window, clear dfi_init_start and `PWRCTL 0x0a110180[11]`, then check `STAT 0x0a110014` for `[5:4]==0` and `[1:0]==1`. |
| Finish | Commit DFIMISC at `0x11014`. Then `mctl_com_set_controller_after_phy` clears `RFSHCTL0[0]` to resume automatic refresh and writes `0x15014` to DFIMISC. |

**DFS.** `dfs_cfg` arranges controller reads and writes, status checks, MR operations and clock changes. The LP5 sample calls `dfs_cmd_cfg` 75 times, storing the first three words of each 16-byte slot starting at `0x0a021800`. Additional data starts at `0x0a021d00`. The fixed LP4 case produces 63 commands. The counts describe commands prepared for hardware. They tell us nothing about how often a board actually switches frequencies. [Command arguments](dfs.csv)

**Saving training results.** In the LP5 baseline, `save_phy_2d_training_result` reads 72 PHY halfwords. It uses `lp5_sw_mr_wr` to switch MR16, reads MR14 and MR15 by channel and rank, then writes MR16 back. `dram_tpr10` changes from `0xb25f0000` to `0x925f0000`. The simulated training data has no physical significance.

**Capacity.** The fixed path computes capacity from geometry. `DRAMC_get_dram_size` adds `para1[3:0]`, `[11:4]`, `[13:12]`, `[15:14]` and `para2[15:12]` to form S. If the low nibble of `para2` is nonzero and `tpr13[6]` is clear, the exponent is S−19. Otherwise it is S−18. Raising 2 to this power gives MiB. If `tpr13[18:16]` is nonzero and `para2[31:30] != 2`, multiply by 3/4. With `para2[31]=1`, `init_DRAM` takes `[30:16]` directly. The baseline gives 8192 MiB. Setting only `tpr13[16]` gives 6144. Setting `para2=0x90001001` bypasses the capacity function and returns 4096.

**Automatic detection.** LP4 `[dram_para10]` starts with `tpr13=0x64`. To test fallback we simulated failure of the first dual-rank training attempt and success on subsequent attempts. We simulated aliasing only when `auto_scan_dram_size` read the 64-byte windows at offsets `0x1000` and `0x08000000` from the base. The core ran five times, first with two ranks, then one rank, then two geometry probes and finally multi-frequency initialization. Probing temporarily clears bit 2. The result was `para1=0x30fa`, `para2=0x04000001` and `tpr13=0x6067`, returning 1024 MiB. This deliberately constructed experiment cannot establish the capacity of a real board. The separate `lp4_fixed` case sets bit 0 for a comparison with the same rank count. [Parameters at each core entry](core_entries.csv)

**Final memory check.** `dramc_simple_wr_test` writes two windows, each containing 4096 32-bit words or 16 KiB. The patterns are `0x01234567+i` and `0xfedcba98+i`. The first window starts at `0x40000000`. The second is offset by `floor(min(capacityMiB,4096)/2) MiB`, giving `0xc0000000` for the 8 GiB case. The test covers just those two windows. The library returns 0 on failure or the size in MiB on success.

## 6. Differences in the community implementation and another vendor release

1. **Check MSTR0 when porting.** Lines 11, 23 and 32 of the [generic table](../references/ddr54.md#memorymapxml) place LPDDR5 and LPDDR4 at bits 3 and 1 respectively, and burst length in `[20:16]`. The V0.601 constants at `.rodata+0x144 / +0x148` are `0x00080002 / 0x00080008`. With identical rank and bus-width settings the resulting writes are `0x03081002 / 0x03081008`. Both have bit 19 set for BL16. The [community LPDDR5 driver](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c) uses bit 19 to distinguish the types at lines 31, 1068 and 1332, which would misclassify the vendor LP4 configuration. Lines 332–335 of the [experimental LPDDR4 branch](https://github.com/InfernoEmbedded/u-boot/blob/f41438a553e2a707dcc14b8e1247917171f75871/arch/arm/mach-sunxi/dram_sun60i_a733.c) explicitly clear bit 19, changing the table value `0x03081002` to `0x03001002`. A port could check bits 3 and 1, preserve the BL field and verify on hardware. The comparison leaves those repositories unchanged.
2. **Check names against offsets.** The community macro `UMCTL2_DERATEINT_OFFSET=0xc9c` points to `0x0a110c9c`. Both DWC tables and the vendor `mctl_com_set_controller_odt` identify this address as ODTMAP. The dual-rank value is `0x303` and the single-rank value is `1`. In the generic table DERATEINT belongs to the FREQ group at `0xb00`. A naming discrepancy alone does not establish an incorrect write.
3. **Community LP5 table.** Comparing the 79 distinct addresses in [dram_umctl2_ch_regs](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h) with the first writes in the V0.601 baseline gives 69 matches and 10 differences. There are also seven repeated entries. Most differences involve ADDRMAP, DRAMSET1TMG, RANKTMG and DFITMG. This comparison uses raw constants and first writes, before the community code adjusts for rank and size. The boards and memory parts differ, so the differences alone do not establish an error. [Entry-by-entry comparison](community_table.csv)
4. **Vendor V0.6035.** With the same LP5 inputs, the CH0 write sequence differs at nine physical addresses. They cover four RFSHSET1TMG1 banks, four address mapping registers and RFSHMOD0. V0.6035 writes `0x0a110200=0x387`. In the generic LPDDR table, bit 8 selects per-bank refresh. At F0, `0x0a100604` changes from `0x00ab00ab` to `0x00ab0056`. V0.6036 needs its own comparison. [Version differences](versions.csv)

## 7. Verifying and rerunning the experiments

From `DDR/`, prepare inputs using the [replay guide](../docs/archive/en/replay.md) and run `python -B docs/tools/check.py --history`. Register names and reference line numbers come from the [recorded annotations](../references/observed.csv). The scripts rebuild the reports in a separate temporary directory.

- [verify.py](verify.py) checks static matches and resolved branches. [trace.py](trace.py) links the original object with minimal stubs and libgcc at a temporary address. It runs the ARM code only in Unicorn. Delay and external power calls have no physical effect. The model supplies PLL lock, empty queues, SWSTAT acknowledgment, DFISTAT, normal mode, MR completion and the PMU mailbox. Other MMIO reads use zero-initialized memory, which cannot establish hardware reset values. The model runs no ARC instructions, physical MR reads, signal training or board stress tests.
- [lp5_calls.csv](lp5_calls.csv) captures registers at function entry. Unused argument registers may hold old values. [lp5_mmio.csv](lp5_mmio.csv) records controller, SoC, PHY mailbox and key feedback accesses in `seq` order. `fn_offset` is the offset within a Thumb function. `simulated_input` marks synthetic responses. [lp5_phy.csv](lp5_phy.csv) groups the bulk PHY writes by function and most recent frequency state. `last_pstate` means only the most recently entered PHY state. Files for fixed LP4, automatic probing and the other library use the prefixes `lp4_fixed_*`, `lp4_scan_*` and `radxa_*` respectively.
- A hardware trace would be most useful if it captured DMEM after each PMU return and before the next load. Capture the registers in section 4 before and after `mctl_com_set_channel_timing_after_phy` and compare them against a UART log with the same board ID, parameter group and version. That would supply real values for the training results injected here.
