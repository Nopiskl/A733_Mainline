# OHCI host controllers

[SunxiUsbDxe](../SunxiUsbDxe/SunxiUsbDxe.c) registers one [OHCI device protocol](../../Include/Protocol/OhciDeviceProtocol.h) for each companion controller, OHCI0 at `0x04101400` and OHCI1 at `0x04200400`. [CubieA7APkg.dec](../../CubieA7APkg.dec) declares `gOhciDeviceProtocolGuid`. DMA uses `NonCoherentDmaLib` with 32-bit addresses.

The USB 2.0 ports rely on OHCI to enumerate low- and full-speed devices such as keyboards and mice. See the [EHCI handoff](../EhciDxe/README.md) for the low-speed case.

## Source

The driver logic comes from `edk2-porting/edk2-rk3588`, `edk2-rockchip/Silicon/Rockchip/Drivers/OhciDxe`, commit `49dbee8d7cf0f55ccc7a26975bebfd92f0e09e70`. The INF uses `CubieA7APkg.dec` and drops the unused `RockchipPlatformLib`.

Copyright (c) 2025 Mario Bălănică  
Copyright (c) 2013-2016 Intel Corporation  
SPDX-License-Identifier: BSD-2-Clause-Patent

## 中文

[SunxiUsbDxe](../SunxiUsbDxe/SunxiUsbDxe.c) 分别为 OHCI0 和 OHCI1 注册设备协议。USB 2.0 端口上的低速和全速设备由 OHCI 配套控制器接管。排查键盘、鼠标无法枚举的问题时，可以同时检查 [EHCI 的端口移交逻辑](../EhciDxe/README.md#中文)和两个 OHCI 控制器的注册结果。
