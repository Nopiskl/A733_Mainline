# 08 Can the community PMU handle every vendor training request?

[English contents](README.md) · [简体中文](zh-CN/08-pmu.md)

In one LPDDR5 experiment, the first 262 bytes V0.601 supplied to the vendor PMU **matched the community template byte for byte**. Would the two programs produce identical trained values on the same board? The capture stops just before launch. Calibration happens afterward.

## What does libdram give the PMU?

ARM loads two kinds of data. IMEM receives machine instructions for the PHY's ARC EM4. DMEM holds frequency, channel, rank, MR and training inputs plus working data. `SequenceCtrl=0x125f` is a step mask. It says nothing about phase increments, rejection of anomalous windows or how to combine measurements into a final setting.

The community author's [implementation notes](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/doc/board/allwinner/a733-pmu.rst#L16-L37) describe a C firmware implementation and its hardware interface. The program runs its own algorithms on a similar kind of input. The useful questions are whether both implementations accept the same inputs, control the same hardware and deliver compatible results to the host.

## Which inputs actually match?

The [comparison](tools/handoff.py) compiles the community [message structure](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L110) and [template](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307) with ARM GCC. At 3600 MT/s with two ranks and pin remapping enabled, the host patches leave the template's rate, ranks and switch values unchanged. On the other side, V0.601 runs until each entry to `dwc_ddrphy_phyinit_G_execFW`, where we capture DMEM. Compare the first `0x106` bytes of the final P0 round.

| A7A input | PMU launch order | P0 rate | Different bytes out of 262 |
| --- | --- | ---: | ---: |
| Original group 0 | P1, P2, P3, P0 | 4800 MT/s | 6 |
| Original group 2 | P1, P2, P3, P0 | 3600 MT/s | 23 |
| Group 0 with clock 1800 and TPR13 `0x61` in memory only | P0 | 3600 MT/s | **0** |

The [nine captured rounds](evidence/pmu-compat.csv) show differences in MR11, MR14/15, MR17, CA Vref and state flags even at equal rates in the second row. In the last row ARM still programs CA and DQ remapping in separate registers. Equal messages leave much of the PHY's initial state outside the comparison.

### Why do 23 bytes differ at the same 3600 MT/s?

Focus on group 2 at P0. The [original FEX](evidence/matrix.csv) and [community template](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307-L332) appear to differ in just a few MRs. Expand the bytes in the order the PMU sees them. The offsets below are byte offsets from DMEM.

| Region | Allwinner A7A group 2 | Community template | Different bytes |
| --- | --- | --- | ---: |
| `06a…06d` MR11 | `1b 1b 1b 1b` | `13 13 13 13` | 4 |
| `076…079` MR14 | `1d 1d 1d 1d` | `2e 2e 2e 2e` | 4 |
| `07a…07d` MR15 | `1d 1d 1d 1d` | `2e 2e 2e 2e` | 4 |
| `082…085` MR17 | `86 ae 86 ae` | `06 2e 06 2e` | 4 |

Three input words account for 16 differences. MR14 seeds MR15 on this fresh run, accounting for eight bytes alone. Both sides OR `0x28` into MR17 slots two and four, leaving the difference in bit 7 intact. The other seven offsets are `004, 01c, 0f0, 0f2, 0f3, 103, 104`. The rate bytes at `+0x06` and `+0x07` match exactly.

With group 0 all four rows of MR differences disappear, but the rate changes. In little-endian order 4800 is `c0 12` and 3600 is `10 0e`. Add `004, 0f0, 0f2, 0f3` and that gives the six recorded differences. The zero-difference control changes two things, setting group 0 to 1800 MHz and disabling multiple states. It neither isolates a clock-only change nor validates a new FEX on hardware.

