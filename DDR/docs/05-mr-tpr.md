# 05 Why can an MR or TPR edit leave the training input unchanged?

[English contents](README.md) · [简体中文](zh-CN/05-mr-tpr.md)

PRO3 sets `dram_mr2` to zero. Change it to 8 and the message still contains `0x88` just before training. Change it to 1 and you see `0x89`. Break at `lpddr5_phyinit_F_loadDMEM` and the parameter itself has already changed. To find the writer, go back to the function that computes controller timing.

## Which MR bits does the library force?

MR1 and MR2 sit 36 and 40 bytes into the PRO3 buffer. These instructions come from `mctl_com_set_channel_timing`. The numbers on the left are offsets in the function. `r5` points to the buffer.

```asm
5c6   ldr    r3, [r5, #36]
5c8   orr.w  r3, r3, #128
5cc   str    r3, [r5, #36]
5ce   ldr    r3, [r5, #40]
5d0   orr.w  r3, r3, #136
5d4   str    r3, [r5, #40]
```

Decimal 136 is `0x88`. The `orr` sets bits 7 and 3 regardless of their previous state. Both `0 | 0x88` and `8 | 0x88` yield the same result, while `1 | 0x88` retains bit 0. The [write trace](evidence/pro3-parameters.csv) shows `+0x5d4` repeatedly. With two channels and four timing banks, each store runs eight times. The first sets the bits. Repeating the same OR seven times leaves them set.

In F, `+0x178` reads a halfword from the modified buffer. At `+0x17a` it is ORed with itself shifted left by eight. `+0x17e` keeps the low 16 bits and two halfword stores fill message bytes `+0x5e…+0x61`. For `0x89` the intermediate result is `0x8989`. The four bytes are all `89`. That is how one MR2 word produces four message slots.

The following C shows ordinary single-byte MR inputs. `p` points to Boot0's parameter copy and `msg` represents one round's message. Keeping them separate shows which changes persist in the buffer and which last for one message.

```c
/* mctl_com_set_channel_timing modifies the input words in place. */
p->dram_mr1 |= 0x80;
p->dram_mr2 |= 0x88;

/* lpddr5_phyinit_F_loadDMEM builds this round's message later. */
for (unsigned i = 0; i < 4; ++i) {
    msg->mr1[i]  = p->dram_mr1;
    msg->mr2[i]  = p->dram_mr2;
    msg->mr3[i]  = p->dram_mr3;
    msg->mr11[i] = p->dram_mr11;
    msg->mr12[i] = p->dram_mr12;
    msg->mr13[i] = p->dram_mr13;
    msg->mr16[i] = p->dram_mr16;
    msg->mr17[i] = p->dram_mr17 | ((i & 1) ? 0x28 : 0);
    msg->mr22[i] = p->dram_mr22;
}
```

| MRs | What can change | What constrains it |
| --- | --- | --- |
| MR0, 4, 5, 6 | The FEX slots are unread on this path | Filling in a vendor or temperature value cannot change the device's information. |
| MR1, 2 | The lower three bits of the MR1 WL code and the CK selection. MR2 `[6:4]` and `[2:0]`. | OR masks `80` and `88`. MR1 bits 2–0 describe read-only capabilities. The 256 possible MR2 inputs produce 64 message values. |
| MR3, 11, 12, 13, 22 | Drive, bank organization, DBI, termination, CA Vref, supply mode and link ECC codes reach the message. | Controller timings may stay unchanged. The device must support the requested mode. |
| MR14, 15 | Write receiver references can start with a shared MR14 value or distinct saved values. | No independent `dram_mr15`. Three flags influence P0. |
| MR16 | Initial FSP and training mode | Save commands always use `05` and `04`, even with input `42`. |
| MR17 | Slots 1 and 3 preserve the input. Other bits remain adjustable in slots 2 and 4. | Slots 2 and 4 force bits 3 and 5. `06` becomes `06 2e 06 2e`. Input `2e` makes all four equal. |
| MR10, 18, 19, 20, 28 | No separate fields in this table | The tested LPDDR5 message uses `54, 1c, 10, 02, 04` respectively. Changing the VDDQ request did not recompute MR19. |

The [message bytes](evidence/dmem.csv) show what the library sends to DMEM. “Can change” means a software output changes. For instance, PHY setup also checks `MR17[5]` when `MR11[6:4]` is nonzero. Changing MR17 from `06` to `86` changes the message even though an x16 device ignores that byte-mode bit. In another control, changing MR2 on PERF1 left the final controller snapshot identical under the same simulated training feedback.

