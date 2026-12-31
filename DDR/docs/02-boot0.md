# 02 How Radxa Boot0 reaches libdram

[English contents](README.md) · [简体中文](zh-CN/02-boot0.md)

The DDR call in [nboot/main/boot0_main.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73-L85) looks straightforward.

```c
sunxi_bootparam_load();
#ifdef FPGA_PLATFORM
    dram_size = sunxi_fpga_dram_init((void *)sunxi_bootparam_get_dram_buf());
#else
    dram_size = init_DRAM(0, (void *)sunxi_bootparam_get_dram_buf());
#endif
```

Two details in the A733 board files make it puzzling. Why does a production board still have `FPGA_PLATFORM` enabled in the public configuration? And after disabling it, why is `init_DRAM` only a handful of instructions long and guaranteed to return zero?

Both observations are accurate. The surprising part is the assumption that the adjacent `spl-pub` tree built the Boot0 we are examining. **Radxa's standard AW2501 SD target for the A7A uses a prebuilt Allwinner Boot0.** We have to check which branch the public sources select and which function the shipped image executes separately.

## Work back from the files installed on the card

[Radxa's installer](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/setup/u-boot_setup-allwinner-a733.sh#L21-L28) puts `boot0_sdcard.bin`, `boot0_ufs.bin` and `boot_package.fex` at separate locations. With its 512-byte sectors, SD Boot0 starts at sector 256, or byte `0x20000` in the disk image. `boot_package.fex` starts at sector 24576. Rebuilding the later package that carries U-Boot can leave the earlier Boot0 code untouched.

Follow `all` in the [top-level Makefile](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/Makefile#L5) through [`build` in Makefile.extra](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/Makefile.extra#L29) and the [product list](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L14) to the [radxa-cubie-a7a target](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L275-L284). Look closely at the full paths. Once the variables are expanded, three similar names appear.

| File | Where it comes from |
| --- | --- |
| `device-a733/bin/boot0_sdcard_sun60iw2p1.bin` | Allwinner's prebuilt template already in the tree |
| `spl-pub/nboot/boot0_sdcard_sun60iw2p1.bin` | Output of a separate build of the public nboot code |
| `out/radxa-cubie-a7a/boot0_sdcard.bin` | A7A product output consumed by the installer |

Which of the first two supplies the third? These three lines from the [build rule](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L101-L107) settle it.

```makefile
out/radxa-cubie-a7a/boot0_sdcard.bin: device-a733/configs/cubie_a7a/sys_config.bin
	cp device-a733/bin/boot0_sdcard_sun60iw2p1.bin $@
	tools/pack/pctools/linux/mod_update/update_boot0 $@ $< SDMMC_CARD
```

`$@` names the `out/…/boot0_sdcard.bin` target and `$<` names its first prerequisite, `sys_config.bin`. The earlier [script rule](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L79-L86) converts the [A7A sys_config.fex](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex) into binary parameters. `cp` copies the existing Boot0 to the output directory. `update_boot0` patches the copy with the board parameters and `update_chip` runs afterward. This is where the code and board data come together.

Then why does a search find `make -C spl-pub`? [Line 164](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L164-L170) starts a separate target that builds the second file in the table. Another promising reference to [LICHEE_DRAMLIB_PATH](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L178-L188) belongs to the ARISC build that produces `scp.bin`. It says little about how the ARM Boot0 acquired `spl_libdram/libdram`. Radxa also recorded the switch to prebuilt Allwinner Boot0 in its [2018.07-3 changelog](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/debian/changelog#L122-L128).

On this build path a new print in `boot0_main.c` will never reach the SD image just by repackaging it. Changes to a group in `sys_config.fex` do reach the packaging tool. Whether that group wins at boot is a separate question.

There is a useful independent check. In both [R6 CLI and KDE disk images](https://github.com/radxa-build/radxa-a733/releases/tag/rsdk-r6), the `eGON.BT0` header at `0x20000` gives a length of 245760 bytes. The two extracted blocks match each other. Against the standard SD template only 399 bytes in the header differ. The initialization code agrees. Whole-file hashes would flag the patched header and obscure that distinction. R9 changed the boot block and DDR implementation, as the [power comparison](09-power.md#evidence) shows.

## Which part of startup can nboot source explain?

External DRAM is still unavailable for normal use when Boot0 starts. Boot0 initializes the board using on-chip resources, then hands over a prepared buffer. This C outline preserves the order of the DDR-related calls in [boot0_main.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L48-L113), omitting key input, UART and debug branches.

```c
if (sunxi_board_init())
    goto _BOOT_ERROR;

sunxi_bootparam_load();
void *buf = (void *)sunxi_bootparam_get_dram_buf();
#ifdef FPGA_PLATFORM
dram_size = sunxi_fpga_dram_init(buf);
#else
dram_size = init_DRAM(0, buf);
#endif
if (dram_size == 0)
    goto _BOOT_ERROR;
if (BT0_head.dram_size > 0)
    dram_size = BT0_head.dram_size;

mmu_enable(dram_size);
malloc_init(CONFIG_HEAP_BASE, CONFIG_HEAP_SIZE);
if (sunxi_board_late_init() || load_package())
    goto _BOOT_ERROR;
/* Only now can the loader extract U-Boot and the other images. */
```

Two details matter. By the time `init_DRAM` receives a pointer the parameters have already been selected. The return value is a capacity in MiB. Even if the header specifies a capacity, the return value must pass the nonzero check first. A function that always returns zero can never reach the U-Boot loader.

## Why does the public function with the same name look so different?

The preprocessor chooses a call. The linker finds its implementation. The A733 [common.mk](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/common.mk#L44) sets `CFG_FPGA_PLATFORM=y`, and [sun60iw2p1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/configs/sun60iw2p1.h#L11) defines `FPGA_PLATFORM` directly. Both matter. The lack of generated configuration files in the source tree tells us only that the previous build products are absent. It says little about what Allwinner configured internally.

[dram_v1.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/arch/dram_v1.h#L67) only declares `init_DRAM`. The MMC target selects its board object with this line from [nboot/Makefile](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/Makefile#L61-L68).

```makefile
A-LIBS-$(CFG_SUNXI_SDMMC) := $(TOPDIR)/board/$(CP_BOARD)/lib$(PLATFORM)_sdcard.a
```

Substitution gives [board/a733/libsun60iw2p1_sdcard.a](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/libsun60iw2p1_sdcard.a). Despite its `.a` suffix the file header identifies a relocatable ARM ELF, and `readelf -Ws` exposes its symbols directly. The [symbol dump](../analysis/bsp_boot0/entry_evidence.txt) shows two plausible entries, a 24-byte `sunxi_fpga_dram_init` and an 18-byte `init_DRAM`.

Two temporary builds used the same `boot0_main.c`. With the public configuration, `main` calls `sunxi_fpga_dram_init`. Removing both FPGA definitions switches the call to `init_DRAM`. The preprocessor change worked. Now look at the complete callee in that second link. The addresses below belong only to that build.

```asm
00045fb4 <init_DRAM>:
45fb4: push  {r3, lr}
45fb6: mov   r0, r1
45fb8: bl    45f64 <mctl_sys_init>
45fbc: movs  r0, #0
45fbe: bl    45e44 <chan_init>
45fc2: movs  r0, #0
45fc4: pop   {r3, pc}
```

It is easy to conflate the two `movs r0, #0` instructions. The first supplies argument zero to `chan_init(0)`. The second executes after `chan_init` returns and immediately before the function exits. Whatever the helper returned, its caller will see zero.

```c
int init_DRAM(int type, void *buf)
{
    mctl_sys_init(buf);
    chan_init(0);
    return 0;
}
```

The function does touch hardware. Even if both calls complete, `main` prints `init dram fail` and jumps to `_BOOT_ERROR`. The header's size override never runs. Changing the FEX capacity or frequency cannot change that final instruction.

### Could the link simply be missing a library?

The same source release offers a comparison. Both the [A527 MMC board object](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a527/libsun55iw3p1_sdcard.a) and [its standalone libdram](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun55iw3p1/spl_libdram/libdram) contain a 340-byte `init_DRAM`. All 22 relocations match in position, type and target. The remaining bytes also match, and `main` in a temporary link actually calls that implementation. A board object can already contain DDR code, leaving no need for a separate `libdram` on the link line.

The public A733 SD, NAND, FES and SBOOT board objects all contain the short 18-byte entry. [Standalone V0.601](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram) has a 308-byte entry. Linking them together first produced duplicate definitions of `init_DRAM` and `mctl_sys_init`. Making just those two board symbols weak in an experimental copy let the standalone object take precedence and exposed three more problems.

| Temporary link result | What the finished Boot0 shows |
| --- | --- |
| Unresolved `set_ddr_voltage_ext` | All 11 static calls from `dram_vol_set` target `0x165dc` in the SD image. One PRO3 LPDDR5 boot takes just three of them. |
| Unresolved `sunxi_smc_en_with_glitch_workaround` | `mctl_sys_init + 0x5a` calls `0x1fa8`. Here the entire implementation is `bx lr`, an immediate return. The name alone overstates what happens in this image. |
| `boot0 image has exceeded its limit` | The [public configuration](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/board/a733/common.mk#L9-L10) allocates `0x10000` bytes at `0x44000`. The [linker script](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/arch/arm/cpu/armv7/boot0.lds#L35) checks the `0x54000` limit. Including BSS, the experimental map placed `_end` at `0x7d28c`. |

That combination exceeds the configured layout. The 64 KiB limit applies to this build. It tells us nothing about total physical SRAM on the A733. Likewise, finding complete code in a finished image cannot establish that the public tree contains everything used to produce it.

## Which group does the parameter pointer actually reference?

The [Boot0 header](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/private_boot0.h#L46) holds one base group and 15 extended groups of 32 words each. A separate 2048-byte [Bootparam](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/boot_param.h#L28-L44) reserves 512 bytes for `ddr_info`. [boot0_head.c](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_head.c#L56-L90) initializes the base area to zero and supplies the `DRAM.ext` marker. This describes the layout before packaging. The weak public getter simply returns the base address. The selection, validation and copy operations below come from the [standard SD template](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin) and a [selection replay](../analysis/bsp_boot0/parameter_source.csv).

First separate the arrays. Checking `offsetof` and `sizeof` under the relevant configuration in [private_boot0.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/private_boot0.h#L46-L92), [spare_head.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/spare_head.h#L141-L155) and [boot_param.h](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/include/boot_param.h#L28-L44) gives these offsets.

| Base | Contents | Offset |
| --- | --- | --- |
| `BT0_head` | Default 32 words, which a selected group can replace | `+0x38` |
| `BT0_head` | Extended header version, `DRAM.ext` marker, mode, ADC channel and GPIO configuration | `+0x340`, `+0x348`, `+0x350`, `+0x351`, `+0x354` |
| `BT0_head` | Extended array, with group 1 at index 0 | `+0x374`, stride `0x80` |
| `Bootparam` | Separate DDR area beginning with the same 32 basic words | `+0x400`, length `0x200` |

The extended header has its own conditional definition. `CFG_DRAM_SELECT_VERSION_2_0` selects `dram_para[32][32]`. This A733 configuration takes the other branch, `dram_para[15][32]`. With the base group that gives 16 groups. This explains why references to 33 groups in some FEX comments do not fit the template.

### Where does the first selection happen?

The [A7A selection settings](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex#L100-L115) specify `select_mode=3`, `gpadc_channel=1`, PH16 and PH17. Boot0 has yet to talk to DRAM. A resistor divider gives it a clue about the fitted part. The 608 mV used below is an ADC input, separate from the DRAM VDDQ supply.

The public `boot0_main.c` just calls `sunxi_board_init()`. In the template, `0x17058` branches to `0x1fac`, where `0x2008` calls `0x42e8`. Mode 3 compares the ADC reading with midpoints between adjacent reference levels to find a bin. It then looks for the first valid GPIO and reads its level. Finally `adds.w r4, r7, r4, lsl #3` adds that level shifted left by three to the ADC bin.

A FEX comment mentions two I/Os. The header says one I/O plus GPADC. Which applies? The [selection experiment](../analysis/bsp_boot0/parameter_source.csv#L2-L5) fixes the ADC at 608 mV while varying the two simulated pins.

| PH16 | PH17 | Group selected in header | Parameters with an empty cache |
| ---: | ---: | ---: | --- |
| 0 | 0 | 2 | 1800 MHz, type 9 |
| 0 | 1 | 2 | 1800 MHz, type 9 |
| 1 | 0 | 10 | 1800 MHz, type 8 |
| 1 | 1 | 10 | 1800 MHz, type 8 |

Toggling PH17 alone has no effect. Toggling PH16 shifts the group by exactly eight. The mode 3 loop found PH16 first and had no reason to read PH17. This conclusion applies to this GPIO list and this implementation.

Compare [page 6 of the A7A v1.10 schematic](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=6) with the FEX comments. With PH16 low, 163, 382, 608 and 811 mV map to groups 0, 1, 2 and 3 for the CXMT 4, 6, 8 and 12 GB configurations. 1800 mV maps to group 7. With PH16 high, 608 mV selects group 10, intended for the A7Z. A shared file can therefore carry settings for another protocol while the A7A itself uses LPDDR5.

### How can Boot0 select group 2 but give the library group 1?

So far Boot0 has only made its first choice. Group 2 is at `BT0_head + 0x374 + (2 - 1) × 0x80`, or `+0x3f4`. Boot0 copies its 128 bytes to `BT0_head + 0x38`. Inspect that location on return from board initialization and you really will see group 2. The call at `0x170ba` then loads a separate Bootparam. The one at `0x170be` gets the final pointer. In simplified C the sequence looks like this.

```c
unsigned group = adc_bin(adc) + 8 * first_valid_gpio_level();
if (group > 0 && group < 16)
    memcpy(head.base, head.extra[group - 1], 128);

if (!load_and_validate_bootparam(&bp)) {
    memcpy(bp.ddr_info, head.base, 128);
    request_bootparam_update(&bp);
}
unsigned mib = init_DRAM(0, bp.ddr_info);
```

The header's base table is at `0x47000 + 0x38 = 0x47038`. The DDR area in the separate parameter block is at `0x82ca8 + 0x400 = 0x830a8`. The latter pointer goes to `init_DRAM`. Two starts can supply the same pointer with contents from different groups.

At `0x2ab4` the code subtracts eight from the storage layout's reference sector and reads four consecutive 512-byte sectors. It checks the `bootpara` magic, compares `boot0_checksum` with the value at `+0x0c` in the current Boot0 header, verifies the entire block checksum and compares four chip ID words. This reconstruction omits storage setup and logging.

```c
for (unsigned i = 0; i < 4; ++i)
    read_sector(base_sector - 8 + i, (uint8_t *)bp + 512 * i);

bool valid = magic_ok(bp) &&
             bp->header.boot0_checksum == current_boot0_checksum &&
             checksum_ok(bp, 2048) &&
             same_chip_id((uint8_t *)bp + 0x600);

if (!valid) {
    memset(bp, 0, 2048);
    memcpy(bp->ddr_info, head_base_para, 128);
    bp->header.transfer_flag |= 1;
    memcpy(bp->header.magic, "bootpara", 8);
    bp->header.boot0_checksum = current_boot0_checksum;
    copy_chip_id((uint8_t *)bp + 0x600);
}
```

There is no corresponding copy of the selected group when validation succeeds. Group 2 replaced the header table, but `init_DRAM` reads a different buffer. A serial log saying `select dram para2` alone cannot identify the final input.

The [last four cases](../analysis/bsp_boot0/parameter_source.csv#L7-L10) deliberately disagree. The ADC and GPIO always pick group 2 while the simulated storage holds group 1. On a valid load `0x47038` still contains group 2, yet `0x830a8` contains group 1. The clock entering the library changes from 1800 to 2400. Changing only the Boot0 checksum identifier, only the chip ID or only the block checksum makes all three runs fall back to group 2.

There is an important qualification if you have just edited a FEX. The experiment deliberately gave the older group identifiers that pass the current checks. If repackaging changes the Boot0 header checksum, the old `boot0_checksum` fails and Boot0 rejects the saved block. Old data on the card can take precedence only when the identifiers and integrity checks still agree.

[verify_bsp.py](../analysis/bsp_boot0/verify_bsp.py#L156-L245) supplies ADC, GPIO, sector data and chip ID, then executes the image routines at `0x42e8`, `0x2ab4` and `0x2aa8`. The ARM instructions decide the group and fallback. This test uses a synthetic reference sector to isolate selection. The [two-boot experiment](07-training.md#reuse) separately verifies the default A7A sector numbers.

The public board object does contain a named `sunxi_dram_handle` that handles `DRAM.ext` and copies 128 bytes. Its `sunxi_board_init` never calls it and neither temporary link retained it. The weak `sunxi_bootparam_load` simply returns zero and the weak `sunxi_bootparam_get_dram_buf` returns `BT0_head + 0x38`. Relying on those weak implementations would hide the entire cache path in the prebuilt image.

## Proving that the call really is init_DRAM(0, buf)

Seven consecutive instructions at the [standard SD call site](../analysis/bsp_boot0/entry_evidence.txt#L16-L26) bring the pieces together.

```asm
170ba: bl    0x2ab4
170be: bl    0x2aa8
170c2: mov   r1, r0
170c4: movs  r0, #0
170c6: bl    0x2bdc
170ca: mov   r5, r0
170cc: cbnz  r0, 0x170d2
```

At file offset `0x170c2` the returned pointer moves into `r1`. The next instruction clears `r0` and `bl` at `0x170c6` targets `0x2bdc`. That destination uniquely matches the [308-byte V0.601 entry](../analysis/aw601_match.csv). We can now tie the source call `init_DRAM(0, buf)` to the actual code in the packaged image.

In the full R6 disk image the boot block has a `0x20000` prefix. In a debugger Boot0 has already loaded at `0x47000`. The same instructions therefore have three useful coordinates.

| Location | Boot0 file | R6 disk image | Loaded instruction address |
| --- | --- | --- | --- |
| `bl init_DRAM` | `0x170c6` | `0x370c6` | `0x5e0c6` |
| First instruction of `init_DRAM` | `0x2bdc` | `0x22bdc` | `0x49bdc` |

Inspect `r1` at the call to find the buffer in use. On return at `0x170ca`, `r0` holds the size in MiB. `mov r5, r0` saves it and `cbnz` tests the original value. Between those two observations the entire [controller setup, training, size calculation and memory check](03-init.md) has run.

Later, [update_uboot_info](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L148-L169) supplies the size and first 32 words to the U-Boot header. With Bootparam support it also hands over the full block. On failure the public [`_BOOT_ERROR` path](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L140-L147) cleans up and jumps to FEL. The address space for the loader, loading the package and handing memory information to U-Boot all depend on this early check.

[Matching the function in the raw image](01-context.md) · [Inside init_DRAM](03-init.md) · [Contents](README.md)
