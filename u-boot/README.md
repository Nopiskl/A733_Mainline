# Booting the Radxa Cubie A7A with U-Boot

[简体中文](README.zh-CN.md) · [A733 Mainline](../README.md) · [Radxa package](u-boot-dlan17)

On a working Radxa Debian R9 card, keep the installed bootloader when testing a Linux kernel. For a new Armbian Edge card, let Armbian build and install its own SPL and U-Boot. The two builds use different SD offsets even though both produce a file called `u-boot-sunxi-with-spl.bin`.

| A7A boot path | Source and firmware | SD layout |
|---|---|---|
| [Radxa R9](#radxa-r9) | dlan17 package `2026.04-6`, U-Boot source `7358ae9f6c72` | Combined SPL image at 128 KiB, LBA 256, when using the package's SD installer |
| [Armbian Edge](#armbian-edge) | Upstream U-Boot `v2026.07` plus 35 Armbian patches at `3f4972ab` | Combined SPL image at 8 KiB, LBA 16 |
| [EDK2](../EDK2/tools/firmware/README.md) | Radxa rsdk-t8 boot0, monitor and SCP with the EDK2 payload | boot0 at LBA 256, boot package at LBA 24576 |

LBAs in this table use 512-byte sectors. The offsets apply to the named SD layout. Do not combine the first sectors from different images.

## Radxa R9

### Source and build

This repository pins the [Radxa packaging project](https://github.com/radxa-pkg/u-boot-dlan17/tree/523f571ebb1d1891f74eb59385e257a0fb1ca6d2) as a Git submodule. Its [nested submodules](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/.gitmodules) supply the actual U-Boot source, TF-A, ARISC, DRAM support and packing tools. From the A733_Mainline root, initialize the recorded commits.

```bash
git submodule update --init --recursive -- u-boot/u-boot-dlan17
git submodule status --recursive -- u-boot/u-boot-dlan17
git -C u-boot/u-boot-dlan17/src rev-parse HEAD
```

The source commit is `7358ae9f6c7209ad70ccfe121b6f608b0d1960fa`. The package commit is `523f571ebb1d1891f74eb59385e257a0fb1ca6d2`. Use the package's [development container](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/.devcontainer/devcontainer.json) for the dependencies and SCP toolchain. Run the following in the package root.

```bash
make deb
ls -l out/radxa-cubie-a7s/{setup.sh,u-boot-sunxi-with-spl.bin}
```

To build just the unified A733 boot files in that environment, use `make radxa-cubie-a7s`. The [Debian package link](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/debian/u-boot-dlan17.links) exposes the A7S output under `/usr/lib/u-boot/radxa-a733`.

### Why an A7A uses the A7S target

[Makefile.local](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/.github/local/Makefile.local#L69-L81) selects [radxa-cubie-a7s_defconfig](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/configs/radxa-cubie-a7s_defconfig), which enables `CONFIG_RADXA_UNIFIED_IMAGE`. The package uses `awbin/a733/ddr.bin` for early DRAM setup and `awbin/a733/bl31.bin` for EL3 firmware. It builds `scp.bin` from ARISC for `sun60iw2p1`. The presence of a TF-A submodule alone does not tell you which BL31 is packaged.

```text
A733 Boot ROM → SPL + DRAM setup → FIT (BL31, U-Boot, firmware, control DT)
                                      ↓
                              BL31 → U-Boot proper
                                       └─ board_late_init()
                                            ├─ identify the board
                                            ├─ fix PCIe GPIOs and set the LED
                                            └─ set fdtfile → boot menu → Linux
```

[board_late_init()](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/board/sunxi/board.c#L886-L905) calls [radxa_set_board_type()](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/board/sunxi/cubie_board.c). The A7A entry matches `allwinner,sun60i-a733`, a high PK24 input and 1519–1619 mV on [GPADC channel 2](https://github.com/radxa/u-boot/blob/7358ae9f6c7209ad70ccfe121b6f608b0d1960fa/board/sunxi/cubie_board.h). It selects PE11 for PCIe power, PE12 for wake, PE13 for reset and PJ26 for the active-low boot LED. The PCIe fixup modifies U-Boot's control tree. The separate `fdtfile` variable selects `allwinner/sun60i-a733-cubie-a7a.dtb` for Linux. An explicit `fdt` directive in an extlinux entry can select a different file.

### Deploy and check

1. For a kernel trial on R9, keep the existing boot sectors. Put the kernel, initrd and A7A DTB in a separate directory. Install matching modules under `/lib/modules/<release>` and use the root filesystem UUID.
2. The [R9 trial](../a733-hardware-acceleration/integration/docs/README.md) used a FAT marker on partition 1. [a7a-once.cmd](../a733-hardware-acceleration/integration/boot/a7a-once.cmd) removed that marker before calling `sysboot` on partition 3. The next boot could return to the stock menu. The [trial configuration](../a733-hardware-acceleration/integration/boot/trial.conf.in) contains version-specific paths and a UUID placeholder.
3. To change U-Boot itself, start with a copy of an R9 SD image. Read the [installer's update_bootloader()](https://github.com/radxa-pkg/u-boot-dlan17/blob/523f571ebb1d1891f74eb59385e257a0fb1ca6d2/setup/u-boot_setup-allwinner.sh) branch for the combined SPL file. The 128 KiB offset applies to SD. UFS and SPI have separate handling. Keep a known-good card for recovery.
4. At the U-Boot prompt, run `version`, `printenv fdtfile` and `mmc list`. Look for `Override default fdtfile to allwinner/sun60i-a733-cubie-a7a.dtb`. If board detection fails, check the GPIO and ADC before relying on the default DT.

## Armbian Edge

The [board configuration](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/boards/radxa-cubie-a7a.csc) selects `radxa_cubie_a7a_defconfig`. The [sun60iw2 family configuration](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/sources/families/sun60iw2.conf#L69-L96) selects U-Boot `v2026.07` (`ece349ade297`) and builds BL31 from the `a733` branch of [jernejsk/arm-trusted-firmware](https://github.com/jernejsk/arm-trusted-firmware/tree/5bc9605cbfc175276920c3204658c025da3ae279). [Patch 0031](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/patch/u-boot/v2026.07-sun60iw2-edge/0031-arm64-dts-allwinner-add-Radxa-Cubie-A7A.patch) supplies the A7A defconfig and control DTS. SPL loads the FIT, BL31 transfers control to U-Boot, and the distribution boot scripts load Linux.

Run from the A733_Mainline root with the [pinned Armbian checkout](../README.md#armbian-edge) beside it. Use `uboot` for the bootloader package alone. Use `build` for a complete Minimal image.

```bash
cd ../armbian-build
opts=(BOARD=radxa-cubie-a7a BRANCH=edge RELEASE=trixie BUILD_DESKTOP=no
      BUILD_MINIMAL=yes KERNEL_CONFIGURE=no KERNELBRANCH=tag:v7.3.9)
./compile.sh uboot "${opts[@]}"
./compile.sh build "${opts[@]}"
```

The packages go to `output/debs/` and images to `output/images/`. For the CPU fix or Plasma desktop, use the [Armbian overlay instructions](../armbian-build-patch/README.md). The [SD writer](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/sources/families/sun60iw2.conf#L207-L225) places the combined binary at byte 8192. Compare the matching build outputs before writing the complete image to a spare SD card.

```bash
# In armbian-build, set IMG to the uncompressed .img from this build.
: "${IMG:?Set IMG to the matching .img file}"
bin=cache/sources/u-boot-worktree/u-boot-sun60iw2-edge/v2026.07/u-boot-sunxi-with-spl.bin
test -s "$bin" && cmp -n "$(stat -c %s "$bin")" -i 0:8192 "$bin" "$IMG"
```

A zero exit status confirms that the bytes match. If the build cache was cleaned, extract the matching `linux-u-boot-radxa-cubie-a7a-edge` package with `dpkg-deb -x`. The binary is under `usr/lib/linux-u-boot-edge-radxa-cubie-a7a/` in the extracted tree.

Write the uncompressed system image to a spare SD card using a disk image writer. Verify the selected disk, since the write replaces its partitions. Boot from the card and check the UART at 115200 baud. Look for `U-Boot SPL 2026.07` followed by `U-Boot 2026.07`. If the first line appears but the second does not, check DRAM initialization and FIT loading. If U-Boot starts but Linux does not, check the selected device, DTB and root UUID.

After boot, check `uname -r`, `tr -d '\0' </proc/device-tree/model` and `findmnt -no SOURCE,UUID /`. Kernel version alone cannot identify the bootloader.

## Acknowledgements

Thank you to [dlan17](https://github.com/dlan17) for the A733 boot firmware work, including the [TF-A port](https://github.com/dlan17/trusted-firmware-a/tree/A733), and to Radxa for publishing the unified bootloader and packaging sources. Thanks also to the U-Boot and Armbian contributors for the Edge port.
