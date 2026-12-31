# 03 What happens inside init_DRAM?

[English contents](README.md) · [简体中文](zh-CN/03-init.md)

The previous chapter reached this call.

```c
dram_size = init_DRAM(0, (void *)sunxi_bootparam_get_dram_buf());
```

Suppose Boot0 has selected [group 2 on a Cubie A7A](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192-L225) and no valid saved block supersedes it. The table says `dram_clk=1800`, `dram_type=9`, `dram_para1=0xa10a`, `dram_para2=0x1001` and `dram_tpr13=0x65`. None of those words says “8192 MiB” outright. Yet 8192 is exactly what Boot0 receives.

Where does it come from? At 308 bytes, `init_DRAM` spends much of its time checking conditions, printing and calling helpers. The controller and PHY setup is behind `mctl_core_init`, which itself occupies just 18 bytes. That happens to match the length of the public board object's `init_DRAM` in the last chapter. One passes the result of `mctl_channel_init` back to its caller. The other clears the return register.

Follow group 2 through the [ARM call trace](../analysis/lp5_calls.csv) and its [register transactions](../analysis/lp5_mmio.csv). Other groups and deliberately altered inputs are identified where used. The C reconstructions preserve control flow and key return values while omitting most logging, temporaries and polling details. `dram_para_t` represents the layout starting at `buf` and `BIT(n)` means `1u << n`.

## Where the outer function can stop

```c
unsigned init_DRAM(int mode, void *buf)
{
    dram_para_t *p = buf;
    unsigned mib;

    /* Two SoC read-modify-write operations at entry */
    setbits_le32(0x03000160, BIT(8));
    clrbits_le32(0x03000168, 0xff);

    /* Only the dram_type == 9 LPDDR5 path is shown. */
    if (!dram_vol_set(p))
        return 0;

    if (!(p->dram_tpr13 & BIT(0)) && !auto_scan_dram_config(p))
        return 0;
    if (!mctl_core_init(p))
        return 0;

    if (!(p->dram_tpr1 & BIT(31)) && (p->dram_tpr10 & BIT(29))) {
        save_phy_2d_training_result(p);
        if (!(p->dram_tpr10 & BIT(30)))
            p->dram_tpr10 &= ~BIT(29);
    }

    if (p->dram_para2 & BIT(31)) {
        mib = (p->dram_para2 >> 16) & 0x7fff;
    } else {
        mib = DRAMC_get_dram_size(p);
        p->dram_para2 = (p->dram_para2 & 0xffff) | (mib << 16);
    }

    if (dramc_simple_wr_test(mib > 4096 ? 4096 : mib, 4096) != 0)
        return 0;
    return mib;
}
```

### If the first argument is zero, how does the library know this is LPDDR5?

The entry code saves the second argument, `r1`, in `r4`. It then reads the type with `[r4, #4]`. Offset four is the second word in `buf`, which contains 9. The zero passed in `r0` is separate from the FEX `dram_type`.

After the two read-modify-write operations at `0x03000160` and `0x03000168` there is a long loop that fills data starting at `buf+0x80`. It looks as though every start clears historical results. Check the preceding conditions. Only type 8 with particular TPR1 and TPR10 flags takes that path. This LPDDR5 run goes straight to `dram_vol_set`.

The same pointer now moves from the outer function's `r1` into `r0` as the first argument to `dram_vol_set`. That is why the [power trace](09-power.md) finds TPR0 at `r0 + 0x58`. This group requests 1080, 1080 and 560 mV from DCDC7, ELDO1 and DCDC6 in turn. Each successful driver call returns zero. The wrapper adds the three results and on success returns the last voltage, 560. Hence `if (!dram_vol_set(p))` catches failure. Check the branch at each call site before interpreting zero.

### Do we still probe the memory if the board configuration is known?

**Scanning identifies how memory is organized. Training determines how to send and sample signals at the current frequency. Capacity calculation converts the chosen geometry to MiB.** These happen at different times.

