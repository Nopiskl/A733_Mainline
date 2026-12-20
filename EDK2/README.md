# EDK2 for Radxa Cubie A7A

[中文说明](#中文说明) · [Build](#build-on-linux) · [SD and SPI images](tools/firmware/README.md) · [Architecture](docs/README.md)

This package brings AArch64 UEFI to the **Radxa Cubie A7A** with the **Allwinner A733**. From the HDMI menu you can boot an EFI loader, change the boot order, open the UEFI Shell or install an operating system over the network.

![Radxa Cubie A7A UEFI main menu with Install an OS selected](docs/images/v1.3-main-menu.png)

During the countdown, press **Esc** or **F2** for the main menu. Press **F7** or **F11** to choose a drive for this boot. For removable media, place the AArch64 EFI loader at `\EFI\BOOT\BOOTAA64.EFI`.

## How it boots

Radxa's `boot0` initializes DRAM and loads the Allwinner boot package. The package keeps the vendor's BL31 secure monitor and SCP firmware. The `u-boot` entry contains a small [AArch64 stub](tools/firmware/stub.S) that copies EDK2 to `0x41000000` and starts it. EDK2 then initializes the board and hands control to the selected EFI application.

| Guide | What it covers |
|---|---|
| [Boot flow](docs/README.md) | From Boot ROM through PrePi and DXE to the boot manager and Linux |
| [Board hardware](docs/board.md) | DRAM sizing, USB power, PCIe and NVMe, Ethernet, Wi-Fi and UEFI settings |
| [HDMI display](docs/display.md) | The 1080p60 framebuffer, GOP, DE 3.5.2 and handoff to Linux |
| [Network installer](docs/installer.md) | Signed image catalogs, target selection, block verification and disk readback |

For board changes, start with [the pin and power table](Library/CubieA7ABoardLib/CubieA7ABoardLib.c). [CubieA7APkg.dec](CubieA7APkg.dec) declares package interfaces, [CubieA7A.dsc](CubieA7A.dsc) selects drivers and settings, and [CubieA7A.fdf](CubieA7A.fdf) determines what goes into the firmware image.

## Build on Linux

Use a separate [TianoCore EDK2](https://github.com/tianocore/edk2/tree/b03a21a63e3bd001f52c527e5a57feddb53a690b) workspace. On the host, install Git, GNU Make, GCC/G++, Python 3 with setuptools, UUID development headers, Bison, Flex, NASM, ACPICA tools and an AArch64 GNU cross compiler.

### Prepare the workspace once

Run these commands from the directory containing `build_edk2.sh`. Choose an unused path for `EDK2_DIR`. The [two patches](patches/) adapt the PrePi entry code and USB DMA handling in that external checkout.

```bash
export EDK2_DIR="$HOME/edk2"
git clone --filter=blob:none https://github.com/tianocore/edk2.git "$EDK2_DIR"
git -C "$EDK2_DIR" checkout b03a21a63e3bd001f52c527e5a57feddb53a690b
git -C "$EDK2_DIR" submodule update --init --recursive --depth 1
git -C "$EDK2_DIR" apply "$PWD"/patches/*.patch
make -C "$EDK2_DIR/BaseTools" -j"$(nproc)"
```

### Build and package the firmware

```bash
./build_edk2.sh --target RELEASE
```

[build_edk2.sh](build_edk2.sh) adds this package to `PACKAGES_PATH` and fixes the entry branch after linking. Run it without arguments for a debug build. The default cross compiler prefix is `aarch64-linux-gnu-`. Set `GCC_AARCH64_PREFIX` or `JOBS` to override the compiler prefix or parallel job count.

The release build produces `$EDK2_DIR/Build/CubieA7A/RELEASE_GCC/FV/CUBIEA7A_EFI.fd`. **Package the FD before writing it to a device.** The [image guide](tools/firmware/README.md) shows how to combine it with boot components from a Radxa rsdk-t8 image to produce an SD card or SPI flash image.

## 中文说明

本工程面向 **Radxa Cubie A7A（全志 A733）**。原厂 boot0 完成内存初始化，启动包保留 BL31 和 SCP 固件，原来的 `u-boot` 条目装入 EDK2。进入固件后，可以通过 HDMI 菜单选择启动盘、调整启动顺序、打开 UEFI Shell 或通过网络安装系统。

- **进入菜单**　倒计时期间按 **Esc / F2** 打开主菜单，按 **F7 / F11** 选择本次启动设备。可移动介质的默认引导文件路径为 `\EFI\BOOT\BOOTAA64.EFI`。
- **编译固件**　按[工作区准备步骤](#prepare-the-workspace-once)下载指定版本的 TianoCore EDK2 并应用补丁。在本工程根目录运行 `./build_edk2.sh --target RELEASE`，省略参数则构建 DEBUG 版本。
- **制作镜像**　编译生成的 `CUBIEA7A_EFI.fd` 是启动包中的固件部分。请按[镜像制作指南](tools/firmware/README.md#中文说明)从 Radxa rsdk-t8 镜像提取启动组件，组合成 SD 卡或 SPI 镜像后再写入设备。

[启动流程](docs/README.md#中文) · [板级硬件与内存](docs/board.md#中文) · [HDMI 显示](docs/display.md#中文) · [网络安装器](docs/installer.md#中文)

<details>
<summary>Source notices and component credits · 源码许可与组件署名</summary>

The firmware and host tools use BSD-2-Clause-Patent unless a file carries its own notice. The boot artwork is © Jacob George. See the component notes for [DesignWare EQoS](Drivers/DwcEqosSnpDxe/README.md), [OHCI](Drivers/OhciDxe/README.md), [XZ Embedded](Library/XzDecodeLib/xz/COPYING), [Chakra Petch](Library/ByaiGfxLib/Fonts/OFL-ChakraPetch.txt) and [Share Tech Mono](Library/ByaiGfxLib/Fonts/OFL-ShareTechMono.txt).

```text
Copyright (c) 2026, by-ai-for-ai and contributors.  All rights reserved.

SPDX-License-Identifier: BSD-2-Clause-Patent

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice,
   this list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

Subject to the terms and conditions of this license, each copyright holder
and contributor hereby grants to those receiving rights under this license
a perpetual, worldwide, non-exclusive, no-charge, royalty-free, irrevocable
(except for failure to satisfy the conditions of this license) patent
license to make, have made, use, offer to sell, sell, import, and otherwise
transfer this software, where such license applies only to those patent
claims, already acquired or hereafter acquired, licensable by such copyright
holder or contributor that are necessarily infringed by:

(a) their Contribution(s) (the licensed copyrights of copyright holders and
    non-copyrightable additions of contributors, in source or binary form)
    alone; or

(b) combination of their Contribution(s) with the work of authorship to
    which such Contribution(s) was added by such copyright holder or
    contributor, if, at the time the Contribution is added, such addition
    causes such combination to be necessarily infringed. The patent license
    shall not apply to any other combinations which include the
    Contribution.

Except as expressly stated above, no rights or licenses from any copyright
holder or contributor is granted under this license, whether expressly, by
implication, estoppel or otherwise.

DISCLAIMER

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE
ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDERS OR CONTRIBUTORS BE
LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS
INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN
CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE)
ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN IF ADVISED OF THE
POSSIBILITY OF SUCH DAMAGE.
```

</details>

## Acknowledgements · 致谢

This Cubie A7A package is based on [by-ai-for-ai/edk2-a733](https://github.com/by-ai-for-ai/edk2-a733) at [revision 4414d2d](https://github.com/by-ai-for-ai/edk2-a733/tree/4414d2d3533193513bf587d4bbc5f98f2d36f6bf). Both images in this README come from the upstream project.

The upstream Linux desktop photo below shows an **Orange Pi 4 Pro** running Ubuntu 26.04.1 LTS with Linux 6.18.65-a733. It illustrates the A733 graphics stack. This package targets the **Radxa Cubie A7A** only.

![Upstream Orange Pi 4 Pro desktop showing Ubuntu, Linux 6.18.65-a733 and PowerVR BXM graphics](docs/images/gpu-6.18-about.jpg)

Thank you to **Jacob George** and the [original project contributors](https://github.com/by-ai-for-ai/edk2-a733/blob/4414d2d3533193513bf587d4bbc5f98f2d36f6bf/README.md#credits) for bringing UEFI to the A733 and sharing the board initialization code, graphical boot menu, installer and image tools.

感谢 **Jacob George** 和 [edk2-a733 原项目](https://github.com/by-ai-for-ai/edk2-a733)的所有贡献者，公开了 A733 启动、板级驱动、图形菜单和网络安装器的实现，让我们能够在此基础上整理出专用于 Radxa Cubie A7A 的固件工程。上方 Linux 桌面照片来自原项目的 Orange Pi 4 Pro，文首的 UEFI 主菜单截图来自 Radxa Cubie A7A。