There is a packing detail. The actual instructions read a halfword and merge shifted copies. The loop assumes normal eight-bit inputs. The higher byte cannot independently address another device. Changing MR3 from `0x0006` to `0x0106` turns `06 06 06 06` into `06 07 06 07` because adjacent bytes overlap in the OR.

<a id="mr14"></a>

## Why can MR14 affect just the first three rounds?

Leave PRO3 MR14 at `0x34` and put eight markers, `58 59 5a 5b 5c 5d 5e 5f`, in the extension. The eight bytes before launch now reveal their source. The [five message tests](evidence/training-mr14.csv) give these conditions.

```c
bool saved = (p->dram_tpr1 & BIT(31)) != 0;
bool fresh = (p->dram_tpr10 & BIT(29)) != 0;

if (fresh || (saved && pstate != 0)) {
    memset(msg->mr14, p->dram_mr14, 4);
    memset(msg->mr15, p->dram_mr14, 4);
} else if (saved) {
    const uint8_t *ext = (const uint8_t *)p + 0xc8;
    memcpy(msg->mr14, ext, 4);
    memcpy(msg->mr15, (p->dram_tpr10 & BIT(31)) ? ext : ext + 4, 4);
}
/* With both flags clear, this section skips filling MR14 and MR15. */
```

| TPR1[31] | TPR10[29] | P1, P2, P3 | P0 | Save again on success |
| ---: | ---: | --- | --- | --- |
| 0 | 1 | Table | Table | Yes |
| 0 | 0 | Skip | Skip | No |
| 1 | 1 | Table | Table | No |
| 1 | 0 | Table | Extension | No |

In the last row, `TPR10[31]=0` delivers all eight distinct markers at P0. Setting it gives `58 59 5a 5b 58 59 5a 5b`. A single-state run with only P0 can skip reading MR14 altogether here. In the second row the message contains zeros because this code skipped the fill. That tells us nothing about the physical reference voltage.

Imagine changing MR14 from `0x1d` to `0x20` for a new part and confirming that the edited buffer reaches `init_DRAM`. On a fresh boot the first row delivers `0x20` four times. Restore the saved flags and data, and the last row delivers `0x20` for the first three rounds but the old eight bytes at the target state P0. There is an earlier possibility too. [Boot0 selection](02-boot0.md) may already have substituted an entire saved block before the new FEX value had a chance to participate.

<a id="tpr10"></a>

## Why does TPR10 change from 0x325f0000 to 0x125f0000?

The step selection and save policy occupy independent parts of one word. The library starts by extracting the steps.

```c
uint16_t seq = (p->dram_tpr10 >> 16) & 0x1fff;
if (seq == 0) {
    seq = 0x031f;
    p->dram_tpr10 |= (uint32_t)seq << 16;
}
msg->sequence_ctrl = seq;
```

Both `0x325f0000` and `0x125f0000` yield `0x125f`. The difference is bit 29. The first start uses fresh inputs and permits saving. After saving, the library clears bit 29 if bit 30 is zero. With `0x725f0000` bit 30 is set and the word stays `0x725f0000`. The next boot can keep using table values even if saved data is available.

Clearing the steps has a side effect. The default goes to DMEM and back into the parameter buffer. To separate the two writes, leave PRO3 TPR1 at zero and vary only TPR10. A dash means that the indicated instruction did not store anything.

| Input TPR10 | F write at `+0xfa` | SequenceCtrl in each round | Post-save `init_DRAM+0xc2` write | On return |
| --- | --- | --- | --- | --- |
| `325f0000` | — | `125f` | `125f0000` | `125f0000` |
| `20000000` | `231f0000` | `031f` | `031f0000` | `031f0000` |
| `00000000` | `031f0000` | `031f` | — | `031f0000` |
| `60000000` | `631f0000` | `031f` | — | `631f0000` |

Compare the middle two rows. They finish with exactly the same word. In the second row F supplies `031f` while preserving the save permission in bit 29. Later rounds find the default already present. After saving, the entry function clears bit 29. The third row starts without that permission. F fills the default once and the MR14/15 fill is skipped too. A final `031f0000` alone cannot tell us whether the save ran. [Individual writes and samples at all four PMU entries](evidence/pro3-parameters.csv)