In group 2, bit 0 of `TPR13=0x65` is set. The library trusts the supplied organization and skips `auto_scan_dram_config`. It still calls `mctl_core_init`. Knowing the channels, ranks, rows and columns cannot tell the PHY the best sampling point for every trace on this PCB.

Clear bit 0 to get `0x64` and the flow changes. To see why the code keeps entering controller initialization, the [scan experiment](evidence/lp5-scan.csv) uses the same group 2 inputs with two simulated address aliases and a first PMU reply of `0xff`. Aliasing means that two addresses the controller treats as distinct hit the same storage location. Simulating it exposes how the library tests which address bits work.

| Entry into `mctl_core_init` | PARA1 | PARA2 | TPR13 | What happens |
| ---: | --- | --- | --- | --- |
| 1 | `20b7` | `1001` | `61` | Try two ranks with temporary geometry at P0 only. Inject failure here. |
| 2 | `20b7` | `0001` | `61` | Clear bit 12 and retry P0 with one rank. |
| 3 | `b0eb` | `0001` | `60` | Begin capacity probing with the first temporary map. |
| 4 | `6118` | `0001` | `60` | Change the map and look for aliases again. |
| 5 | `b0e8` | `0001` | `6067` | Apply the result, restore multiple states and run P1, P2, P3 and P0. |

That explains five entries into `mctl_core_init` and eight into `G_execFW` during one boot. The first four attempts each run P0 once. Only the last runs all four states. Several temporary values replace the original `0xa10a` along the way.

