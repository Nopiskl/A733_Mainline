# Cubie A7A firmware images

[Project](../../README.md) · [Board configuration](../../CubieA7A.dsc)

The build uses [patch-entry.py](patch-entry.py) to direct the entry trampoline to PrePi. [a733-make-card](a733-make-card) reads a compatible Radxa vendor image and calls [mkpackage.py](mkpackage.py) to combine the patched FD and [stub.S](stub.S) with the vendor boot components. This directory contains no vendor binaries.

Use the raw `radxa-cubie-a7a_bullseye_kde_t8.output_512.img` from [Radxa rsdk-t8](https://github.com/radxa-build/radxa-cubie-a7a/releases/tag/rsdk-t8). The tool checks the pinned vendor image and boot0 digests. It checks that the original boot package can be rebuilt byte for byte and verifies the new package before writing the output.

Run from the project root. Set `VENDOR_IMAGE` to the decompressed image and `EDK2_DIR` to the external workspace. Choose a new output path. The example creates a firmware-only image file.

```bash
set -e
: "${VENDOR_IMAGE:?Set the raw Radxa image path}"
fd="${EDK2_DIR:-$HOME/edk2}/Build/CubieA7A/RELEASE_GCC/FV/CUBIEA7A_EFI.fd"
out="$HOME/cubie-a7a-firmware.img"
test ! -e "$out"
python3 tools/firmware/a733-make-card --vendor-image "$VENDOR_IMAGE" \
    --firmware "$fd" --firmware-only --out "$out"
```

| Output | Layout |
|---|---|
| `--firmware-only --out FILE` | 32 MiB SD image. The SD boot0 starts at sector 256, the boot package at 24576 and settings at 64000. |
| `--os-image IMAGE --out FILE` | MBR image with its first partition at sector 65536 or later. The first 32 MiB hold the firmware and settings. |
| `--spi-out FILE` | 8 MiB SPI image. The SPI boot0 starts at offset 0 and the boot package at `0x40000`. Requires `debugfs` to read the vendor filesystem. |

The assembler and objcopy use the same `GCC_AARCH64_PREFIX` as the firmware build. Intermediate stub files are created in a temporary directory. The recognized Radxa BL31 selects the EL2 stub. Other BL31 builds use the EL1 fallback.

## 中文说明

在工程根目录运行上方命令，`VENDOR_IMAGE` 指向解压后的 Radxa rsdk-t8 原始镜像。脚本提取板级启动组件并校验摘要，保留原厂 ATF 和 SCP，将 EDK2 固件放入启动包。示例只生成镜像文件。

A7A 的 SD 卡启动区占前 32 MiB，boot0、启动包、变量区分别从扇区 256、24576、64000 开始。SPI 镜像使用 8 MiB 布局，启动包位于 `0x40000`，两种介质使用各自的 boot0。`--write` 和 `--update` 会写入设备。
