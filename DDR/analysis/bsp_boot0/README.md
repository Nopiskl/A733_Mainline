# A733 BSP from Boot0 to working DRAM

[English chapters](../../docs/README.md) · [简体中文](README.zh-CN.md)

Start at [boot0_main.c, lines 73–85](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73). This report follows AW2501 Boot0, the board library and `libdram V0.601` for `sun60iw2p1` until Boot0 uses the returned capacity. The main example is the standard Cubie A7A SD image. We also checked entry points in NAND, SPI NOR and UFS images. The separate set with the `_lpddr5` suffix is outside this analysis.

**To find LPDDR initialization in Radxa's standard image, follow the call from `0x170c6` to `0x2bdc` in SD Boot0.** Public `spl-pub` defaults to the FPGA branch. The standard Radxa image target uses a prebuilt Boot0 that contains `init_DRAM(0, buf)` matching V0.601. The two builds have functions with the same name in different object files.

[Entry paths](#entry) · [Selection and cache](#params) · [Call tree](#calls) · [DDRC](#ddrc) · [PHYInit](#phy) · [Experiments](#experiments) · [Return to Boot0](#return) · [V881 comparison](#v881) · [Verification](#verify)

**Which parts of the Synopsys design can we identify?**

| Layer | Observed on A733 | What DDR54 lets us check |
| --- | --- | --- |
| DDR controller | Sets main mode, address mapping, timing for multiple frequencies, ODT, refresh, ZQ, DFI and quasi-dynamic updates | Register layout and operation order closely follow generic DWC DDRCTL LPDDR CINIT. Of 83 normalized offsets, 60 match the local instance and 22 more appear only in the generic table |
| PHY host software | V0.601 retains `ddrphy_phyinit_*`, `dwc_ddrphy_phyinit_*` and `lpddr[45]_phyinit_*` functions. It configures each state, loads and runs firmware, processes results and loads PIE | Symbols and accesses identify PHYInit phases C, D, E, F, G and I. A, B, E and J involve platform code. Allwinner distributes the work of H across several functions |
| Code and data inside the PHY | LPDDR4 and LPDDR5 each have IMEM, a DMEM template and four PIE arrays. All 12 blocks match byte for byte in the standard images | Loading, halfword addressing, reset and mailbox handling agree. Without the corresponding original Synopsys LPDDR4/5 images we cannot establish a firmware revision or attribute byte changes |
| Platform integration and policy | Parameter selection and caching, PMIC, PLL, bus reset, board wiring, probing, applying training results, DFS, capacity and self-test | The Allwinner BSP performs these tasks. The binary evidence distinguishes platform responsibilities from IP interfaces, but cannot establish authorship line by line |

The [DDR54 reference notes](../../references/ddr54.md#readme) identify `DWC_ddrctl_ddr54 1.41a-lca02`. The generated RTL targets DDR4/DDR5. The shared CINIT retains conditional LPDDR paths and the PHY reference software differs by protocol. Each correspondence below rests on registers, sequences or binary evidence. The A733 IP revision, configuration options and proportion of reused source remain unknown.

**Reading the evidence.** File offsets refer to prebuilt Boot0 before packing. `function+offset` refers to the ELF. Addresses such as `0x0a…` are A733 physical register addresses. Unicorn runs the ARM instructions, while software supplies hardware readiness, GPIO, ADC, storage and mailbox responses. This replay uses no board, does not run the firmware inside the PHY microcontroller and does not model signal quality. PMU means the training microcontroller in the PHY. PMIC means the power management IC.

[Entry instructions and hashes](entry_evidence.txt) · [Parameter selection replay](parameter_source.csv) · [Parameter effects](parameter_effects.csv) · [Register comparison](ddrc_crosswalk.csv) · [Verification script](verify_bsp.py)

<a id="entry"></a>

## 1. Which branch was built, and where did the image come from?

```c
sunxi_bootparam_load();
#ifdef FPGA_PLATFORM
    dram_size = sunxi_fpga_dram_init((void *)sunxi_bootparam_get_dram_buf());
#else
    dram_size = init_DRAM(0, (void *)sunxi_bootparam_get_dram_buf());
#endif
```

The preprocessor resolves `#ifdef` at build time. `main` ignores the return value from `sunxi_bootparam_load()` and continues to fetch the pointer. Both paths treat the initialization result as MiB and take the failure branch on zero.

### 1.1 The FPGA path in public spl-pub

- [common.mk](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/common.mk#L44) sets `CFG_FPGA_PLATFORM=y` and `CFG_SUNXI_FPGA_BTIFILE_INIT_DRAM=y`. After [checkconf.mk](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/mk/checkconf.mk#L24) generates the configuration, [common.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/common.h#L29) converts the first setting to `FPGA_PLATFORM`. [Line 11 of sun60iw2p1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/configs/sun60iw2p1.h#L11) also defines that macro directly. Changing only one definition can leave the FPGA path active.
- The MMC target in [nboot/Makefile](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/Makefile#L62) selects [libsun60iw2p1_sdcard.a](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/libsun60iw2p1_sdcard.a). Despite its suffix it is a relocatable ARM ELF object. Its weak `sunxi_bootparam_load` returns 0 immediately. Its weak `sunxi_bootparam_get_dram_buf` returns `BT0_head+0x38`. Strong definitions can replace them at final link time.
- `sunxi_fpga_dram_init` calls `sunxi_fpga_bitfile_init_dram` first. A positive result ends the function. Other results lead to `mctl_init`.

| `0x03000024[14]` | Board library behavior | Result for Boot0 |
| --- | --- | --- |
| 1, log contains `xilinx mig` | Writes `0xffffffff / 0x204 / 2` to `0x02002c0c / 0x0a020010 / 0x02071008` respectively | Fixed at 2048 MiB |
| 0, log contains `r3p5` | The inner function returns −1. The caller enters `mctl_init`, builds parameters beginning with 1080 and 3 on the stack and runs `auto_set_dram_para → mctl_sys_init → chan_init(0) → mctl_soft_training` | Fixed at 1024 MiB, even after logging software training failure |

Software training changes `0x0a05300c` and sweeps 4 × 16 settings. It repeats 64 words to fill 1024 words at `0x40000000` and compares the readback. Another function in the same object named `init_DRAM` is only **18 bytes** long. It calls `mctl_sys_init` and `chan_init(0)`, then explicitly returns 0. Removing the FPGA macro alone cannot produce the **308-byte** V0.601 entry below.

### 1.2 How Radxa packages Boot0 and calls the library

[Lines 79–107 of Makefile.local](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L79) convert FEX into `sys_config.bin`, copy the [prebuilt SD Boot0](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin), then patch it with `update_boot0` and `update_chip`. A7Z has a corresponding target. [Line 164](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L164) defines a separate source build target. The public configuration uses a runtime address of `0x44000`, while the standard SD template header says `0x47000`. File offsets keep the two bases separate in the table.

| Standard image | BL instruction → `init_DRAM` | Unique matches out of 52 | Verified branch targets | Complete arrays |
| --- | --- | ---: | ---: | ---: |
| SD | `0x170c6 → 0x2bdc` | 46 | 214 | 12 |
| NAND | `0x15728 → 0x2c34` | 46 | 214 | 12 |
| SPI NOR | `0x15ca0 → 0x2bbc` | 46 | 214 | 12 |
| UFS | `0x16f86 → 0x2bf0` | 45 | 206 | 12 |

In SD Boot0, `0x170ba` calls the loader and `0x170be` calls the pointer getter. Then `0x170c2` puts the returned pointer in `r1`, `0x170c4` sets `r0=0`, `0x170c6` calls the library entry and `0x170cc` checks its result. We infer the first two names from call sites and behavior. The `init_DRAM` name comes from a symbol match against the [V0.601 ELF](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram). We masked only the four bytes at each known relocation, then independently decoded calls and tail branches with identifiable endpoints. Functions that were too short, ambiguous or missing do not count as unique matches. [Symbol results](../aw601_match.csv) · [Branch checks](../aw601_branches.csv)

<a id="params"></a>

## 2. Which parameters are in buf?

This step is easy to miss when reading `boot0_head.c`. **After board selection fills in the header, the bootparam loader still gets to choose what reaches `init_DRAM`.**

1. **Template.** [boot0_head.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_head.c#L56) initializes the parameter area. Lines 84–90 hold the extended header version and tag. [private_boot0.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/private_boot0.h#L46) defines the primary `dram_para[32]` group. In the raw SD template the 128 bytes at `+0x38` are all zero. Offsets `+0x340 / +0x348` contain `dram1.0 / DRAM.ext`. The board values come from the packing configuration.
2. **Group selection.** The [A7A FEX](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L108) specifies `select_mode=3`, `gpadc_channel=1` and PH16/PH17. In standard SD Boot0, board setup at `0x17058 → 0x1fac` calls `0x42e8` at `0x2008`. A set top bit at header offset `+0x94` skips selection. Otherwise the code checks `DRAM.ext`. In mode 3 the midpoints between eight ADC references split the reading into bins 0–7. The first valid GPIO supplies the high bit, giving group `bin + 8 × level`. A nonzero group n copies 128 bytes from `header+0x374+(n−1)×0x80` to `header+0x38`. A zero first word keeps the default group. This is the `dram1.0` logic in that SD image. The two-GPIO rule in the FEX comment would give a different interpretation.
3. **Load and validate.** `0x2ab4` reads four 512-byte blocks into `0x82ca8`. It checks the `bootpara` tag, saved Boot0 checksum, checksum of the entire parameter block and four chip ID words at `+0x600`. If all checks pass, the saved DDR data survives. On failure it clears 2048 bytes. The instructions at `0x2b0e–0x2b14` copy 128 bytes from `0x47038` to `0x830a8`. The loader fills in the tag, handoff flag, Boot0 checksum and chip ID. [Structure definitions](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/boot_param.h#L17)
4. **Return the pointer.** `0x2aa8` returns `0x830a8 = 0x82ca8 + 0x400`. The `ddr_info` area is 512 bytes. The `boot_dram_info_t` structure contains 96 32-bit words plus reserved space. The first 32 words are basic parameters. Training results follow. Allocating just 128 bytes for the library would leave later accesses outside the buffer.

**We ran the selection, loading and pointer functions directly from the SD image.** The in-memory header used FEX values, with simulated GPIO levels, ADC returns and parameter blocks. Here are key cases from [nine replays](parameter_source.csv). We did not produce a production image with the packer or measure physical board IDs.

| Simulated ADC value | GPIO0 / GPIO1 | Header selection | Simulated storage | Actual `buf` contents |
| ---: | --- | --- | --- | --- |
| 608 | 0 / 0 or 0 / 1 | Group 2 | Empty | Group 2, LPDDR5, 1800 |
| 608 | 1 / 0 or 1 / 1 | Group 10 | Empty | Group 10, LPDDR4, 1800 |
| 1315 | 0 / 0 | Group 5 missing, default used | Empty | Default group, LPDDR5, 2400 |
| 608 | 0 / 0 | Group 2 | Valid block containing group 1 | Group 1, LPDDR5, 2400 |
| 608 | 0 / 0 | Group 2 | Boot0 mismatch, chip ID mismatch or bad checksum in separate runs | Group 2 in each case |

If an FEX edit leaves the old frequency in the log, check the packaged header, selection log and final `buf`. Valid saved parameters take priority. A change to the Boot0 checksum can invalidate the old block.

<a id="calls"></a>

## 3. What does init_DRAM do on ARM?

Follow the LPDDR5 path for [group 2](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192). `[dram_para2]` names the FEX section. Inside that section, `dram_para2` is the field at `buf+0x1c`. This example uses `dram_clk=1800`, `dram_type=9`, `para1=0xa10a`, `para2=0x1001`, `tpr2=0x11080503` and `tpr13=0x65`. Other board inputs can change the branches below.

```text
init_DRAM(0, buf)                                      SD 0x2bdc
 ├─ Set SoC control bits and prepare LP4 extensions if needed
 ├─ dram_vol_set                                       +0x68
 ├─ If tpr13[0] = 0, auto_scan_dram_config              +0x9c
 │   ├─ auto_scan_dram_rank_width        may repeat mctl_core_init
 │   └─ auto_scan_dram_size              may repeat mctl_core_init
 ├─ mctl_core_init                                      +0x8c, SD 0x10a2c
 │   ├─ mctl_sys_init → _ccm_set_pll_ddr_clk
 │   └─ mctl_channel_init                              SD 0x10754
 │       ├─ CH0, then CH1 if configured
 │       │   ├─ mctl_com_set_bus_config
 │       │   └─ mctl_com_init → config, ODT, address mapping, timing
 │       ├─ mctl_phy_init                              SD 0xe840
 │       ├─ LP5 calls mctl_com_set_channel_timing_after_phy per channel
 │       ├─ mctl_dfi_init                              SD 0x47fc
 │       ├─ mctl_com_set_controller_after_phy
 │       └─ dfs_cfg if enabled
 ├─ save_phy_2d_training_result if enabled              +0xb4
 ├─ Read explicit capacity or call DRAMC_get_dram_size  +0xfa
 ├─ dramc_simple_wr_test                               +0xec
 └─ Return MiB or 0
```

Offsets within a function do not dictate execution order. A successful probe jumps back to the final initialization. [Static call sites](../aw601_refs.csv) · [Actual LP5 replay order](../lp5_calls.csv) · [Parameter inputs and writeback](../params.csv)

**Power and clocks.** The entry sets `0x03000160[8]` and clears `0x03000168[7:0]`. For LPDDR4 with `tpr1[31]=0` and `tpr10[29]=0`, it replicates the low seven bits of `tpr6` into the extended area and fills `buf+0xc8` from the low byte of `mr14`. `dram_vol_set` requests voltages through `set_ddr_voltage_ext`. Group 2 requests 1080 mV each on dcdc7 and eldo1, and 560 mV on dcdc6. These are software requests for this configuration. Each time the core runs, `mctl_sys_init` handles resets, gates and the bus, invokes platform SMC handling, then configures the DDR PLL. The 1800 sample writes multiplier code `floor(1800/24)−1 = 0x4a` at `0x02002020` and waits for lock on bit 28. Clocks, MBUS and the PMIC belong to SoC integration.

**Probing and training have separate controls.** `tpr13` sits at `buf+0x78`. With bit 0 set, geometry detection is skipped and training firmware can still run. Bit 2 selects multiple frequencies and DFS. Bit 6 affects whether the main loop configures CH1. Some paths still touch CH1 when it is clear. Setting bit 14 skips rank detection. Group 2 uses `0x65` and enters the core once. [Group 10](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L297) uses LPDDR4 and `0x64`, which starts a scan. With simulated dual-rank failure, single-rank success and two address aliases, we saw two rank attempts, two geometry probes and a final initialization. Probing temporarily disables multiple frequencies. The actual number of calls depends on hardware responses. [Parameters on each core entry](../core_entries.csv)

<a id="ddrc"></a>

## 4. How does the controller code correspond to DWC CINIT?

Compare the [DWC LPDDR initialization entry](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) with `mctl_channel_init`. Allwinner folds some `pre_phyinit` actions into channel configuration. Separate functions process training feedback and perform the final DFI transition.

| DDR54 reference operation | A733 function | CH0 evidence and differences |
| --- | --- | --- |
| `seq_pwr_on_rst`, `seq_initialize_ctrl_regs` | `mctl_sys_init`, `mctl_com_set_bus_config`, `mctl_com_init` | The SoC resets and interfaces come first, followed by DDRC writes. `MSTR0 @ 0x0a110000` is `0x03081008` for group 2 and `0x03081002` for LP4 with the same rank count. The generic table assigns bits 3 and 1 to LP5 and LP4 respectively, and `[20:16]` to burst length |
| Ranks, addressing and ODT | `mctl_com_set_controller_` functions ending in `config`, `odt` and `address_map` | `ODTMAP @ 0x0a110c9c = 0x303`, `ADDRMAP1 @ 0x0a130004 = 0x3f18`. The controller rank termination map and PHY electrical settings are programmed separately |
| Per-frequency timing and refresh | `mctl_com_set_channel_timing`, `auto_cal_timing` | Both CH0 and CH1 write `DRAMSET1TMG*`, `RANKTMG*`, `DFITMG*`, `RFSH*`, `ZQ*` and related registers in F3 → F2 → F1 → F0 order. Some timing calculations round the scaled product of time and frequency up |
| `seq_set_skip_dram_init` and software self-refresh | `mctl_com_init`, `mctl_com_set_channel_timing` | `PWRCTL[11]=1`, `INITTMG0 @ 0x0a110d00 = 0xc00100db`, `[31:30]=3`. The fixed LP4 case writes `0xc001036f` with the same two high bits |
| [pre_phyinit](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) | Operations in `mctl_com_init` before starting the PHY | `RFSHCTL0[0]=1` temporarily disables auto-refresh. `DFIUPD0[31:30]=3` restricts automatic updates. `DFIMISC` changes from `0x10004` to `0x10014` inside the SWCTL window to release `dfi_reset_n` |
| `phyinit → post_phyinit → seq_dfi_initialization` | `mctl_phy_init → *_timing_after_phy → mctl_dfi_init` | LP5 adjusts timing from training results. The handshake, exit from software self-refresh and normal-mode check follow. See sections 5 and 6 |
| Restore operating settings | `mctl_com_set_controller_after_phy` | Resumes automatic refresh. The reference CINIT also restores `DFIUPD0` after line 652. The direct ARM MMIO trace shows no equivalent write, so the reference ending cannot be assumed here |

**Why does training still run with `skip_dram_init` set?** [Line 3806 of the generic register table](../../references/ddr54.md#memorymapxml) defines `INITTMG0[31:30]=11b` as skipping the controller's own power-up routine and starting from self-refresh. The DWC reference chooses 3 when PHY training runs. It chooses 1 when skipping PHY training, and only then calls a separate manual LPDDR4/5 initialization sequence. See the [CINIT branch](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences). A733's setting and subsequent PMU calls fit the first case. The exact order of device reset, MR commands and ZQ on the bus still needs a corresponding firmware trace.

**Address calculation.** The channel base is `B = 0x0a100000 + ch × 0x400000`. The common controller block starts at `B+0x10000`, address mapping at `B+0x30000` and frequency timing at `B + f × 0x100000 + offset within group`. The strides come from A733 accesses. Normalize them to CH0/F0 for counting. Other channel strides in the local reference instance may differ.

The [83-row register comparison](ddrc_crosswalk.csv) gives the A733 writer, instruction offset, example value, `mmio_seq` and line references for [RTL APB decoding](../../references/ddr54.md#dwc-ddrctl-apb-adrdec), [CINIT programming](../../references/ddr54.md#dwc-ddrctl-cinit-prgm-regb-ddrc) and the [generic table](../../references/ddr54.md#memorymapxml). For example, `MSTR0` maps to RTL line 599. `RANKTMG0` maps to line 1160 and [FREQ programming line 2645](../../references/ddr54.md#dwc-ddrctl-cinit-prgm-regb-freq). Only the generic table identifies `DFITMG4/5` and `DQSOSCCTL0`. The sole unnamed offset in both tables is `0x5b8`. At `mctl_com_set_channel_timing+0x92c` the library writes `0x147` there across two channels and four frequency states. These 83 offsets cover only the controller accesses in this LP5 path.

<a id="phy"></a>

## 5. Which PHYInit steps appear in libdram?

Compare the [DWC PHYInit sequence](../../references/ddr54.md#dwc-ddrphy-phyinit-sequence) with the [LP5 host call trace](../lp5_calls.csv). The reference directory is named `ddr5`. The comparison uses the common sequence and verifiable CSRs. LPDDR-specific message fields are interpreted from actual A733 bytes.

| Reference step | A733 implementation | Evidence |
| --- | --- | --- |
| Input, A power, B clocks and reset | `buf`, `dram_vol_set`, `mctl_sys_init`, `mctl_channel_init` | Platform integration. The reference assigns A/B to `userCustom` |
| C configure the PHY | `ddrphy_phyinit_C_initPhyConfig` and `...PsLoop` | Common CSRs once, then per-state settings. The LP5 baseline writes 45 halfwords once and 1566 each round |
| D load IMEM | `dwc_ddrphy_phyinit_D_loadIMEM → lpddr5_phyinit_D_loadIMEM` and the LP4 equivalent | Selects the protocol and loads instructions at `0x0a9a0000` once per core initialization. Zero padding brings the total to 64 KiB |
| E switch the DFI clock | `dwc_ddrphy_phyinit_E_setDfiClk` | The reference `userCustom_E` operation appears here in both `DFIMISC[12:8]` fields and the SoC's `0x02002c00[4:0]` |
| F load DMEM | `dwc_ddrphy_phyinit_F_loadDMEM → lpddr5_phyinit_F_loadDMEM` and equivalents | Builds the current state's message from a protocol template and loads it at `0x0a9b0000`. Inputs include frequency and MRs |
| Board wiring | `mctl_phy_set_address_remapping`, `mctl_phy_set_data_remapping` | Remaps CA and DQ between F and G, writing 14 and 32 halfwords per state respectively |
| G execute firmware | `dwc_ddrphy_phyinit_G_execFW` | Resets, starts, handles the mailbox response and halts again. Found at `0x8338` in standard SD |
| H read results | G handles the mailbox. Later `mctl_com_set_channel_timing_after_phy` reads DMEM for LP5. Saving is conditional | No separate `H_readMsgBlock` symbol was found. An equivalent H call on every round remains unproven |
| I load PIE | `dwc_ddrphy_phyinit_I_loadPIEImagePsLoop` and `ddrphy_phyinit_I_loadPIEImage` | Each successful state gets its own configuration. The common part follows. The PHY initialization engine runs PIE sequences separately from PMU training instructions |
| J enter normal operation | `mctl_dfi_init` and controller finalization | The controller performs the work corresponding to `userCustom_J_enterMissionMode` |

**Execution order.** `mctl_phy_init` runs common C and D first. Then it visits **P1 → P2 → P3 → P0**, running per-state C → E → F → CA/DQ remapping → G → per-state I. Common I finishes the sequence. The unit of work is a PHY state, so the two-channel sample makes four G calls in total. Clearing `tpr13[2]` leaves P0 alone. The reference also lists an optional second round of 2D training. The A733 baseline has one D and four G calls. The name `save_phy_2d_training_result` alone cannot establish a second full round. [PHY access counts](../lp5_phy.csv) · [Conditional experiments](../cases.csv)

| Protocol | IMEM payload | Initial DMEM template | PIE 1 / 2 / 3 / 4 payload bytes |
| --- | ---: | ---: | --- |
| LPDDR4 | 51,672 B | 220 B | 1,152 / 960 / 2,202 / 2,154 |
| LPDDR5 | 64,160 B | 1,334 B | 4,512 / 3,696 / 2,580 / 2,532 |

**Frequency states.** The logged frequencies follow `floor(4 × dram_clk / (1 + ((tpr2 >> (8 × P)) & 31)))`. P1, P2, P3 and P0 give 1200, 800, 400 and 1800 MHz. Just before G the little-endian halfword at DMEM byte offset `+6` reads 2400, 1600, 1600 and 3600 respectively. F imposes a floor of 1600, so halving the message value cannot always recover the logged frequency. [DMEM differences](../dmem_deltas.csv)

**Phase G gives direct evidence for the host interface.** A733 makes 16-bit accesses at `0x0a900000 + 2 × CSR word address`. The [CSR definitions](../../references/ddr54.md#dwc-ddrphy-csr-all-cdefines) give `tAPBONLY=0xd0000`. The [MicroReset offset](../../references/ddr54.md#dwc-ddrphy-csr-all-cdefines) is `0x99`. Together they yield exactly `0x0aaa0132`. The ARM host selects `0x0aaa0000=1`, then writes `9 → 1 → 0` to reset and halt, release reset and start execution. It polls `0x0aaa0008`, assembles a 32-bit message from `0x0aaa0064 / 0x0aaa0068`, acknowledges via `0x0aaa0062` and halts the microcontroller. This matches the key steps of [DWC G_execFW](../../references/ddr54.md#dwc-ddrphy-phyinit-g-execfw). The library requires success code 7. With fixed group 2, simulating `0xff` on the first return produces a zero result before DFI.

<a id="experiments"></a>

## 6. Experiments in both directions

### 6.1 How board inputs reach the PHY and controller

[Allwinner's V881 tuning guide](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param/#dram配置参数详解) groups parameters by clock, capacity, drive and termination, delays, mode registers and other functions. To see what A733 actually uses, we changed one group 2 word per run, holding all other inputs and simulated responses constant. We compared DDRC writes, PHY writes outside SRAM and DMEM snapshots on each entry to G. Parameter offsets are relative to `buf`. DMEM offsets are in bytes.

| Field | Input change | Observed effect |
| --- | --- | --- |
| `dram_dx_odt`, `+0x08` | Low byte `0x0e → 0x0f` | Phase C PsLoop writes `0x0e00 → 0x0f00` at PHY address `0x0a920090`. DDRC `ODTMAP` stays unchanged in this case |
| `dram_dx_dri`, `+0x0c` | Low byte `0x0f → 0x0e` | Write at `0x0a920080` changes from `0x0f0f` to `0x0e0e` |
| `dram_ca_dri`, `+0x10` | Low byte `0x0f → 0x0e` | Write at `0x0a960080` changes from `0x0f0f` to `0x0e0e` |
| `dram_mr3`, `dram_mr11` | `6 → 7` and `0x1b → 0x1a` respectively | Four bytes each at DMEM `+0x62–65` and `+0x6a–6d` change with their corresponding input before each G |
| `dram_mr12`, `dram_mr14` | `0x44 → 0x45` and `0x1d → 0x1c` respectively | DMEM `+0x6e–71` and `+0x76–7d` change, covering four and eight bytes per round respectively |
| `dram_tpr2`, `+0x60` | P1 code `5 → 11` | P1 log 1200 → 600 MHz, DMEM `+6` halfword 2400 → 1600, CH0/F1 `DRAMSET1TMG0 @ 0x0a200000` changes from `0x20060a0d` to `0x20030507` |
| `dram_tpr6`, `+0x68` | `0x3514 → 0x3515` | No change in the LP5 observations above. Section 3 describes a separate conditional LP4 use, so this test cannot establish that the field is unused across the library |

In the [233 differences](parameter_effects.csv), `PHY CSR word` uses halfword offsets. `DMEM byte` describes snapshots just before G, excluding PMU execution results. The same CSR offset can have different meanings under different protocols. The table leaves electrical codes in their original form without converting them to ohms or Vref voltages. MR bytes in the message establish what the ARM host prepared. The final command sequence reaching the device remains unknown.

### 6.2 How PHY results feed back into the controller

**The post-training step is particularly revealing.** In this reference package the [DWC LPDDR function `dwc_ddrctl_cinit_apply_training`](../../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) only logs a message and returns success. The call remains at line 286 of `post_phyinit`. Allwinner performs an actual calculation at this point. `mctl_channel_init+0x116` calls the PHY. On success, type 9 calls `mctl_com_set_channel_timing_after_phy` at `+0x126` and again at `+0x132` for two channels. All 980 bytes match at `0x101c0` in SD Boot0. Type 8 skips both calls.

The function reads PHY DMEM and CSRs, compares several bytes, waits for the relevant queue states in `OPCTRLCAM` and commits updates via `SWCTL/SWSTAT`. We changed a single halfword from `0` to `0x0404` only when this function read it. The table shows the effects on CH0/F0.

| Input offset in DMEM | Affected controller fields | Change in counts |
| --- | --- | --- |
| `+0x26` | `RANKTMG0.diff_rank_rd_gap` | 11 → 15 |
| `+0x28` | `RANKTMG1.rd2wr_dr`, `DRAMSET1TMG2.rd2wr`, `DRAMSET1TMG24.rd2wr_s` | 19 → 23, 17 → 21, 15 → 19 |
| `+0x2c` | `RANKTMG1.wr2rd_dr`, `DRAMSET1TMG2.wr2rd`, `DRAMSET1TMG9.wr2rd_s` | 34 → 38, 18 → 22, 13 → 17 |
| `+0x30` | `RANKTMG0.diff_rank_wr_gap`, `DFITMG1.dfi_t_wrdata_delay` | 9 → 13, 7 → 11 |

An independent rerun of the last row changed `0x0a100d04` from `0x0000090b` to `0x00000d0b` and `0x0a100584` from `0x00070303` to `0x000b0303`. The training result affects the cross-rank gap and DFI write delay. Looking only at initial register values would hide this step. [Field differences](../feedback.csv)

<a id="return"></a>

## 7. When does Boot0 consider DRAM ready?

1. **DFI handshake.** Compare the [DWC common DFI sequence](../../references/ddr54.md#dwc-ddrctl-cinit-common-sequences) with [LP5 MMIO](../lp5_mmio.csv) starting at sequence number 178150. For CH0, `mctl_dfi_init` writes `SWCTL=0`, sets `dfi_init_start` at bit 5 with `DFIMISC=0x11015 → 0x11035` and commits with `SWCTL=1`. After waiting for `SWSTAT[0]` and `DFISTAT[0]` it reopens the window, clears the start bit and clears `PWRCTL[11]` to exit software self-refresh. It checks `STAT[5:4]=0` and `STAT[1:0]=1`, then clears `DFIMISC[0]`. The finalization function clears `RFSHCTL0[0]` to resume automatic refresh and writes `0x15014` to `DFIMISC`.
2. **Prepare DFS.** In multi-frequency mode `dfs_cfg` lays out controller operations, polls, MR commands and clock switches starting at `0x0a021800` in 16-byte slots. LP5 group 2 produces 75 commands, fixed LP4 produces 63, and clearing `tpr13[2]` gives zero. These counts refer to the commands prepared in advance. [DFS trace](../dfs.csv)
3. **Save training results.** With `tpr1[31]=0` and `tpr10[29]=1`, `save_phy_2d_training_result` reads 72 halfwords from the PHY. It takes the low seven bits of each and packs four values per word into 18 words at `buf+0x80…+0xc7`. For LP5 it switches MR16, reads MR14 and MR15 by channel and rank, writes them to `buf+0xc8` and `buf+0xcc` respectively and restores MR16. With `tpr10[30]=0` it clears bit 29, producing `0xb25f0000 → 0x925f0000` in group 2. Clearing bit 29 alone still leaves four G calls. Saving results and launching firmware have separate controls. This test establishes writeback to RAM. Persistence after power loss requires separate evidence.
4. **Compute or read capacity.** With `para2[31]=1` the library takes the MiB count from `[30:16]`. Otherwise `DRAMC_get_dram_size` uses geometry, ranks and channels, and the library writes the result into the upper half of `para2`. In group 2, `para1=0xa10a` gives 10 in the low four bits, 16 in `[11:4]`, 2 in `[13:12]` and 2 in `[15:14]`. Add 1 from `para2[15:12]`. This path computes `2^(10+16+2+2+1−18)=8192` MiB, changing `para2` from `0x00001001` to `0x20001001`. The result follows from the input. Setting only `tpr13[16]` returns 6144 MiB. Specifying `para2=0x90001001` returns 4096 MiB.
5. **Short read/write test.** `dramc_simple_wr_test` writes and reads 4096 32-bit words in each of two windows, using `0x01234567+i` and `0xfedcba98+i`. The first starts at `0x40000000`. The second is offset by `floor(min(capacityMiB,4096)/2)` MiB, giving `0xc0000000` in the 8192 case. Each window tests just 16 KiB.
6. **Return to Boot0.** If a key step or the short test fails, `init_DRAM` returns 0. The [error path in public main](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L79) cleans up and jumps to FEL. On success Boot0 receives the library's MiB count. A nonzero `BT0_head.dram_size` overrides it. The SD instructions also read header offset `+0x318`. This override happens after the library's short test. Boot0 then calls `mmu_enable(dram_size)` and initializes the heap. When the next-stage header is present and conditions such as a non-RTOS boot are met, public Boot0 [writes capacity and copies 32 words](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L161). A separate parameter area handoff depends on `CFG_SUNXI_BOOT_PARAM`. This is where the Boot0 trace ends.

<a id="v881"></a>

## 8. How the Allwinner V881 documentation applies

| Allwinner section | What it tells us about this A733 call chain |
| --- | --- |
| [DRAM fundamentals and DDR IP](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-basics/#ddr-ip) | Distinguishes controller commands and timing, PHY pins and sampling, and the DFI interface between them. See sections 4, 5 and 7 |
| [DRAM tuning and read/write training](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param/#读写训练原理) | Explains sampling relationships between CK and CA/CS, write DQS and DQ, and read DQS and DQ, as well as termination, drive strength and Vref. On A733 we can observe the host preparing inputs, starting firmware and consuming results. Which variables the PMU sweeps, in what order and how it selects a point remain open |
| [DRAM tuning and parameter definitions](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param/#dram_type) | Types 8/9 and the explicit-capacity bit match the A733 samples. V881 interprets the low bits of `para1` as page size and `[15:12]` as banks. Section 7 shows the A733 size calculation. V881 `dram_zq / dram_odt_en` cannot be substituted directly for A733 `dx_odt / dx_dri / ca_dri`. Allwinner also notes that [tpr13 depends on the project](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param/#dram_tpr13) |
| [Qualifying a new DRAM part](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-new-bringup/) | DragonHD trials at low frequency, drive and termination tuning, raising the clock, validation and copying settings to FEX belong to part qualification. Boot uses the selected parameters. The short power-on test cannot cover high-bandwidth stress, hot and cold conditions, repeated restarts or self-refresh |
| [Basic DRAM parameters](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/basic-ddr-param/) | The examples cover V881 SiP DDR2/DDR3 and external DDR3. For A733 LPDDR4/5 the relevant evidence comes from the board FEX and the library's actual accesses |

<a id="verify"></a>

## 9. Reproducing the checks

Prepare the tools using the [replay guide](../../docs/archive/en/replay.md) and run the following commands from `DDR/`. Register names come from [recorded annotations](../../references/observed.csv). The scripts recompute addresses, counts, written values and callers.

```powershell
python -B docs/tools/fetch.py history
python -B docs/tools/check.py --history
$bsp = '.inputs/bsp/u-boot-aw2501'
$board = "$bsp/spl-pub/board/a733/libsun60iw2p1_sdcard.a"
$lib = "$bsp/dramlib/sun60iw2p1/spl_libdram/libdram"
arm-none-eabi-objdump -dr -j .text.init_DRAM $board
arm-none-eabi-objdump -dr -j .text.init_DRAM -j .text.mctl_channel_init $lib
```

[verify_bsp.py](verify_bsp.py) reuses the matching routines in [verify.py](../verify.py) and the host model in [trace.py](../trace.py) to check the BSP. It rebuilds the TXT file and three CSVs in this directory. It checks the standard SD entry point, board symbol sizes, selection and cache paths, LP5 baseline MMIO against the existing trace line by line, parameter changes, one feedback example and one PMU failure. It also reruns LP4 rank fallback and fixed parameters, plus LP5 with a single frequency and with saving disabled. The other capacity examples use V0.601 rows from the existing [replay table](../cases.csv). The script runs no packer and never accesses a physical boot device.

**What to capture on hardware.** Record the Boot0 hash, selection log, type and clock in the final `buf` and the value of `tpr13`. Save DMEM after each G returns and before the next F loads. Read `RANKTMG0/1`, `DRAMSET1TMG2` and `DFITMG1` before and after `mctl_com_set_channel_timing_after_phy`. Those observations help distinguish an unexpected parameter group, training failure and a difference in the post-training timing update.