The [two simulated aliases](../analysis/trace.py#L211-L221) are `0x1000` and `0x08000000` from the start of DRAM. Under those conditions the one-rank path computes 512 MiB. Let the two-rank attempt pass and the retry disappears, yielding 1024 MiB. With `TPR13=0x4064` the rank and width probe also disappears, leaving two geometry probes and one final initialization. These capacities identify branches in the model. They say nothing about the installed capacity of an A7A.

Keep the original `0x65` and inject that same `0xff` on the first round. This time the library fails immediately. No surrounding probe is waiting to try a different organization. A log that continues past a failed round makes much more sense once you establish whether it came from a probe or final initialization.

## How mctl_core_init brings up the hardware and opens the memory path

```c
int mctl_core_init(dram_para_t *p)
{
    mctl_sys_init(p);
    return mctl_channel_init(p);
}

/* Successful dual-channel LPDDR5 path */
int mctl_channel_init(dram_para_t *p)
{
    for (unsigned ch = 0; ch < 2; ++ch) {
        mctl_com_set_bus_config(p, ch);
        mctl_com_init(p, ch);
    }

    if (!mctl_phy_init(p))
        return 0;

    for (unsigned ch = 0; ch < 2; ++ch)
        mctl_com_set_channel_timing_after_phy(p, ch);
    mctl_dfi_init(p);
    mctl_com_set_controller_after_phy(p);
    if (p->dram_tpr13 & BIT(2))
        dfs_cfg(p);
    return 1;
}
```

### Why does Allwinner supply the clock setup?

A DDR controller can schedule a transfer. It has no way to discover the A733 PLL address, reset wiring or order in which bus gates need to open. This is one of the clearest places to see the SoC integration work.

`mctl_sys_init` starts with read-modify-write operations on bus gates, resets and clock selection. In `_ccm_set_pll_ddr_clk` the 24 MHz reference gives a multiplier field of `1800 / 24 - 1 = 74`, or `0x4a`. The [PLL trace](../analysis/lp5_mmio.csv#L24-L36) shows writes of `0x01004a00`, `0xc1004a00` and `0xe1004a00` at `0x02002020`. The code polls until it sees `0xf1004a00` with bit 28 set.

ARM code computed `0x4a` from the input frequency. The emulator supplied the lock bit on a read. This establishes how frequency selection works and that the library waits for lock. Counting polls here cannot tell us the physical lock time.

### Where is the controller initialization itself?

To find the equivalent of the IP vendor's CINIT sequence, follow `mctl_channel_init` into `mctl_com_init`. That unassuming name leads to controller mode, termination, address mapping and timing. The much larger `phyinit` functions below work on the PHY.

Match the [first channel's calls](../analysis/lp5_calls.csv#L15-L24) to its [register accesses](../analysis/lp5_mmio.csv#L76-L115) and the following sequence emerges.

| Function | What group 2 does | Purpose |
| --- | --- | --- |
| `mctl_com_set_bus_config` | Runs separately before this channel's `mctl_com_init` | Configure the channel bus |
| `mctl_com_set_controller_config` | Writes `0x03081008` to CH0 `MSTR0` | Set protocol, bus organization and active ranks |
| `mctl_com_set_controller_odt` | Writes `0x00000303` to `ODTMAP` | Coordinate termination for reads and writes across ranks |
| `mctl_com_set_controller_address_map` | Writes `ADDRMAP6, 5, 4, 3` and others, then `RFMMOD0` | Route physical address bits to row, column, bank, bank group and rank |
| `mctl_com_set_channel_timing` | Calls `auto_cal_timing` and helpers for refresh, row operations, turnaround, ZQ and DFI timing in each bank | Convert timing constraints to controller counts |

`ODTMAP` is easy to confuse with `dram_dx_odt`. The controller schedules termination across ranks during a transfer. The PHY selects the SoC pin termination strength. MR11 and other mode registers configure termination inside the DRAM. All three deal with ODT at different points in the signal path.

### Why can one register appear at eight addresses?

This trace has two channels with four timing banks each. Splitting the byte addresses into regions makes it easier to compare them with the [DDR54 address decoder](../references/ddr54.md#dwc-ddrctl-apb-adrdec).

```c
uintptr_t base = 0x0a100000 + ch * 0x400000;
uintptr_t common = base + 0x10000;
uintptr_t addrmap = base + 0x30000;
uintptr_t timing = base + freq * 0x100000;
```

CH0 `MSTR0` is at `0x0a110000` and CH1 `MSTR0` at `0x0a510000`. CH0 `ADDRMAP4` is at `0x0a130010`. In the timing region, `DFITMG0` at offset `0x580` appears at `0x0a100580` for CH0/F0, `0x0a400580` for CH0/F3 and `0x0a800580` for CH1/F3. Removing channel and frequency offsets reveals writes to the same kind of field.

A simpler example is `DRAMSET1TMG0` at offset zero. Here are the four writes in ARM execution order.

| Timing bank | CH0 address | 32-bit write | Low byte in cycles |
| --- | --- | --- | ---: |
| F3 | `0x0a400000` | `0x20020305` | 5 |
| F2 | `0x0a300000` | `0x20040609` | 9 |
| F1 | `0x0a200000` | `0x20060a0d` | 13 |
| F0 | `0x0a100000` | `0x20090f13` | 19 |

In the [related register definitions](../references/ddr54.md#memorymapxml) the low byte is `T_RAS_MIN`, the minimum time a row must stay active before precharge. The same time interval requires more cycles as the clock rises. The high byte stays at `0x20` throughout. Scaling an entire timing table in proportion to frequency would miss minimum cycle counts, time conversions, mode choices and fixed limits on individual fields.

F3 through F0 describe the order in which ARM prepares controller banks. P1, P2, P3, P0 describe the order in which the PHY runs training later. The two orders serve different purposes.

<a id="timing"></a>

### Where does the 19 in F0 come from? Can a FEX field change it?

Follow the [F0 calls](../analysis/lp5_calls.csv#L85-L93) back to two adjacent invocations of `auto_cal_timing`. At `mctl_com_set_channel_timing+0x45c` a `movs r0, #21` loads the first time value. At `+0x46e` comes `movs r0, #42`. Both calls take the same second argument from `r4`, here `0x1c2` or 450.

What makes 42 a time in nanoseconds? The helper multiplies the arguments, divides by 1000 and adds one if there is a remainder. At 450 cycles per microsecond this converts nanoseconds to the minimum whole number of cycles. The count clock here is 450 MHz, one quarter of 1800. Substituting the data rate of 3600 MT/s would introduce a factor-of-eight error.

```c
static unsigned auto_cal_timing(unsigned ns, unsigned mhz)
{
    unsigned product = ns * mhz;
    return product / 1000 + (product % 1000 != 0);
}

/* Adjacent LPDDR5 calls in mctl_com_set_channel_timing */
unsigned precharge = auto_cal_timing(21, mhz);
if (precharge < 2)
    precharge = 2;
unsigned ras_min = auto_cal_timing(42, mhz);
if (ras_min < 3)
    ras_min = 3;
unsigned rc = ras_min + precharge;
```

`42 × 450 / 1000 = 18.9` rounds up to 19, so `DRAMSET1TMG0` ends in `13` hex. The low byte of the next register, `DRAMSET1TMG1`, is `T_RC`. It limits how soon the same bank can be activated again. The row has to stay open long enough and then have time to precharge. At this frequency 21 ns takes 10 cycles. Together they give 29, or `0x1d`, which explains the adjacent write of `0x0004041d`. [Definitions of both registers](../analysis/bsp_boot0/ddrc_crosswalk.csv#L2-L3)

F3 makes the rounding order visible. Convert the combined `42 + 21 = 63` ns once at 100 MHz and you get 7 cycles. Round the two terms individually and you get 5 plus 3. The [actual write](../analysis/lp5_mmio.csv#L115-L116) is 8. Even with the correct time constants, rounding once can leave a reproduction one cycle short.

Is the numerical match coincidental? In the [second replay](tools/lp5_timing.py) I changed only the emulated CPU argument to `auto_cal_timing`. Clearing the Thumb bit of the return address and subtracting the four-byte call length identifies `mctl_com_set_channel_timing+0x470`. At that site the first four calls belong to CH0. I replaced 42 with 52 for those calls alone, leaving CH1 as the control. The FEX, library file, ARM instructions and clocks stayed identical.

| Bank | Count clock | CH0 tRAS before → after | CH0 tRC before → after | CH1 tRAS / tRC in both runs |
| --- | ---: | ---: | ---: | ---: |
| F3 | 100 MHz | 5 → 6 | 8 → 9 | 5 / 8 |
| F2 | 200 MHz | 9 → 11 | 14 → 16 | 9 / 14 |
| F1 | 300 MHz | 13 → 16 | 20 → 23 | 13 / 20 |
| F0 | 450 MHz | 19 → 24 | 29 → 34 | 19 / 29 |

The [raw register values](evidence/lp5-timing.csv) settle the question. **On this V0.601 path the instruction supplies 42, configuration supplies the frequency, and the code computes the two counts at runtime.** Seeing a register change with frequency does not imply a separate FEX field for 42. The value 52 was a marker used only in the experiment.

### Why turn off normal features during initialization?

The PHY needs control of the DRAM command and data lines. An independent controller power-up sequence, automatic refresh or an update at the wrong time could interfere. Compare the [DWC LPDDR sequence](../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) with the writes here.

- `PWRCTL` bit 11 prepares for software-requested self-refresh. The bit clears later during the handshake.
- The high two bits of `INITTMG0` are 3. The controller skips its own DRAM power-up sequence. The PHY still initializes and trains the device.
- `RFSHCTL0` bit 0 temporarily restricts automatic refresh. The high two bits of `DFIUPD0` restrict some DFI updates.
- Before releasing the PHY, `SWCTL`, `DFIMISC` and `SWSTAT` coordinate the DFI changes. Keeping only the final value of each register would lose the commit order.

The trace shows automatic refresh being restored. For `DFIUPD0` the direct ARM writes examined here do not show the same restoration as the reference CINIT. Adding that line to Allwinner's pseudocode solely because the reference contains it would go beyond the evidence.

## How mctl_phy_init hands each frequency state to the PHY

The names change abruptly inside `mctl_phy_init`. The earlier `mctl_com_*` calls give way to `ddrphy_phyinit_C_*`, `dwc_ddrphy_phyinit_D_*` and `lpddr5_phyinit_F_*`. The letters line up with the [Synopsys PHYInit stage sequence](../references/ddr54.md#dwc-ddrphy-phyinit-sequence).

The [V0.601 symbol table](../analysis/aw601_match.csv) puts `ddrphy_phyinit_C_initPhyConfigPsLoop` at 24764 bytes and `dwc_ddrphy_phyinit_I_loadPIEImagePsLoop` at 13936. Each dwarfs the 308-byte entry point. The first configures PHY registers for one state and the second loads its PIE sequences.

Here is the first round, P1. The stage names are original and the arguments simplified to show where control changes hands. The training chapter expands the [full loop](07-training.md).

```c
ddrphy_phyinit_C_initPhyConfig(p);
dwc_ddrphy_phyinit_D_loadIMEM(p);

unsigned ps = 1;
ddrphy_phyinit_C_initPhyConfigPsLoop(ps, p);
dwc_ddrphy_phyinit_E_setDfiClk(ps, p);
dwc_ddrphy_phyinit_F_loadDMEM(ps, p);
mctl_phy_set_address_remapping(p);
mctl_phy_set_data_remapping(p);

if (dwc_ddrphy_phyinit_G_execFW(ps) != 0x07)
    return 0;
dwc_ddrphy_phyinit_I_loadPIEImagePsLoop(ps, p);
```

**Why does C run twice?** The first pass sets up common state, with 45 halfword writes here. The `PsLoop` version configures one frequency at a time. P1 alone has 1566 writes to 1562 distinct addresses. A few addresses receive ordered writes that a final snapshot would hide. [Access counts by stage](../analysis/lp5_phy.csv#L2-L11)

**What do D and F copy?** D loads the program. The standalone `imem_lpddr5` array is 64160 bytes. The loader writes 32768 halfwords from `0x0a9a0000` through `0x0a9afffe`, covering the full 64 KiB IMEM. F supplies the current data in DMEM starting at `0x0a9b0000`. The next round can use the same program but needs new rate, MR and state inputs. That explains one program load and four training runs.

**Why are there two remapping calls after F?** The message can enable pin swapping, but the PHY needs the actual wiring. In the first round the address map takes 14 halfword writes and the data map 32. That matches two sets of seven CA lines and four groups of eight DQ lines. Before choosing a sampling phase the firmware needs to know which line it is measuring.

**Who trains at G?** ARM hands control to the PHY microcontroller. Compare the [vendor G stage](../references/ddr54.md#dwc-ddrphy-phyinit-g-execfw) and the [first mailbox transactions](../analysis/lp5_mmio.csv#L624-L636). ARM writes 1 to `0x0aaa0000`, then 9, 1, 0 to `0x0aaa0132` to reset and stall, release reset and let the core run. It polls `0x0aaa0008`, reads the message at `0x0aaa0064` and `0x0aaa0068` and acknowledges through `0x0aaa0062`. The replay supplies `0x07` for success. ARM writes 1 to `0x0aaa0132` to stall the microcontroller again.

Matching the order, loading method and start handshake makes a stronger case for PHYInit stage reuse than matching names alone. ARM sees only mailbox replies here. Counting the sampling points tested would require observing the ARC program itself.

After P1 succeeds, the host loads that state's PIE sequence. It repeats the loop for P2, P3 and P0, then loads common PIE data. **PIE sequences and the IMEM training program serve different purposes.** A snapshot of trained register values cannot reproduce the later operations the PHY needs those sequences to perform.

## Once the PMU reports success, why go back to the controller?

Imagine a read from one rank followed by a write to another. Change direction too soon and the data bus may still be carrying the read. Specifications and configuration give a starting interval. Once training measures the actual paths, the controller can account for some of the delay differences.

The [DWC CINIT LPDDR reference version](../references/ddr54.md#dwc-ddrctl-cinit-lpddr-sequences) examined here only logs and returns success in `dwc_ddrctl_cinit_apply_training`. That would miss a real step on A733. After [`mctl_phy_init` returns to `mctl_channel_init`](../analysis/lp5_calls.csv#L253-L261), Allwinner calls `mctl_com_set_channel_timing_after_phy` once each for CH0 and CH1. These calls appear for type 9 and are absent in the type 8 control run.

To test the effect, replace the simulated zero with `0x0404` only when that function reads one specific DMEM halfword. Leave everything else unchanged. Comparing the final writes to each field gives [nine differences](../analysis/feedback.csv).

| Injected DMEM halfword | Affected CH0/F0 fields | Counts before → after |
| --- | --- | --- |
| `+0x26` | `RANKTMG0.diff_rank_rd_gap` | 11 → 15 |
| `+0x28` | `rd2wr_dr`, `rd2wr`, `rd2wr_s` | 19 → 23, 17 → 21, 15 → 19 |
| `+0x2c` | `wr2rd_dr`, `wr2rd`, `wr2rd_s` | 34 → 38, 18 → 22, 13 → 17 |
| `+0x30` | `diff_rank_wr_gap`, `dfi_t_wrdata_delay` | 9 → 13, 7 → 11 |

In the last row only `0x0a9b0030` changed on input. On the controller side `0x0a100d04` moved from `0x0000090b` to `0x00000d0b` and `0x0a100584` from `0x00070303` to `0x000b0303`. A single feedback value can influence both a rank gap and DFI write-data delay. Equal bytes make the change easy to spot. They cannot establish a simple addition rule for arbitrary inputs.

This is a concrete reason to study Allwinner's controller code even with the IP initialization software available. The reference shows where feedback belongs. The A733 integration still has to locate the feedback, handle the channels, choose the fields and commit the changes. `mctl_com_set_channel_timing_after_phy` illustrates the gap. Similar sequences cannot tell us how many lines of reference C were reused.

## What is the final handshake waiting for?

`0x07` was the firmware's completion report to ARM. The controller and PHY still have to agree over DFI that normal operation can start. This CH0 excerpt follows the [observed transaction order](../analysis/lp5_mmio.csv). `write_reg`, `set_bits` and `wait_bit` stand for operations on that channel.

```c
write_reg(SWCTL, 0);
write_reg(DFIMISC, 0x00011015);
set_bits(DFIMISC, BIT(5));            /* 0x11015 -> 0x11035 */
write_reg(SWCTL, 1);
wait_bit(SWSTAT, 0, 1);
wait_bit(DFISTAT, 0, 1);

write_reg(SWCTL, 0);
clear_bits(DFIMISC, BIT(5));
clear_bits(PWRCTL, BIT(11));
wait_for_normal_mode();
clear_bits(DFIMISC, BIT(0));
write_reg(SWCTL, 1);
wait_bit(SWSTAT, 0, 1);

/* Subsequent operations in mctl_com_set_controller_after_phy */
write_reg(SWCTL, 0);
write_reg(RFSHCTL0, 0);
set_bits(DFIMISC, BIT(14));
write_reg(SWCTL, 1);
wait_bit(SWSTAT, 0, 1);
```

`SWSTAT` acknowledges a batch of controlled changes. `DFISTAT` reports DFI initialization status. `STAT` confirms normal controller operation. Collapsing all three into “wait for DDR ready” would hide where a hang occurred. Values such as `0x11015` belong to this sample. The actual code preserves other bits, so copying whole words to a different board can overwrite settings.

`dfs_cfg` then builds runtime frequency-switch commands in 16-byte slots from `0x0a021800` with data at `0x0a021d00`. Entry zero in the [command trace](../analysis/dfs.csv) involves `PWRCTL`. Later entries include status checks and other timing controls. Group 2 generates 75 commands and the single-state experiment generates zero. The 75 entries are commands prepared for later use. They do not represent 75 clock changes during boot.

## Where does the 8192 MiB result come from?

The outer function conditionally calls `save_phy_2d_training_result` to append 72 PHY codes and eight MR readbacks. Their [handoff to U-Boot](07-training.md#save) is separate from the capacity calculation. Now look at `DRAMC_get_dram_size`.

This C version keeps the bit extraction seen in the disassembly for normal encodings in these runs. The caller has already handled `PARA2[31]` set. `rank_code` contributes to an exponent. The values 0 and 1 correspond to one and two ranks in these samples.

```c
unsigned DRAMC_get_dram_size(const dram_para_t *p)
{
    unsigned a = p->dram_para1;
    unsigned b = p->dram_para2;
    unsigned t = p->dram_tpr13;
    unsigned col = a & 15;
    unsigned row = (a >> 4) & 255;
    unsigned ba  = (a >> 12) & 3;
    unsigned bg  = (a >> 14) & 3;
    unsigned rank_code = (b >> 12) & 15;

    unsigned shift = col + row + ba + bg + rank_code;
    shift -= ((b & 15) == 0 || (t & BIT(6))) ? 18 : 19;
    unsigned mib = 1u << shift;
    if (t & 0x70000)
        mib = mib * 3 / 4;
    return mib;
}
```

Decode `0xa10a` as 10 column, 16 row, two bank address and two bank group bits, for 30 in total. `0x1001` contributes rank code 1. `0x65` sets bit 6. The exponent becomes `30 + 1 - 18 = 13`, so the result is `1 << 13 = 8192` MiB.

Why subtract 18? Each channel here is 16 bits wide and contributes two bytes per address. The two channels supply four bytes together. Multiplying by four adds two to the exponent and converting to MiB subtracts 20. With the second channel disabled, subtract 19 and the capacity halves. The code tests the whole low nibble of `PARA2`. This example cannot define every unseen encoding.

[Single-variable comparisons](../analysis/cases.csv) distinguish the computed size from an explicit override.

| Change from group 2 | Return value | Explanation |
| --- | ---: | --- |
| Original table | 8192 MiB | Two channels and two ranks, calculated from geometry |
| Clear TPR13 bit 6 | 4096 MiB | Half the effective width in this layout |
| Set TPR13 bit 16 | 6144 MiB | Three-quarter capacity, requiring the corresponding address map |
| Set PARA2 to `0x90001001` | 4096 MiB | Bit 31 selects `0x1000` MiB directly and bypasses the geometry calculation |

In the normal group 2 run the library puts `8192 = 0x2000` in the upper half of PARA2 before returning. The input `0x00001001` becomes `0x20001001`. The table in RAM has changed without any edit to the FEX.

## How much memory did “DRAM simple test OK” actually test?

Both arguments to `dramc_simple_wr_test` happen to be 4096 here. The first is a capped size in MiB that sets the distance between the two windows. The second counts 32-bit words per window. The equivalent C looks like this.

```c
int dramc_simple_wr_test(unsigned mib, unsigned words)
{
    uintptr_t base = 0x40000000u;
    volatile uint32_t *lo = (volatile uint32_t *)base;
    volatile uint32_t *hi =
        (volatile uint32_t *)(base + ((mib >> 1) << 20));

    for (unsigned i = 0; i < words; ++i) {
        lo[i] = 0x01234567u + i;
        hi[i] = 0xfedcba98u + i;
    }
    for (unsigned i = 0; i < words; ++i) {
        if (hi[i] != 0xfedcba98u + i)
            return 1;
        if (lo[i] != 0x01234567u + i)
            return 1;
    }
    return 0;
}
```

The caller caps 8192 MiB at 4096, placing the second window at `0x40000000 + 2048 MiB = 0xc0000000`. Each 4096-word window covers 16 KiB, just 32 KiB in total. Writing different patterns and reading them back can detect obvious faults or aliasing between these regions. A fault at a higher address, a particular temperature or a frequency transition could escape the check.

In the [six LPDDR5 replays](tools/lp5_scan.py), `fixed_pmu_err` fails the first training round. `test_err` lets all four rounds succeed and flips a single bit on the final check's read of `0x40000000`. Compare the state the caller sees.

| Result returned to Boot0 | PMU rounds started | Save called | PARA2 on return |
| --- | ---: | --- | --- |
| Normal return of 8192 | 4 | Yes | `0x20001001` |
| Training failure, zero | 1 | No | `0x00001001` |
| Memory check failure, zero | 4 | Yes | `0x20001001` |

Finding a populated size and training results in SRAM is insufficient to prove a successful boot. In the last row the data is present, but the zero return stops Boot0 before U-Boot can write it to storage. This is why [saving results and reusing them across boots](07-training.md) are separate events.

[Contents](README.md) · [All 32 LPDDR5 parameters](04-fex.md)
