# Radxa Cubie A7A firmware architecture

[中文](#中文) · [Build the firmware](../README.md#build-on-linux) · [Prepare an SD or SPI image](../tools/firmware/README.md)

The Cubie A7A uses Radxa's early boot firmware to set up DRAM and enter the secure monitor. EDK2 takes the `u-boot` slot in the Allwinner boot package. From there it owns peripheral setup, the boot menu and the handoff to an EFI application.

| Read next | Questions answered |
|---|---|
| [Board and memory](board.md) | How is usable RAM measured? Which pins and power rails control USB, Ethernet and PCIe? Where are UEFI settings kept? |
| [Display](display.md) | How does a menu draw to HDMI? Why can the screen go dark as Linux starts? |
| [Network installer](installer.md) | How does the installer select an image, protect the firmware card and verify disk writes? |

## From reset to the boot menu

```text
A733 Boot ROM
  └─ Radxa boot0  (DRAM setup, boot package loader)
       ├─ monitor  (TF-A BL31)
       ├─ scp      (system control processor firmware)
       └─ u-boot   (EDK2 payload, entered through BL31)
            └─ stub → firmware device image (FD) → PrePi → DXE → BDS
                                                               ├─ EFI boot option
                                                               └─ menu / setup
```

1. [a733-make-card](../tools/firmware/a733-make-card) extracts the boot components from the pinned Radxa image. [mkpackage.py](../tools/firmware/mkpackage.py) rebuilds the package with the vendor `monitor` and `scp` items. The `u-boot` name is part of the package format.
2. Boot0 loads that item at `0x4A000000`. Its first instruction branches to [stub.S](../tools/firmware/stub.S) at item offset `0x1000`. The stub copies the FD from item offset `0x10000` to physical address `0x41000000`, starts the SCP through BL31 and transfers control. The packer enables the EL2 request for a recognized BL31 digest. An unrecognized monitor or a returning EL2 call uses EL1.
3. The [FD header](../CubieA7A.fdf) contains a branch at offset `4`. Its target moves with the firmware volume, so [build_edk2.sh](../build_edk2.sh) runs [patch-entry.py](../tools/firmware/patch-entry.py) after linking. The placeholder branches to itself. A UART trace that stops after the stub is a reason to check this fixup.
4. **PrePi** prepares the memory map and hand-off blocks for **DXE**, the driver execution environment. DXE drivers publish UEFI protocols for storage, graphics, input and networking. **BDS** selects what to boot through the [platform boot manager](../Library/PlatformBootManagerLib/PlatformBootManagerLib.c).

## Boot paths

The boot manager connects devices, refreshes boot entries and handles the countdown. **Esc / F2** opens [ByaiMenu](../Application/ByaiMenu/) when present, with Setup as the fallback. **F7 / F11** opens the boot device picker. Removable media can carry the AArch64 fallback loader at `\EFI\BOOT\BOOTAA64.EFI`.

The separate [BootDebian application](../Drivers/BootDebian/BootDebian.c) can load a Linux EFI-stub kernel directly. It supplies `\board.dtb` through the EFI configuration table, exposes `\initrd` through `EFI_LOAD_FILE2_PROTOCOL` and starts `\Image` with `LoadImage()` and `StartImage()`. An optional `\cmdline.txt` overrides the built-in kernel command line, including the root filesystem UUID. This file layout belongs to that application. Other EFI loaders choose their own layout.

[Main menu screenshot](images/v1.3-main-menu.png)

## Reading the package

Use [CubieA7APkg.dec](../CubieA7APkg.dec) for the shared declarations, [CubieA7A.dsc](../CubieA7A.dsc) for the selected libraries, components and configuration values, and [CubieA7A.fdf](../CubieA7A.fdf) for the modules actually packed in the FD. For example, the DSC lists `ByaiMenu` while the FDF includes it only when `A733_INSTALLER` is enabled.

## 中文

[编译说明](../README.md#中文说明) · [SD 和 SPI 镜像制作](../tools/firmware/README.md#中文说明)

Radxa Cubie A7A 保留了原厂的早期引导程序。A733 上电后，Boot ROM 加载 boot0，boot0 完成 DRAM 初始化并加载启动包。[打包脚本](../tools/firmware/mkpackage.py)保留原厂的 `monitor`（TF-A BL31）和 `scp`，把 EDK2 放在名为 `u-boot` 的包条目中。看到这个名称时，要看里面实际装入的内容。

- [板级硬件与内存](board.md#中文)讲解容量探测、供电、引脚和 UEFI 变量存储。
- [显示架构](display.md#中文)讲解菜单像素怎样送到 HDMI，以及内核接管时画面为什么会中断。
- [网络安装器](installer.md#中文)讲解镜像选择、固件卡保护和写盘校验。

### 从启动包到菜单

1. boot0 将 `u-boot` 条目加载到物理地址 `0x4A000000`。BL31 进入该条目后，第一条指令跳到偏移 `0x1000` 处的 [stub.S](../tools/firmware/stub.S)。它把偏移 `0x10000` 处的固件镜像（FD）复制到 `0x41000000`，通过 BL31 启动 SCP，再进入 FD。打包程序只为摘要匹配的 BL31 启用 EL2 请求。其他版本以及请求返回的情况走 EL1。
2. FD 起点往后 4 字节有一条跳转指令。PrePi 的位置会随打包内容变化，[构建脚本](../build_edk2.sh)每次都要调用 [patch-entry.py](../tools/firmware/patch-entry.py) 修正目标。占位指令会跳回自身，串口打印完 stub 就停住时，可以先检查这里。
3. PrePi 准备内存映射和传给 DXE 的数据结构。DXE 加载驱动，发布存储、显示、输入和网络协议。随后 BDS 进入[平台启动管理逻辑](../Library/PlatformBootManagerLib/PlatformBootManagerLib.c)，连接设备、刷新启动项并处理倒计时。

倒计时期间，**Esc / F2** 打开[图形主菜单](images/v1.3-main-menu.png)，固件里没有该应用时进入 Setup。**F7 / F11** 打开启动设备列表。可移动介质的 AArch64 默认加载路径是 `\EFI\BOOT\BOOTAA64.EFI`。

[BootDebian](../Drivers/BootDebian/BootDebian.c) 还提供一条直接引导 Linux 的路径。它把 `\board.dtb` 注册到 EFI 配置表，通过 `EFI_LOAD_FILE2_PROTOCOL` 提供 `\initrd`，再用 `LoadImage()` 和 `StartImage()` 启动带 EFI stub 的 `\Image`。可选的 `\cmdline.txt` 可以覆盖内置内核命令行，包括根文件系统 UUID。这套文件名只约束 BootDebian，其他 EFI 加载器可以自行组织文件。

### 阅读工程

[DEC](../CubieA7APkg.dec) 声明包接口和配置项，[DSC](../CubieA7A.dsc) 选择库、编译组件并赋值，[FDF](../CubieA7A.fdf) 决定哪些模块装进固件。以 `ByaiMenu` 为例，DSC 中列出了它，FDF 还会检查 `A733_INSTALLER` 开关。判断固件是否包含某个模块时，两处都需要看。