PMU success was simulated here. That establishes the ARM decisions about input and saving. Whether `031f` can train a particular board at the target frequency requires actual PMU results.

A selection of `0x121f` changes the requested steps. Zero falls back to `0x031f` and training still runs. Bit 31 has a separate effect. Changing only PRO3 `0x325f0000` to `0xb25f0000` takes message `+0x1c` from 0 to `0x0f` and CH0/F0 `DFITMG0` from `0x032f0217` to `0x03330217`. It also affects MR15 copying above. The evidence does not justify naming this bit after any single mode.

<a id="freq"></a>

## How do TPR2 and TPR13 choose the rounds and rates?

`TPR13[2]` enables multiple states. TPR2 supplies their divisors. Compute the clock and then the rate carried in the message.

```c
unsigned mhz = p->dram_clk;
if (p->dram_tpr13 & BIT(2)) {
    unsigned code = (p->dram_tpr2 >> (8 * pstate)) & 0x1f;
    mhz = 4 * p->dram_clk / (code + 1);
}
unsigned rate_mts = (mhz < 800) ? 1600 : 2 * mhz;
```

PRO3 has `dram_clk=2400` and `TPR2=0x170b0703`. In execution order P1, P2, P3 and P0 run at 1200, 800, 400 and 2400 MHz. The [message rate](../analysis/dmem_deltas.csv) has a 1600 MT/s floor, so the middle rounds report the same rate. Set TPR13 to `0x61` and only P0 runs regardless of TPR2.

| TPR13 bit | Observed effect |
| --- | --- |
| 0 | Set to skip organization probing, clear for automatic scanning. Final initialization runs either way. |
| 5 | `0x61 → 0x41` had no visible effect on the outputs checked. Purpose unknown. |
| 6 | Affects CH1 width and rank mask. In the single-state test `0x61 → 0x21` cleared both and reduced 4096 to 2048 MiB. Some CH1 accesses remained. |
| 14, 15 | When scanning, bit 14 skips rank and width probing but keeps the size probe. With bit 15 clear, a successful scan sets the bits in `0x6003` and then restores the multi-state selection. |
| 18–16 | A nonzero value can select three-quarter capacity in the normal calculation. Setting 16, 17 or 18 alone on PRO3 gave 6144 MiB each time. CH0 ADDRMAP1 received `0x3f16`, no observed write and `0x3f18` respectively. Equal capacity can hide different maps. |

## Which other TPR values change during training?

**TPR6** seeds a set of PHY registers. `0x3514` supplies `0x35` to [156 addresses](evidence/tpr6.csv). The save function reads only 72 of them. On reuse those locations first get the common value and then their individual saved codes. TPR6 stays intact. MR12 supplies initial CA Vref, but no separate readback slot was found. Participation in training alone cannot establish persistence.

**TPR0 and TPR3** select voltages and regulator channels before training. TPR3 also selects DQ mapping. With `0x3200 → 0x13200` all three voltage requests stay unchanged while 26 mapping registers change at P0. The observed code distinguishes mapping value 1 from the other values. It gives no basis for claiming 16 maps. [Voltage and routing details](09-power.md)

**TPR11, TPR12 and TPR14** went unread in these LPDDR5 samples. Training searches for a sampling point within an existing signal window. It depends on the protocol, routing, voltage and address organization. It cannot repair a wrong pin map or restore a rail to its schematic voltage.

## Why leave some of this outside FEX?

Take MR2. A latency code can change in the table, but the DRAM command, the cycle when the controller expects data and the PHY sampling time must agree. Changing just the message could leave the controller sampling the wrong cycle. The PERF1 comparison illustrates why a changed message alone cannot establish that the other settings followed it.

MR16 shows another reason. The table can supply the initial state. During saving the program needs to issue `05` and `04` in order to read results under a particular state. One fixed `dram_mr16` input cannot express both operations. TPR6 makes another tradeoff. A board setting seeds many receivers and training can refine each individually.

These examples explain why board choices and program logic coexist. The code gives no direct account of whether Allwinner intended to prevent customer mistakes. MR2 still passes some potentially incompatible combinations through. Forcing bits provides only limited protection against an invalid configuration.

[All 32 words](04-fex.md) · [Community tables](06-community.md) · [Saving and reuse](07-training.md) · [Contents](README.md)