**DMEM also contains working data.** Allwinner preloads 1334 bytes at `+0x46a` matching the [dmem_lpddr5 array](../analysis/aw601_match.csv#L3). Each of the nine captures has 636 nonzero bytes beyond the message. The [community ARM code](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L436) clears that space. ARC then fills some initial values in [pmu_sdata_init](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1663). Four individual bytes, a five-byte command table and a 21-byte step table match at all 30 corresponding locations. Some initialization moved from host to firmware. Equivalence of the remaining working data is still open.

## How does firmware choose an operating point?

Follow [pmu_train_dispatcher](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1684) into the search routines. Each of these examples leads to a calculation or a write in the community sources.

| Training task | What the community code does | What it achieves |
| --- | --- | --- |
| Command and address | [Searches CA0 through CA6 separately](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2383) for continuous passing intervals, centers a qualifying wide window and [writes through the pin map](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2537) | Each CA line can have its own delay. No valid window triggers an error. |
| WCK and CK alignment | [Scans 15 phase positions per channel and rank](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L2391), records feedback transitions for the data groups, computes and latches alignment | Establishes relative timing between data and command clocks |
| Data sampling and reference voltage | [Conditionally runs self-tests and delay calibration](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1620). A [two-dimensional routine](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_eye.c#L1288) can weight a center by passing interval width. | Delay and voltage describe different margins. Computing the point requires valid samples. |

This C outline of the CA search omits acquisition, thresholds and ties. It shows why boards with identical initial settings can end up with different results.

```c
for (unsigned ca = 0; ca < 7; ++ca) {
    struct window w = widest_acceptable_pass_run(samples[ca]);
    if (!w.valid)
        return PMU_ERR_LPCA_NO_CA_WINDOW;
    unsigned center = w.left + (w.right - w.left) / 2;
    program_ca_delay(pin_map[ca], center);
}
```

A function's presence tells us little about whether each round executes it. For bit 6 the header says `PMU_SEQ_SEARCH_WIN`. The [actual branch](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1775) leads to `pmu_cal_vref_dac_step_adjust(0x13)` and then to WCK/CK alignment in [case 19](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2264). The name alone cannot establish that a full two-dimensional eye scan ran.

### Follow bit 6 to the 15 phase positions

`0x125f & 0x40` is nonzero. The [dispatcher](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L1775-L1783) prepares the workspace, writes stage `0x0040`, calls `pmu_cal_vref_dac_step_adjust(0x13U)` and writes `0x8040` on return. The argument `0x13` is decimal 19. In [case 19 of the switch](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2264-L2266) the call is `pmu_cal_wck_ck_align_pulse_send(channel, rank)`. Stopping at the helper whose name mentions Vref would suggest a voltage adjustment and miss this alignment operation.

The [phase sweep](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L2391-L2429) uses two representations of the same position. The C below keeps the encoding arithmetic and abbreviates the latch, pulse and feedback operations.

```c
for (unsigned iter = 0; iter <= 14; ++iter) {
    int tap = iter < 8 ? 7 - (int)iter : (int)iter + 1;
    int pos = iter < 8 ? -tap : (tap & 7);
    latch_phase((tap << 4) | tap);
    send_pulse_and_sample();
    for_each_active_slice(s) {
        unsigned now = feedback_bit0(s);
        if (now != previous[s]) {
            previous[s] = now;
            edges[s][n[s]++] = pos;
        }
    }
}
```

On the first iteration `tap` is 7. The two nibbles form `0x77` and the logical position is −7. Iteration eight reaches zero. Hardware codes 9 through 15 then represent +1 through +7. That gives 15 relative positions with zero sampled once. The loop stores samples and separately records where feedback changes. The actual code tracks two feedback bits. If the first transition occurs from −2 to −1, it records −1. Later calculations use transition counts, final levels and active slices. The 15 positions and selection rules belong to the community implementation. The vendor program could use different steps or criteria.

## Do the training steps correspond one for one?

V0.601 accepts a 13-bit step field. The [defined community stage bits](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L88-L108) combine to `0x17df`. The normal `0x125f` selects bits 0, 1, 2, 3, 4, 6, 9 and 12. All have community definitions and the default masks agree.

Change only the group 2 memory copy to request `0x127f`, `0x1a5f` or `0x1fff`. The Allwinner host still passes the value at DMEM `+0x10` in all four rounds. No dedicated community dispatch stages were found for bits 5 and 11. The host accepts those bits, but we do not yet know whether the vendor ARC gives them special meaning. Counting two missing features would be premature.

The [calibration code](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L3575) also checks `PMU_DMEM_CAL_OVERRIDE` at message `+0xce`. A nonzero value still permits matrix scanning but bypasses a set of rank-window checks. [Another branch](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1269) skips some writes. That illustrates how a [cache hit](07-training.md#reuse) could change the work done despite an unchanged mask. The vendor ARC's handling of this byte has yet to be independently confirmed.

<a id="feedback"></a>

## Can the two programs deliver results at the same offsets?

The community code has a [conditional per-channel calibration path](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c#L2099). Its [writes](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_deskew.c#L1473) and [address definitions](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/dwc_ddrphy_pmu_regs.h#L79) line up with [reads in Allwinner's mctl_com_set_channel_timing_after_phy](../analysis/lp5_mmio.csv#L810). Offsets below are hexadecimal bytes relative to the DMEM base.

| Community variable | CH0 | CH1 | Effect of injecting CH0 feedback into the vendor host |
| --- | --- | --- | --- |
| `diff_coarse` | `26–27` | `41–42` | Read gap across ranks |
| `res_diff` | `28–2b` | `43–46` | Read-to-write turnaround |
| `res_cross` | `2c–2f` | `47–4a` | Write-to-read turnaround |
| `diff_fine` | `30–31` | `4b–4c` | Write gap across ranks and DFI write-data delay |

In the [CH0 feedback experiment](../analysis/feedback.csv#L3), placing `0x0404` at `+0x28` raises the vendor host's read-to-write count from 19 to 23. This connects a community output location to its vendor consumer. Comparing the numbers they would actually measure on the same line requires swapping ARC firmware on the same board at the same frequency and PHY initial state.

The evidence supports **agreement on some input and output interfaces**. Full replacement also depends on workspace initialization, stage conditions, multi-state transitions and cache behavior. Running community SPL with its own PMU alone cannot prove that the PMU can run directly behind the V0.601 host.

[Contents](README.md) · [Community host](06-community.md) · [Training writeback](07-training.md) · [Power](09-power.md)
