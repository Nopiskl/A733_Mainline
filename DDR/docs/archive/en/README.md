# A733 DDR engineering guide

[DDR home](../../../README.md) · [Current chapters](../../README.md) · [中文详细章节](../../zh-CN/README.md) · [Rayson parameters](rayson.md) · [Reproduction](replay.md) · [References](../../../references/README.md)

Start with the image that actually boots and the 32 words present when it calls `init_DRAM`. Two boards using the same SoC and FEX can see different inputs because of packaging, board selection or cached training data. The analysis below concerns the **ordinary AW2501 Boot0 templates and V0.601**. For a separate comparison with the `_lpddr5` SD template, R6 and R9, see [power and training](power-and-training.md). That chapter also covers the [32 input roles](power-and-training.md#inputs), [community PMU](power-and-training.md#community) and [new replay checks](replay.md#training).

## Which implementation runs?

| Evidence | Finding |
| --- | --- |
| [Public nboot path and build options](../../02-boot0.md) | The A733 public board configuration selects FPGA code. The non-FPGA `init_DRAM` in the public SD board object is only 18 bytes and normally returns zero. Disabling one macro leaves other definitions and link dependencies to resolve. |
| [Radxa packaging](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L79) | Regular A7A/A7Z SD targets copy a prebuilt Boot0 image, then update the copy with board configuration. The separate source-build target follows another path. |
| [ARM call sites](../../../analysis/bsp_boot0/entry_evidence.txt) · [symbol matches](../../../analysis/aw601_match.csv) | In the ordinary SD image the Thumb call at file offset `0x170c6` targets `0x2bdc`. Its 308-byte entry matches V0.601 after masking known relocations. Across this image 46 functions match uniquely, 214 branches check out and 12 arrays match byte for byte. |
| [Selection tests](../../../analysis/bsp_boot0/parameter_source.csv) | In the SD mode-3 case, the ADC bucket and first valid GPIO select a group. An empty slot falls back to the main group. A valid Bootparam can then supply different DRAM data. |

The two public entry branches are chosen at compile time. In the ordinary SD template, `r0` is zero and `r1` is the pointer returned after Bootparam loading. The selected header holds 128 bytes at `+0x38`. The cache spans four 512-byte blocks. A valid cache must pass the magic, Boot0 checksum, data checksum and chip ID checks. On the fallback path, the selected 128 bytes are copied into the DRAM information area. That area is **512 bytes**. Keep the surrounding Bootparam context and the extension space for results, including writes at `+0x80…+0xcf`.

For example, with synthetic ADC 608 and GPIO0 low, the header selected group 2. A valid cache containing group 1 changed the actual input to group 1. A bad checksum restored the group 2 input. If a change seems ineffective, archive the packaged image, header, cache status and entry buffer before changing anything else. The [later U-Boot code](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c) has a conditional update path. Verify persistence on the particular board.

[PMU messages and Bootparam](pmu-and-bootparam.md) follows the 80-byte extension through a simulated SD write and the next boot. [Reproduce the comparison](replay.md#handoff) to distinguish a cached startup from a fresh one.

## What the host does

This is a condensed reconstruction. Labels for operations group several calls. See the [full call sequence](../../../analysis/lp5_calls.csv), [relocations](../../../analysis/aw601_refs.csv) and [Chinese pseudocode](../../03-init.md).

```text
init_DRAM(0, p):
    prepare SoC controls and request board voltages
    if tpr13 bit 0 is clear: scan geometry, retrying the core as needed
    set clocks, resets and MBUS
    for each enabled channel:
        configure the bus, address map, timings and refresh
        prepare the controller for PHY initialization
    configure the PHY and load IMEM
    for each state in [P0] or [P1, P2, P3, P0]:
        program state-specific CSRs and DFI clock
        populate DMEM, apply CA and DQ mapping
        start firmware, wait for the mailbox result, stop on failure
        load state-specific PIE data
    load common PIE data
    for LPDDR5: apply training feedback to each enabled controller
    complete DFI handshaking and restore controller operation
    if enabled: generate DFS commands
    if enabled: save training data in the extended parameter buffer
    derive or override size, update the buffer, run the short memory test
    return size in MiB on success, or zero on failure
```

For controller work, start at `mctl_channel_init`, `mctl_com_init` and `mctl_com_set_channel_timing`. Track the LPDDR5 correction in `mctl_com_set_channel_timing_after_phy`, then `mctl_dfi_init` and `mctl_com_set_controller_after_phy`. The first group establishes timings. The feedback stage can change them after firmware execution. In the [dual-rank group 2 experiment](../../../analysis/feedback.csv), injecting `0x0404` at DMEM byte offset `+0x28` changed three read-to-write counts by four. Offsets `+0x26`, `+0x2c` and `+0x30` affected other fields. These are controlled inputs. Capture real DMEM after each G return and before the next F load, together with controller values before and after the correction.

### What can be attributed to the IP vendor?

PHYInit phase names, mailbox accesses and the separation of IMEM, DMEM and PIE provide strong evidence of a shared interface and sequence. C configures the PHY, D loads instructions, E sets the DFI clock, F prepares data, G executes firmware and I loads PIE. The embedded PMU executes training. The ARM emulator supplies its responses. Neither the precise algorithm nor the source reuse percentage can be established from these traces.

The DDR controller comparison rests on register behavior, including timing, address mapping and DFI, plus platform-specific clock, channel and DFS handling. Of [83 normalized offsets](../../../analysis/bsp_boot0/ddrc_crosswalk.csv) in the LP5 baseline, 60 matched the comparison instance and 22 matched the generic map only. `0x5b8` remains unnamed. The [reference instance](../../../references/ddr54.md) targets DDR4/DDR5 and has shared LPDDR paths in CINIT. Treat its names and field labels as annotations. The [UDIMM diagram](../../../work/ddr54-init.html) illustrates that reference when opened locally. Follow the ARM trace for A733.

## Comparing the code lines

The [revision manifest](../../../references/sources.csv) pins each tree and submodule. Observations about upstream apply to those commits.

- The official U-Boot snapshots checked in this study lacked an A733-specific DRAM driver. The InfernoEmbedded host branch adds a sunxi SPL path for Orange Pi 4 Pro. Its complete path needs compatible PMU firmware and generated headers. A missing-firmware build can return zero.
- The community `dram_sun60i_a733_tables.h` holds controller writes, training messages, board mapping, PIE and post-training setup. In a [raw table comparison](../../../analysis/community_table.csv), 69 of 79 distinct addresses agreed with the first CH0 writes of A7A group 2. Ten differed and seven entries repeated. Dynamic edits and board differences matter. Keep the PMU and LPDDR4 experiments at their respective revisions.
- Check protocol detection using both LP4 and LP5 traces. In the compared samples `MSTR0` bit 19 was set for both. The generic map points to bits 1 and 3 for LP4 and LP5. A single sample cannot settle the implementation on another revision.
- Radxa dlan17 embeds [ddr.bin](../../../../u-boot/awbin/a733/ddr.bin), whose version string is V0.6036. [V0.6035 against V0.601](../../../analysis/versions.csv) shows refresh and address-map differences. [Partial matches to V0.6036](../../../analysis/radxa6035_match.csv) do not establish that it behaves exactly like V0.6035.

The [Chinese U-Boot chapter](../07-uboot.md) links to the specific driver, PMU, packaging and table sources. Before changing code, decide which artifact the board will actually execute.
