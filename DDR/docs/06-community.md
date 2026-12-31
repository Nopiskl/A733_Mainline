# 06 How community U-Boot initializes the A733 from static tables

[English contents](README.md) · [简体中文](zh-CN/06-community.md)

In Allwinner's implementation, `dram_tpr6=0x3514` passes through bit extraction, loops and address arithmetic before the PHY sees a series of `0x35` writes. Open the community `dram_sun60i_a733_tables.h` and you can see the same addresses alongside `0x35`. **The tables store some results that would otherwise be computed during startup.** Firmware still trains the sampling points for the individual lines at boot.

Three revisions matter here. The [official U-Boot snapshot](https://github.com/u-boot/u-boot/blob/af98660d5964864feb70e7a7b5d963725e11c1fd/arch/arm/mach-sunxi/Makefile) at `af98660d5964` lacks this A733-specific driver. The ARM excerpts come from community commit `32a54a0203d7` and the ARC code from `57c2d3202c9d`. The driver and tables are by Alastair D'Silva, GPL-2.0+. The [conditional include in the host driver](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L22-L25) references `pmu/sunxi_pmu_abi.h`. The pinned host tree lacks that file, so the message fields and status codes below use [the definitions at `57c2d3202c9d`](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h). Comparing their interfaces does not establish a complete standalone firmware build from the first community revision.

## How does one entry turn into 36 writes?

[Lines 208–211 in the table header](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L204-L211) contain four similar entries.

```c
{ PHY_BCAST_9LANE | 0x0a92009c, 0x0035 },
{ PHY_BCAST_9LANE | 0x0a92009e, 0x0035 },
{ PHY_BCAST_9LANE | 0x0a9200a0, 0x0035 },
{ PHY_BCAST_9LANE | 0x0a9200a2, 0x0035 },
```

`PHY_BCAST_9LANE` is a flag interpreted by the [table writer](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L275-L315). The code extracts the base address and iterates over four data bytes with nine lanes each. Expanding that branch for the first entry gives this loop.

```c
for (unsigned db = 0; db < 4; ++db)
    for (unsigned lane = 0; lane < 9; ++lane)
        writew(0x35, 0x0a92009c + db * 0x2000 + lane * 0x200);
```

The four per-lane entries cover 144 addresses. Four AC entries each add two, and [one DBYTE entry](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L259) adds four, making 156. In PRO3 and all five LPDDR5 groups on A7A, changing V0.601 TPR6 from `0x3514` to `0x3414` affects exactly the same [156 addresses](evidence/tpr6.csv). The 72 expanded from the first two entries also coincide with the set read by Allwinner's save routine.

## Who consumes each table?

| Static data | Consumer and timing |
| --- | --- |
| `dram_umctl2_ch_regs` | ARM configures both controllers before training, with exceptions for rank count and density. |
| `dram_phy_init_regs` and `dram_phy_pre_dmem_regs` | ARM sets shared PHY registers and initial values. PHY APB writes are 16 bits wide. |
| `dram_pmu_msg_block` | ARM copies and patches this round's training message before sending it to DMEM. |
| `dram_ac_pin_swizzle` and `dram_dq_pin_swizzle` | Board CA and DQ wiring. ARM writes these mappings separately to the PHY. |
| `dram_pie_*` and `dram_acsm_*` | [PIE and ACSM sequences and pointers](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L710-L745) loaded after training for later PHY operations |
| `dram_post_pmu_ch_regs` and `dram_post_pmu_tail_regs` | ARM finishes controller setup after training, then waits for normal mode on both channels. |

One thing is still missing, the program that executes training. It comes from `sun60i_a733_pmu_imem`. The [PMU branch build rules](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/Makefile#L55) use an ARC toolchain to generate a firmware header or accept an existing `PMU_FW`. The [driver entry](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L33) has a dedicated error path if the tables are present but usable firmware is missing.

## How does one header handle both one and two ranks?

Find these two lines in [dram_umctl2_ch_regs](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L23-L34). The first address matches the CH0 master configuration register in [Allwinner's controller sequence](03-init.md).

```c
{ 0x0a110000, 0x03081008 },
{ 0x0a110c9c, 0x00000303 },
```

Repeating the literal writes twice would leave two problems. The first rank guess can be wrong and the other channel has different addresses. [mctl_pre_pmu_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L892-L908) passes the same array to [mctl_write_regs_offset](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L334-L376) twice, with offsets 0 and `0x00400000`. This C equivalent expands the two entries for ordinary controller addresses, omitting other cases and error handling.

```c
uint32_t addr = regs[i].addr;
uint32_t val  = regs[i].val;
if (addr == 0x0a110000)
    val = (val & ~(0x0fu << 24)) | ((uint32_t)rank_mask << 24);
else if (addr == 0x0a110c9c)
    val = ((uint32_t)rank_mask << 8) | rank_mask;

if (addr >= 0x0a100000 && addr < 0x0a500000)
    addr += ch_offset;
writel(val, addr);
mctl_sync_hardware_state(addr, val);
```

| Attempt | CH0 `0x0a110000` | CH1 `0x0a510000` | Both at `+0xc9c` |
| --- | --- | --- | --- |
| Two ranks, mask 3 | `03081008` | `03081008` | `00000303` |
| One rank, mask 1 | `01081008` | `01081008` | `00000101` |

The writer compares against CH0 addresses before adding the channel offset. A single test therefore serves both channels. The PHY APB lies outside that range and the full writer uses `writew` there. The `u32` type of `val` in the table does not determine bus width.

Another useful address is `0x0a130004`. The community driver calls it `UMCTL2_CH0_ADDRMAP0_REG`. The [DDR54 address decoder](../analysis/bsp_boot0/ddrc_crosswalk.csv#L75) calls it `ADDRMAP1`. Matching addresses first avoids a one-register naming error. The community code writes `0x3f3f` for one rank, `0x3f16` for two ranks with 12 Gbit dies and the original table value otherwise. The same `0x3f16` appears in [Allwinner's density experiment](05-mr-tpr.md#freq).

Some writes require a pause before the next entry. [mctl_sync_hardware_state](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L196-L239) recognizes them. Setting `SWCTL` to 1 requires a `SWSTAT` acknowledgment. Clearing `PWRCTL` requires exit from self-refresh and entry into normal mode. Triggering an MR command requires waiting for the trigger bit to clear. A table can store the value to write. The hardware still determines when it is safe to proceed.

## Why copy a static message?

These fields from the [original template](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733_tables.h#L307-L332) describe the rate, ranks and electrical settings.

```c
.dram_rate_mts   = 3600,
.sequence_ctrl   = PMU_SEQ_FULL_TRAIN,
.ch0_dq_width    = 16,
.ch0_rank_en     = 0x03,
.ch1_dq_width    = 16,
.ch1_rank_en     = 0x03,
.mr11            = { 0x13, 0x13, 0x13, 0x13 },
.mr14            = { 0x2e, 0x2e, 0x2e, 0x2e },
.mr15            = { 0x2e, 0x2e, 0x2e, 0x2e },
.mr17            = { 0x06, 0x2e, 0x06, 0x2e },
```

The second and fourth MR17 bytes already contain `0x2e`. Allwinner reads `0x06` and sets extra bits. The community template stores the four resulting bytes directly. Since the driver may discover only one rank, [mctl_phy_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L924-L939) works on a local copy.

```c
struct pmu_message_block msg = dram_pmu_msg_block;
int ret;

BUILD_BUG_ON(sizeof(msg) != 0x106);
BUILD_BUG_ON(ARRAY_SIZE(sun60i_a733_pmu_imem) > 0x8000);
BUILD_BUG_ON(CONFIG_DRAM_CLK % 24 != 0);

msg.dram_rate_mts = clamp((u32)CONFIG_DRAM_CLK / 24U, 1U, 256U) * 48U;
msg.ch0_rank_en = rank_mask;
msg.ch1_rank_en = rank_mask;
if (!IS_ENABLED(CONFIG_DRAM_SUN60I_A733_PIN_SWIZZLE))
    msg.dq_swap_en = 0;
```

Changing `CONFIG_DRAM_CLK` affects the PLL and message rate. These assignments leave the rest of the timing table, MRs and board impedances as they were. The default 1800 MHz gives 3600 MT/s. The rate calculation alone cannot validate a port to another speed.

## What happens when ARM hands control to ARC?

The [second half of mctl_phy_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L940-L974) writes PHY SRAM twice. This excerpt combines the error checks while keeping the order of loading and startup.

```c
if ((ret = mctl_pre_pmu_init(rank_mask, is_12gb)))
    return ret;
mctl_pmu_load_sram(SUNXI_DRAM_PHY_IMEM_BASE, sun60i_a733_pmu_imem,
                   ARRAY_SIZE(sun60i_a733_pmu_imem));
if ((ret = mctl_write_regs(dram_phy_pre_dmem_regs,
                           ARRAY_SIZE(dram_phy_pre_dmem_regs))))
    return ret;
mctl_pmu_load_sram(SUNXI_DRAM_PHY_DMEM_BASE, (const u16 *)&msg,
                   sizeof(msg) / sizeof(u16));
mctl_phy_load_pin_swizzle();
if ((ret = mctl_pmu_run_training(log_err)))
    return ret;

writew(0, (void __iomem *)(SUNXI_DRAM_PHY_CTRL_BASE + PMU_REG_APB_MUX));
if ((ret = mctl_apply_pie_config()))
    return ret;
if ((ret = mctl_apply_post_pmu_config(rank_mask, is_12gb)))
    return ret;
/* Then wait for CH0 and CH1 to enter normal mode separately. */
```

The first payload is the program ARC runs. The second is the 262-byte message it consumes. The [mailbox code](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L489-L568) hands over the APB, releases ARC reset and acknowledges status messages until success, a fatal error or a timeout. Only success lets ARM load the PIE sequences.

### Why does a 262-byte message take 32768 writes?

Look at the two loops in [mctl_pmu_load_sram](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L431-L449). IMEM and DMEM use the same helper and `count` is in halfwords.

```c
for (i = 0; i < count; i++)
    writew(data[i], (void __iomem *)(sram_base + i * 2));
for (; i < 0x8000; i++)
    writew(0x0000, (void __iomem *)(sram_base + i * 2));
```

For DMEM the first loop writes `0x106 / 2 = 131` halfwords. The second writes 32637 zeros. The comment explains that filling SRAM initializes parity and clears any trailing data. This is why a message comparison isolates the first 262 bytes. Allwinner preloads nonzero working data beyond the message. The community host leaves some initialization to ARC. [Comparing the two layouts](08-pmu.md)

### How does ARM know when ARC has finished?

The [startup and acknowledgment code](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L493-L568) gives `APB_MUX` to the PMU, writes `9, 1, 1, 0` to reset control, then waits for the status bit to become 1. It next waits for 0, indicating a message is ready. The two waits have opposite polarity.

```c
/* Simplified mailbox loop, omitting countdowns and diagnostics. */
for (;;) {
    wait_poll_bit(0);
    uint32_t status = read_status_lo() | ((uint32_t)read_status_hi() << 16);
    write_handoff_1(0);
    wait_poll_bit(1);
    write_handoff_1(1);
    if (status == PMU_STATUS_SUCCESS) {
        stall_arc();
        return 0;
    }
    if (status == PMU_STATUS_FATAL_ERROR)
        return -EIO;
    /* Other messages have been acknowledged. Wait for the next one. */
}
```

ARM acknowledges even the final message before interpreting it. The [interface definitions](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/sunxi_pmu_abi.h#L81-L82) use `0x07` for success and `0xff` for a fatal error. Allwinner's G function leaves the success value 7 for the caller. The community `mctl_pmu_run_training` converts it to the C success return of zero. Comparing those returns directly would misclassify a successful round. Some failures produce no `ff` at all. A start or acknowledgment timeout returns `-ETIMEDOUT`.

## How does a static implementation discover capacity?

The [board SPL entry](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/board/sunxi/board.c#L696) calls [sunxi_dram_init](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1269-L1313). It tries two ranks with `rank_mask=0x03`. On failure it resets the clocks and tries one with `0x01`. After success it reads MR8. Density code 5 identifies 12 Gbit dies that need special address mapping. Those fields must be set while the controller is in reset, so another initialization precedes the final size probe.

Imagine one rank of 12 Gbit dies. The two-rank attempt fails. The one-rank attempt passes, establishing enough of a working interface to read MR8. On density code 5, the [driver](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c#L1270-L1313) keeps the one-rank mask and repeats initialization with `is_12gb=true`. The table writer now supplies `0x1f1f0808` to `0x0a13001c` and writes 3 to `0x0a130030`. After reset and reconfiguration the address decoder uses three-quarter density. The 12 Gbit figure describes a die. It says nothing by itself about the board having 12 GB.

Here repeated training attempts try different organizations. Allwinner's four consecutive rounds in a multi-state profile cover different frequencies. Round counts alone cannot compare performance.

[Contents](README.md) · [Saving and reusing training results](07-training.md) · [Comparing the PMUs](08-pmu.md)
