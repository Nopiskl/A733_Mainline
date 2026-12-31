# 09 From dram_tpr0 and dram_tpr3 to the DDR power rails on PRO3 and A7A

[English contents](README.md) · [简体中文](zh-CN/09-power.md)

The PRO3 schematic labels VDD2L as 0.9 V. The standard SD Boot0 requests 1.08 V on ELDO1. The driver's selector represents 1.075 V. Why three numbers? **The first 180 mV difference already exists when libdram chooses a voltage. The PMIC step size accounts for the final 5 mV.**

If `dram_tpr3=0x3800` controls a voltage, could changing it to `0x3200` bring ELDO1 back to 0.9 V? We can follow the change through the code and the schematic to see exactly which rail it reaches.

## Start with four PRO3 parameters

The [main PRO3 profile](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex#L118-L150) and [A7A group 2](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192) share these four inputs.

```ini
dram_type = 9
dram_mr13 = 0x00
dram_tpr0 = 0x4040
dram_tpr3 = 0x3800
```

Follow the call at `0x170c6` in the standard SD Boot0 into `init_DRAM`. At file offset `0x2c44` another `bl` targets `0x4618`. This matches [dram_vol_set](../analysis/aw601_branches.csv) in the ELF. The offsets below are relative to that function's entry.

| Function offset | What the instructions do | Connection to the parameter table |
| --- | --- | --- |
| `+0x02…0x0a` | Load the word at `r0+4`, compare it with 8 and 9 and jump to `+0x90` for 9 | On entry `r0` points to the parameters. The second word is `dram_type`. Follow `+0x90` for LPDDR5. |
| `+0x90…0x9e` | Load the word at `+0x64`, extract eight bits with `ubfx …,#8,#8` and multiply by 10. Substitute 500 for a zero result. | `0x64 / 4 = 25` identifies TPR3. Hex `0x38` is decimal 56, so the third request is 560 mV. |
| `+0x9a` and `+0xaa` | Load another word from `+0x58` and retain only `0x10000` | `0x58 / 4 = 22` identifies TPR0. The mask selects bit 16. |
| `+0xa2` and `+0xae` | Test TPR3 against `0x100000` and branch on the zero flag | Bit 20 chooses the regulator group. The intervening `and.w` extracting TPR0 leaves the condition flags intact. |
| `+0xe6`, `+0x108` and `+0x116` | Check TPR0 again on the standard path. This branch loads 1080 into `r1` twice. | One bit controls the first two requests. Flipping it changes both to 1200. |

The constants alone cannot identify the regulators. Follow `r0` back to the string addresses loaded from the literal pool. In ELF section `.rodata.str1.1`, offsets `+0x6b`, `+0x65` and `+0x71` point to `dcdc7`, `eldo1` and `dcdc6`. The millivolt value goes in `r1`. A 1 in `r2` requests enable. The alternate branch also uses `dcdc8` at `+0x5f` and `eldo2` at `+0x77`. Combining these names with the [call-site relocations](../analysis/aw601_refs.csv) ties each number to a specific PMIC output.

## Why does the code seem to have only two power branches?

For `type=9` we can merge the shared tails of several branches into three sequential calls. This C reconstruction keeps the voltage calculation and return convention.

```c
unsigned dram_vol_set_lp5(const dram_para_t *p)
{
    bool alternate = (p->dram_tpr3 & BIT(20)) != 0;
    unsigned pair_mv = (p->dram_tpr0 & BIT(16)) ? 1200 : 1080;
    unsigned io_mv = ((p->dram_tpr3 >> 8) & 0xff) * 10;
    if (io_mv == 0)
        io_mv = 500;

    int rc = set_ddr_voltage_ext(alternate ? "dcdc8" : "dcdc7", pair_mv, 1);
    rc += set_ddr_voltage_ext(alternate ? "eldo2" : "eldo1", pair_mv, 1);
    rc += set_ddr_voltage_ext(alternate ? "eldo1" : "dcdc6", io_mv, 1);
    return rc == 0 ? io_mv : 0;
}
```

The number two comes up at three distinct points in that code.

**Two protocol branches at entry.** Types 8 and 9 use different power logic. Type 8 reads the low byte of TPR3 and checks bit 21. LPDDR5 enters elsewhere, extracts the second byte and handles an additional output. Decoding `0x3800` with the type 8 layout would look in the wrong byte.

**Two regulator groups for LPDDR5.** The single bit `TPR3[20]` selects DCDC7, ELDO1, DCDC6 when clear and DCDC8, ELDO2, ELDO1 when set. Even ELDO1 moves to a different position. Software chooses a preset group. PCB routing and fitted links determine where its outputs go. The PRO3 and A7A schematics agree with the first group. The code alone cannot identify a board using the second.

**Two independent voltages for three calls.** The first two outputs share `pair_mv` and the third uses `io_mv`. TPR0 can change the pair together but provides no way to request 900 mV for ELDO1 alone. Two groups allow different board connections, and fixed levels reduce what the table needs to describe. The public code leaves open why V0.601 puts two core rails with different nominal voltages on one setting.

## Where do these outputs go on the schematic?

Follow the power sheet of PRO3 `A733_PRO3_AXP318_LPDDR5_32X1` to UD1B on sheet 9 of 22 dated 2024-09-27. Compare the [A7A v1.10 power sheet](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4) with the [DRAM sheet](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=5). The following paths use the LPDDR5 assembly options.

| PMIC output | Net and fitted links | Load | Schematic nominal |
| --- | --- | --- | ---: |
| DCDC7 | `VCC-DRAM`. RP20 to VDDQ is unpopulated. | DRAM VDD2H and SoC VCC-DRAM | 1050 mV |
| ELDO1 | Through RP198 to `VCC09-VDD2L` | DRAM VDD2L | 900 mV |
| DCDC6 | Directly to `VCC-DRAML` and through RP15 to `VCC-VDDQ` | SoC DDR I/O and DRAM VDDQ | 500 mV |
| CLDO1 | `VDD18-LPDDR` | DRAM VDD1 | 1800 mV |
| CLDO3 | `VDD18-DRAM` | SoC DDR 1.8 V supply | 1800 mV |

PRO3 marks RP198 and RP15 as 0.01 Ω. A7A marks them as 0 Ω. These are low-resistance links. RP198 cannot regulate 1075 mV down to 900 mV. **Despite the L in both names, VCC-DRAML and VCC09-VDD2L are separate nets.**

Why are the last two outputs absent from `dram_vol_set`? The [A733 hardware guide's power sequence and DRAM table 2-1](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram) place the SoC's `VDD18-DRAM` in STEP1 and the DRAM's `VDD18-LPDDR` in STEP3. Reset is released after those supplies stabilize. Boot0 then controls the remaining DDR supplies. That accounts for five outputs in the schematic and three calls here. A required sequence alone cannot tell us the measured rise times.

## From a 1080 mV request to the selector code

The standalone ELF treats `set_ddr_voltage_ext` as external. Stopping there gives us the request. To see the lookup and rounding, continue through the standard SD image. Enter the voltage interface at file offset `0x165dc`, follow the regulator lookup near `0x16610` and intercept low-level reads and writes at `0x3f2a / 0x3f3e`. The [SD replay](tools/power.py) supplies the driver's internal probe result 14, models PMIC transactions at address `0x36` and leaves the image's voltage arithmetic intact. We can then compare the results with the [AXP8191 driver table](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117).

### How do we connect the string `eldo1` to register `0x3a`?

Searching the raw image for `eldo1` finds two kinds of data. One string is the argument from `dram_vol_set`. The other sits among records such as `dcdc1` and `dcdc2`. Step forward from `0x165dc` to check whether the driver uses that second location as a table.

The first test at `0x165e0` compares the value at runtime address `0x83ac0` with 14. Equality takes the path through `0x167ec` to `0x16610`. Otherwise the routine returns −1. The 14 is an internal dispatch value. The actual bus address is `0x36`. The replay supplies a recognized device, so the trace describes behavior after a successful probe.

At `0x16622` the code puts decimal 108 into `r9`. The next `mla r4, r9, r5, sl` multiplies and adds. Register `r5` starts at zero and `sl` points to `0x81d48`. Each failed name comparison advances to the next entry, up to 36 comparisons. In C the address calculation looks like this.

```c
for (unsigned i = 0; i < 36; ++i) {
    uint8_t *entry = (uint8_t *)0x81d48 + i * 0x6c;
    const char *name = (const char *)entry;
    if (strncmp(requested_name, name, strlen(name)) == 0)
        return entry;
}
return NULL;
```

This excerpt isolates the lookup. The real function continues configuring a matching entry. Subtract the load base `0x47000` from runtime address `0x81d48` to locate the table in the file. ELDO1 has zero-based index 31, so it starts at `0x3ad48 + 31 × 0x6c = 0x3ba5c`. The subsequent loads tell us how to read these three records from the standard SD image. Voltages are decimal mV.

| Record fields | DCDC7 at `0x3afd0` | ELDO1 at `0x3ba5c` | DCDC6 at `0x3af64` |
| --- | --- | --- | --- |
| `+0x10` and `+0x14` minimum and maximum | 500 to 1840 | 500 to 1500 | 500 to 2760 |
| `+0x18` and `+0x1c` selector register and mask | `18 / 7f` | `3a / 3f` | `17 / 7f` |
| `+0x20` and `+0x24` enable register and bit | `10` bit 6 | `22` bit 6 | `10` bit 5 |
| `+0x2c`, `+0x30` and `+0x34` first range base, limit and step | 500, 1200, 10 | 500, 1500, 25 | 500, 1200, 10 |

These limits describe what the driver can encode. The DRAM has its own operating limits. Both DCDC outputs have additional ranges above the first one, so extrapolating the formula below to the maximum would give incorrect codes.

For ELDO1, `0x16662` fetches `0x3a` from entry offset `+0x18`. At the read call at `0x16666`, `r0=0x36`, `r1=0x3a` and `r2` points to a stack byte for the old value. The code calls division at `0x166bc` and the write routine at `0x166e6`. Now `r2` holds the data to write. A second read/write pair at `0x16726` and `0x16750` handles enable. This explains why one `set_ddr_voltage_ext` call produces two reads and two writes on the bus.

For the voltage ranges used here, the selector update reduces to this read-modify-write. The driver handles enable separately.

```c
unsigned encode_range(unsigned mv, unsigned step_mv,
                      unsigned old_value, unsigned mask)
{
    unsigned code = (mv - 500) / step_mv;
    return (old_value & ~mask) | (code & mask);
}
```

| Output | Request | Voltage register and mask | Step in this range | Selector | Encoded setting |
| --- | ---: | --- | ---: | --- | ---: |
| DCDC7 | 1080 mV | `0x18`, `0x7f` | 10 mV | `0x3a` | 1080 mV |
| ELDO1 | 1080 mV | `0x3a`, `0x3f` | 25 mV | `0x17` | **1075 mV** |
| DCDC6 | 560 mV | `0x17`, `0x7f` | 10 mV | `0x06` | 560 mV |

The [33 regulator calls and register writes](evidence/lp5-voltage.csv) include the enable operations. With simulated registers initially zero, DCDC7 writes `0x40` to `0x10`. ELDO1 writes `0x40` to `0x22`. DCDC6 then changes `0x10` from `0x40` to `0x60`, preserving the DCDC7 enable bit. DCDC6 can therefore remain enabled with a voltage selector of zero. A real board may start with different register contents.

One coincidence makes bus traces easy to misread. `0x3a` is the **data** for DCDC7 and the **register number** for the following ELDO1 transaction. Likewise `0x17` is first ELDO1 data and then the DCDC6 register number. Read the register and data columns of the [trace](evidence/lp5-voltage.csv) side by side and the three writes are `[18] ← 3a`, `[3a] ← 17` and `[17] ← 06`.

Other bits share each register. Change the old values in the model from `0x00` to `0xff` and the three data bytes become `ba, d7, 86`. For example, `d7 & 3f = 17`, so the ELDO1 setting is unchanged. This also checks that the mask updates just the low six bits.

Integer division gives `(1080 - 500) / 25 = 23`. Decoding it gives `500 + 23 × 25 = 1075`. Changing only the request shows that 1074 maps to 1050, that 1075, 1080 and 1099 all map to 1075, and that 1100 maps to 1100. The driver can represent 900 exactly with `0x10`. **Quantization accounts for 5 mV. The remaining 175 mV gap from the schematic follows from the shared request upstream.**

The PRO3 schematic title says AXP318. The guide discusses AXP318W. The [PRO3 BSP device tree](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/uboot-board.dts#L375-L400) describes `axp8191` at `0x36`. The encoding above follows the driver in this Boot0. The names alone cannot establish the PMIC marking or silicon revision on every board.

### What happens to the same 560 mV request on the other regulator group?

Change TPR3 to `0x103800` in the emulator only. Bit 20 is now set and the second byte is still `0x38`. The calls request 1080 mV from DCDC8, 1080 mV from ELDO2 and 560 mV from ELDO1. Registers `0x19, 0x3b, 0x3a` receive selectors `0x3a, 0x17, 0x02`. The third request now reaches ELDO1 with a 25 mV step, giving `500 + 2 × 25 = 550 mV`. After a regulator group change, follow the nets on the relevant board again. This alternate group was a branch test only. The PRO3 and A7A schematics use the first group.

## Which edits actually change the outputs?

Both [A7A group 2](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L192) and [group 7](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L262) supply `0x3800` to V0.601 in R6. We compared `0x3800` with `0x3200` in both. The table also includes the PRO3 bit changes and zero-input fallback. All requests are in mV.

| TPR0 | TPR3 | DCDC7 / ELDO1 request | DCDC6 request | Reason |
| --- | --- | --- | ---: | --- |
| `0x4040` | `0x3800` | 1080 / 1080 | 560 | Original configuration |
| `0` | `0x3800` | 1080 / 1080 | 560 | Only bits 6 and 14 were cleared. Bit 16 remains zero. |
| `0x14040` | `0x3800` | 1200 / 1200 | 560 | Offline control with only bit 16 flipped |
| `0x4040` | `0x3200` | 1080 / 1080 | 500 | `0x32` is decimal 50. DCDC6 selector `0x00` leaves the output enabled. |
| `0x4040` | `0` | 1080 / 1080 | 500 | Third output uses its default |

### How changing TPR3 affects the A7A rails

Assume Boot0 selects group 2 and that this group actually reaches the library. `0x3800 >> 8` gives `0x38`, or 56 times 10 for 560 mV. With `0x3200` the extracted value is decimal 50 for 500 mV. Bit 20 stays clear, the outputs remain DCDC7, ELDO1 and DCDC6, and TPR0 stays the same. The driver changes the DCDC6 selector from `(560 - 500) / 10 = 6` to `(500 - 500) / 10 = 0`. Bit 5 of register `0x10` stays enabled. Follow DCDC6 to RP15. One side supplies SoC DRAML and the other supplies DRAM VDDQ. The separate ELDO1 path through RP198 never crosses DCDC6. The third request drops 60 mV and the VDD2L discrepancy remains 175 mV.

The [Rayson candidate profile](../work/RS1G32LO5D2FDB-31BT.fex) uses `0x3200` to request the 0.5 V VDDQ operating point in the [device datasheet](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf#page=4). That also affects SoC DRAML and leaves ELDO1 alone. In both profiles all four pre-training messages matched byte for byte before and after the edit. A physical voltage change can still affect signal margin. TPR3 also selects data mapping in `[19:16]` and a complete regulator group in bit 20. Treating the entire word as a voltage would lose those settings.

<a id="evidence"></a>

## Why might TPR0 appear to do nothing?

Run the same PRO3 profile from `init_DRAM` entry to return in two different templates. Watch the four TPR0 bytes and flip one bit per run. The standard image reads the word once and only bit 16 changes the requests. The dedicated image never reads it. None of the 32 changes affects its first two outputs. The difference comes from the implementations.

| Code executed | DCDC7 request → setting | ELDO1 request → setting | DCDC6 request → setting |
| --- | ---: | ---: | ---: |
| PRO3 main, [standard SD V0.601](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin) | 1080 → 1080 | 1080 → 1075 | 560 → 560 |
| PRO3 main, [dedicated LPDDR5-V0.12](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1_lpddr5.bin) | 1050 → 1050 | 900 → 900 | 560 → 560 |
| A7A group 2, [R6](https://github.com/radxa-build/radxa-a733/releases/tag/rsdk-r6) V0.601 | 1080 → 1080 | 1080 → 1075 | 560 → 560 |
| A7A group 2, [R9](https://github.com/radxa-build/radxa-a733/releases/tag/rsdk-r9) V0.6036 | 1120 → 1120 | 1120 → 1100 | 560 → 560 |

The R6 boot block came from `0x20000` in the decompressed image. Only 399 header bytes differ from the standard template. A [public A7A R6 serial log](https://github.com/radxa-build/radxa-a733/issues/23) also shows group 2, type 9 and V0.601. The parameter file includes groups for the A7Z, which explains why another protocol appears in the same file. The R9 sample uses `ddr.bin` embedded in SPL. That version also reads `TPR0[27:20]`. The `0x70` in `0x07004040` produces 1120 mV there. That formula does not apply to V0.601.

## Is VDD2L misconfigured? How could the board still boot?

The discrepancy deserves investigation. Two firmware images with the same inputs produce different settings, demonstrating that the driver can encode 1050 and 900 mV separately. The PRO3 and A7A group 2 messages both contain `MR13=0x00` and `MR19=0x10` before training. Under the mode definitions in JESD209-5C tables 89 and 103 and section 7.7.1.1.1, MR13[7] selects dual supply here. The low MR19 bits indicate the high-speed core operating point and 0.5 V I/O. Changing only the MR13 input to `0x80` changes the message while the voltage requests stay the same.

If operation mainly uses VDD2H, early training and the short memory check may leave some VDD2L states untested. That is one possible explanation. We have no evidence that the DRAM actively regulates 1075 mV down to 900 mV internally, and the code cannot establish an engineering mistake. As an example, [Rayson Rev. 1.1](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) specifies 870 to 970 mV for independent VDD2L under its dual-supply conditions. If those conditions apply and the pin actually measures 1075 mV, it exceeds that maximum by 105 mV. The A7A needs to be assessed against the fitted part and operating mode.

The [community Linux regulator report](https://forum.radxa.com/t/cubie-a7a-v1-10-which-lpddr5-part-is-used-and-why-is-eldo1-vdd2l-at-1-075-v/31924) is consistent with the encoded setting. Establishing the physical operating point still requires waveforms on the DRAM side of RP198, VDD2H and VDDQ during the same boot, together with MR13 and MR19 write commands during training, frequency changes and OS takeover. MR13 is write-only, so an ordinary MRR cannot recover that history.

[Contents](README.md) · [Disassembly and replay setup](01-context.md) · [All 32 parameters](04-fex.md)
