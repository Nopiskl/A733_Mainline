# 01 Finding libdram in an A733 Boot0 image

[English contents](README.md) · [简体中文](zh-CN/01-context.md)

Open `boot0_sdcard_sun60iw2p1.bin` and you can find DRAM log strings and long stretches of register writes. Where does Boot0 choose a parameter set? Where does memory initialization start? At what point does the PHY take over training? The raw bytes give few clues about those boundaries.

Allwinner distributed both a finished Boot0 and a separate `libdram` object for the A733. The image tells us which instructions the board can reach. The object gives names to the functions those instructions came from. We can start with one recognizable call and follow it across both files.

Take this line from nboot.

```c
dram_size = init_DRAM(0, (void *)sunxi_bootparam_get_dram_buf());
```

**Which `init_DRAM` does this call reach?** Several implementations in the SDK have the same name and arguments. One returns a memory size. Another always returns zero. We can answer different parts of the question by disassembling the object, checking the linked image and replaying the code.

## What each source tells us

| Source | What we can check |
| --- | --- |
| [Radxa packaging rules](https://github.com/radxa-pkg/u-boot-aw2501/blob/8c9fcff14d8014a01e3973f50e016ee4ff5cbbae/.github/local/Makefile.local#L101-L107), [standard SD Boot0](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/bin/boot0_sdcard_sun60iw2p1.bin), [public nboot](https://gitlab.com/tina5.0_aiot/lichee/brandy-2.0/spl-pub/-/blob/8f30b7df85315222dd28b6e2ff4dbfa6d7dbabe8/nboot/main/boot0_main.c#L73-L85) | Which image ships, where DDR initialization runs and how it receives its arguments |
| [sun60iw2p1 libdram](https://gitlab.com/tina5.0_aiot/lichee/dramlib/-/blob/35e84c835b26f8d933e50299869657365e996363/sun60iw2p1/spl_libdram/libdram), [A7A](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/cubie_a7a/sys_config.fex), [PRO3](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/pro3/sys_config.fex), [PERF1](https://github.com/radxa/allwinner-device/blob/6d911d1582dcccdb5a4c38be8d3c1ee851019795/configs/perf1/sys_config.fex) | V0.601 symbols, embedded training images and the original inputs for each board |
| [Bootparam layout](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/include/boot_param.h#L29), [BSP U-Boot writeback](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/sprite/sunxi_boot_param.c#L42-L111), [PMIC driver](https://github.com/radxa/u-boot/blob/4c7078cfdf7f014b89a38a1d5cb1f17dc9314489/drivers/sunxi_power/pmu_axp8191.c#L55-L117) | Work done outside Boot0, memory layouts and voltage encodings |
| [DDR54 registers, CINIT and PHY initialization](../references/ddr54.md), [Synopsys on firmware training](https://www.synopsys.com/articles/firmware-based-training-ddr-ip.html) | Controller offsets, PHY initialization stages and the division of work between host and firmware |
| [Allwinner A733 hardware guide](https://docs.allwinnertech.com/docs/soc/a733-aiot-linux/hardware-development/schematic-design-guide/#dram), [A7A v1.10 schematic](https://dl.radxa.com/cubie/a7a/docs/hw/radxa_cubie_a7a_v1.10_schematic.pdf#page=4), PRO3 AXP318 power sheet and LPDDR5 sheet 9, [Rayson datasheet](https://szrayson.com/static/upload/file/20240719/1721368816772915.pdf) | How register and message values relate to nets, pins and device behavior |
| [V881 parameter guide](https://docs.allwinnertech.com/docs/soc/v881-tina-linux/hardware/dram/ddr-param), [community A733 host driver](https://github.com/InfernoEmbedded/u-boot/blob/32a54a0203d7ce45338cd9d76602633a5b3eec5b/arch/arm/mach-sunxi/dram_sun60i_a733.c), [community PMU](https://github.com/InfernoEmbedded/u-boot/blob/57c2d3202c9d476c8f70ed2820b7d8d576b97651/arch/arm/mach-sunxi/pmu/pmu_train.c) | Names and algorithms to compare against. A733 instructions and controlled changes to the inputs establish whether a particular bit matters here. |

The [revision list](../references/sources.csv) pins each source tree to a commit. The [input manifest](../references/inputs.csv) gives file sizes and SHA-256 digests. The standard SD template here is 245760 bytes with digest prefix `4181b7eb`. The 222188-byte V0.601 ELF starts with digest prefix `d05bc328`. Even voltage constants change in the dedicated LPDDR5 image. Its offsets need to be established independently.

## Setting up the analysis

I split the experiment in two. First I matched function names, addresses and calls without running any firmware. That alone can establish whether a function made it into Boot0. To find out which bit of `dram_tpr0` changes the ELDO1 request, I then ran the relevant code in an emulator and watched where its inputs went.

The original setup used Python 3.12.8 and Arm GNU Toolchain 13.3.1. Of the [pinned Python packages](../analysis/requirements.txt), pyelftools reads symbols and relocations from the ELF, Capstone decodes linked Thumb instructions and Unicorn executes ARM code. The GNU tools supply `readelf` and `objdump` and later link the object with a few replacements for external functions.

These PowerShell commands start in `DDR/`, the directory containing `analysis`, `docs` and `references`. `$lib` and `$sd` select the standalone object and standard SD image from the same AW2501 release. All offsets below refer to these two inputs.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r analysis/requirements.txt
arm-none-eabi-gcc -print-libgcc-file-name
& $py -B docs/tools/fetch.py history
& $py -B docs/tools/fetch.py handoff

$root = (Resolve-Path ".inputs/bsp/u-boot-aw2501").Path
$lib = "$root/dramlib/sun60iw2p1/spl_libdram/libdram"
$sd = "$root/device-a733/bin/boot0_sdcard_sun60iw2p1.bin"
arm-none-eabi-readelf -h -Ws -r $lib
arm-none-eabi-objdump -dr -j .text.init_DRAM $lib
arm-none-eabi-objdump -D -b binary -m arm -M force-thumb --start-address=0x170ba --stop-address=0x170d0 $sd
```

[fetch.py](tools/fetch.py) places the pinned inputs under `.inputs` and checks their sizes and hashes. `history` supplies the 12 files for static matching and parameter replay. `handoff` adds the BSP U-Boot and community PMU sources used later. Add `--check` to verify existing inputs offline. Two releases can give entirely different code the same `boot0_sdcard_sun60iw2p1.bin` filename.

## Why do four functions all have address 1?

These rows from `readelf -Ws` show the symbol value, size, section index and name.

```console
 Num:    Value  Size Type    Bind   Vis      Ndx Name
 318: 00000001    18 FUNC    GLOBAL DEFAULT   60 mctl_core_init
 352: 00000001   324 FUNC    GLOBAL DEFAULT   10 dram_vol_set
 360: 00000001   424 FUNC    GLOBAL DEFAULT   56 mctl_channel_init
 381: 00000001   308 FUNC    GLOBAL DEFAULT   68 init_DRAM
```

All four values look identical. The `Ndx` column puts them in four different sections. `readelf -h` identifies a relocatable object. The linker has yet to assign final addresses. The compiler placed many functions in individual `.text.function_name` sections, so each can start at byte zero in its own section.

The low bit marks a Thumb function symbol. For `init_DRAM`, follow `st_shndx=68` to `.text.init_DRAM`, clear the flag with `st_value & ~1` and take `st_size=308` bytes starting at section offset zero. That gives us the code and its local constants. Treating 1 as an offset into the whole file would land in the ELF header.

The flag matters again when we execute the code. We use even addresses to extract and match bytes and to report instruction locations. We set bit 0 when passing a Thumb entry point to `emu_start`. That accounts for an apparent one-byte discrepancy between the two views.

## Why does searching for the full 308 bytes fail?

Here is a call in the middle of the function as shown by `objdump -dr -j .text.init_DRAM`.

```asm
8a:  4620        mov   r0, r4
8c:  f7ff fffe   bl    0 <init_DRAM>
     8c: R_ARM_THM_CALL  mctl_core_init
90:  b948        cbnz  r0, a6 <init_DRAM+0xa6>
```

At first glance `bl 0 <init_DRAM>` looks recursive. The next line tells the linker to resolve the instruction at `0x8c` to `mctl_core_init`. The branch distance is still unknown. This is why the `-r` in the disassembly command matters.

Compare the same three instructions in the linked SD image.

```powershell
arm-none-eabi-objdump -D -b binary -m arm -M force-thumb --start-address=0x2c66 --stop-address=0x2c70 $sd
```

```asm
2c66:  4620        mov   r0, r4
2c68:  f00d fee0   bl    0x10a2c
2c6c:  b948        cbnz  r0, 0x2c82
```

The surrounding `4620` and `b948` are intact, but the four bytes between them changed. The conditional branch stays inside the same function, so its distance stayed constant. The call crosses functions and needed the final layout. Some absolute addresses in literal pools also change during linking.

**We did not know where `0x2c66` was when we started.** To find it, [`objects` and `find` in verify.py](../analysis/verify.py#L29-L65) build a pattern from the function body. For each `r_offset` in `.rel.text.init_DRAM`, subtract the function's starting offset in that section. Each `R_ARM_ABS32`, `R_ARM_THM_CALL` or `R_ARM_THM_JUMP24` relocation in this object covers four bytes. Skip those bytes temporarily. Everything else, including comparisons, shifts, masks and immediate operands, must match byte for byte.

This C equivalent tests one candidate. `image` points at the candidate start and `rel` contains offsets relative to the function. Moving the candidate along the image finds all possible matches.

```c
bool same_function(const uint8_t *elf, const uint8_t *image, size_t n,
                   const unsigned *rel, size_t nr)
{
    bool skip[n];
    memset(skip, 0, sizeof skip);
    for (size_t i = 0; i < nr; ++i)
        for (unsigned j = 0; j < 4 && rel[i] + j < n; ++j)
            skip[rel[i] + j] = true;
    for (size_t i = 0; i < n; ++i)
        if (!skip[i] && elf[i] != image[i])
            return false;
    return true;
}
```

Of the 308 bytes in `init_DRAM`, 76 are subject to relocation. The remaining 232 match just once in the standard SD image, at **file offset** `0x2bdc`. The image loads at `0x47000`, so the instruction address is `0x49bdc`. An ELF section offset, a Boot0 file offset and a runtime address each have a different origin.

There is a catch. The bytes we skipped include the calls. A version that calls a different function could still match. A second pass uses Capstone in Thumb mode to decode `BL` and `B.W` and checks each destination against the independently matched callee.

| Caller | SD instruction offset | Decoded target | ELF function matched at target |
| --- | --- | --- | --- |
| `init_DRAM + 0x68` | `0x2c44` | `0x4618` | `dram_vol_set` |
| `init_DRAM + 0x8c` | `0x2c68` | `0x10a2c` | `mctl_core_init` |
| `mctl_core_init + 0x0e` | `0x10a3a` | `0x10754` | `mctl_channel_init` |
| `mctl_channel_init + 0x116` | `0x1086a` | `0xe840` | `mctl_phy_init` |
| `mctl_phy_init + 0x50` | `0xe890` | `0x8338` | `dwc_ddrphy_phyinit_G_execFW` |

In this SD template, 46 of 52 functions have unique matches, all 12 firmware data arrays can be located, and 214 independently checkable branch targets agree. The [function matches](../analysis/aw601_match.csv) and [decoded branches](../analysis/aw601_branches.csv) preserve both passes. A short byte sequence with several matches needs more evidence before we can give it a name.

### If two places match, which one actually runs?

Consider `mctl_core_init`. Two four-byte branches leave only ten of its 18 bytes to compare. The SD template has a single match at `0x10a2c`. The [UFS template](../analysis/bsp_boot0/entry_evidence.txt) has two, at `0x10a44` and `0x167be`. That accounts for one fewer unique function in the UFS results.

Work down from a known caller. In UFS, `init_DRAM` starts at `0x2bf0`. Add the same `0x8c` and decode the call at `0x2c7c`. It goes to `0x10a44`, which resolves the ambiguity on this path. Other call sites would be needed to explain the second match.

Back in the SD image, this is the entire function at `0x10a2c`.

```asm
10a2c:  push    {r4, lr}
10a2e:  mov     r4, r0
10a30:  bl      0x108fc
10a34:  mov     r0, r4
10a36:  ldmia.w sp!, {r4, lr}
10a3a:  b.w     0x10754
```

`r4` preserves the parameter pointer across `mctl_sys_init`. By the time the final `b.w` runs, the caller's return address has already been restored. When `mctl_channel_init` finishes it returns straight to the caller of `mctl_core_init`. In C the tail call looks like this.

```c
mctl_sys_init(p);
return mctl_channel_init(p);
```

Looking only for `bl` would miss the branch containing the controller and PHY setup. That is why the script decodes both `bl` and `b.w`. The figure of 214 counts distinct checkable branch sites. One instruction inside a loop counts once even if it executes four times.

## How do we tell whether a particular input bit matters?

We now know which functions `init_DRAM` calls. An instruction such as `ldr r3, [r0, #0x58]` establishes that the code fetched a 32-bit word. Which bits survive, and where do they end up after several calls? Running the code is easier than working through every conditional branch by hand.

### Why link libdram separately when we already have Boot0?

The group selector we care about lives in Boot0, so the selection experiment has to run the image. Inside `libdram` we can isolate the original ARM code from storage, serial output and other board services. This makes it much easier to repeat a run with exactly one input changed.

[compile_arm](../analysis/trace.py#L95-L129) creates a small `external.c` in a temporary directory. Its `memcpy` and `memset` actually copy and fill memory. Printing and delays can return immediately. This is all the voltage interface needs for the first experiment.

```c
int set_ddr_voltage_ext(const char *name, int mv, int flag)
{
    return 0;
}
```

Why is returning zero enough? We want **the caller and its arguments**. Before the first instruction executes, the hook can read the regulator name through `r0`, the millivolt request from `r1` and the enable argument from `r2`. Returning zero lets the caller continue along its success path. We can now report `eldo1 1080 mV`. To find the selector `0x17`, a [separate replay](tools/power.py) executes the real driver in the SD image and intercepts the PMIC bus reads and writes instead.

The linker places the original Thumb code, resolves calls and pulls arithmetic helpers from `libgcc`. This is the step [compile_arm](../analysis/trace.py) runs in the temporary directory. The script creates `external.c` there, so running this line alone in the repository root would leave that input missing. The commands at the end of the chapter run the complete experiment.

```powershell
arm-none-eabi-gcc -mthumb -mcpu=cortex-a7 -mfloat-abi=soft -Os -nostdlib -ffreestanding -fno-short-enums "-Wl,-z,noexecstack,-e,init_DRAM,-Ttext=0x100000,-Tdata=0x200000" external.c $lib -lgcc -o host.elf
```

Here `-mcpu=cortex-a7` specifies a compilation target for the 32-bit Thumb experiment. It tells us nothing about the model of the A733 application cores. The emulator places code at `0x100000` and data at `0x200000` for convenience. Boot0 itself loads at `0x47000`.

### Recreating the call in Unicorn

Start with `init_DRAM(0, buf)`. Load the ELF's loadable segments, put the chosen 32 little-endian words at `0x300000` and leave writable space after them for extended results. The [run method](../analysis/trace.py#L276-L290) sets up the following state.

| Register | Initial value | Why |
| --- | --- | --- |
| `r0` | 0 | Boot0 explicitly supplies zero as the first argument |
| `r1` | `0x300000` | Emulated `buf`. A read at `p+0x58` lands at `0x300058` |
| `sp` | `0x37fff0` | Stack for calls and local variables |
| `lr` | `0x380001` | Synthetic return address. Stop at `0x380000` |
| `pc` | Relinked `init_DRAM` entry | Enter in Thumb mode and read the returned size in MiB from `r0` |

Left alone, the code enables the PLL and polls forever. A memory-backed status bit never sets itself. Returning 1 on every read would break other loops. Some wait for a bit to clear and others expect the status to reflect the request just written.

The [I/O callback](../analysis/trace.py#L222-L274) checks both the address and the function accessing it. It sets bit 28 on a read of `0x02002020` only in `_ccm_set_pll_ddr_clk` with lock detection enabled. A read of `SWSTAT` reflects the adjacent `SWCTL` request. During `G_execFW` the model supplies mailbox transitions and a reply of `0x07` for success or `0xff` for failure. The original ARM instructions still decide how to poll, branch and return early.

**An injected value tells us how the software handles that value.** Supplying success lets us study how the library adjusts the controller afterward. The experiment never runs the vendor firmware that would find a physical sampling point.

### Reading the trace without getting lost

In the A7A group 2 trace, `after_mmio_seq` in `lp5_calls.csv` counts peripheral accesses before each function entry. The `seq` column of `lp5_mmio.csv` uses the same counter. This gives us a way to join the two views.

The first four accesses are read-modify-write pairs in `init_DRAM` at `0x03000160` and `0x03000168`. In the [call trace](../analysis/lp5_calls.csv#L4-L14), `dram_vol_set` and all three `set_ddr_voltage_ext` calls still show 4. They ran, but the replacement voltage interface produced no peripheral accesses. By [access 5](../analysis/lp5_mmio.csv#L2-L9) execution has reached `mctl_sys_init`.

Gaps of tens of thousands between `seq` values are normal. For bulk writes such as IMEM loading the script [groups PHY accesses by function, frequency state and width](../analysis/lp5_phy.csv), while preserving individual mailbox and feedback transactions. To get back to an instruction, use `function` and `fn_offset` in the corresponding ELF section. There is no need to convert the emulator address to an SD offset.

### Turning a plausible interpretation into a test

Keep an untouched baseline and change one condition from the same initial memory state. Three examples follow a value to a call argument, a controller register and the next boot.

**Voltage.** Loading `p+0x58` in `dram_vol_set` leaves the controlling bit unknown. Changing `0x4040` to zero leaves all three calls intact. Flipping only bit 16 changes `r1` from 1080 to 1200 on the first two calls. Reading the strings through `r0` identifies both regulators. The [power chapter](09-power.md) follows them through to the registers and pins.

**Controller timing.** Reduce both channels and all frequency banks to offsets within a bank. Of [83 offsets](../analysis/bsp_boot0/ddrc_crosswalk.csv), 60 match a specific DDR54 instance, 22 match generic definitions and one remains unresolved. Injecting `0x0404` at DMEM `+0x28` makes the ARM code change `rd2wr_dr` in `RANKTMG1` from 19 to 23. The [difference record](../analysis/feedback.csv) connects an input to a particular field and register.

**Persistence.** Tag 72 PHY readbacks and eight MR readbacks, execute the save path and let Boot0 reload the block. Eight distinct tags in the P0 message distinguish extended data from a single FEX byte repeated eight times. The [two-boot trace](evidence/bootparam.txt) also separates checksum failure from training failure.

Run these commands from `DDR/`. The first rebuilds the historical traces. The second checks parameters and PHY writes. The third compares training messages and replays two boots. The fourth runs the standard SD PMIC driver down to the bus interface.

```powershell
& $py -B docs/tools/check.py --sweep --history
& $py -B docs/tools/training.py
& $py -B docs/tools/handoff.py
& $py -B docs/tools/power.py
& $py -B docs/tools/lp5_timing.py
& $py -B docs/tools/lp5_scan.py
& $py -B docs/tools/pro3_parameters.py
```

[lp5_timing.py](tools/lp5_timing.py) replaces the same constant in the four CH0 timing calculations. [Two CH0 fields change while CH1 stays unchanged](03-init.md#timing). That ties one `movs r0, #42` instruction to two controller fields.

Suppose the serial log only tells you that `init_DRAM` returned zero. [lp5_scan.py](tools/lp5_scan.py) simulates PMU failure, address aliasing and a final readback error. It records each entry into `mctl_core_init` and the frequency states visited on that attempt. Columns such as `return_MiB` describe the whole boot and repeat across its rows. In the [six cases](evidence/lp5-scan.csv), look for a second attempt after the first failure to see why one error can terminate initialization or trigger a retry with fewer ranks.

Who changed `dram_mr2`? [pro3_parameters.py](tools/pro3_parameters.py) watches the first 128 bytes passed to `init_DRAM` and subtracts the current function's start from the PC on each access. In slot 10 of the [parameter trace](evidence/pro3-parameters.csv), `read_sites` lists distinct read instructions. `write_sites_and_values_in_order` keeps every write. The same `+0x5d4` instruction appears eight times even though seven writes leave the value unchanged. The final column appears only on TPR10 rows. It samples the halfword at CPU address `0x0a9b0010` on entry to G in each round, linking the RAM word to the steps delivered to the PMU. The last three scripts compare against saved records by default. Pass `--csv` to print the new trace.

[Contents](README.md) · [How Radxa Boot0 reaches libdram](02-boot0.md)
