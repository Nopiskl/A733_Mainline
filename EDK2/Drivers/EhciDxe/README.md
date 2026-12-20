# EHCI and low-speed devices

[Ehci.c](Ehci.c) handles a low-speed device before asserting port reset. When a disabled port reports the K line state, the `EfiUsbPortReset` path hands ownership to the [OHCI companion](../OhciDxe/README.md). On A733, resetting such a device through EHCI can leave the reset bit set until timeout. The normal handoff after reset would then never run.

This is the functional change from TianoCore EDK2 `MdeModulePkg/Bus/Pci/EhciDxe` at `b03a21a63e3bd001f52c527e5a57feddb53a690b`, BSD-2-Clause-Patent. The module also has a distinct `BASE_NAME` and `FILE_GUID`. The implementation follows the port ownership rule described in EHCI 1.0 section 4.2.2.

## 中文

A733 的 EHCI 控制器复位低速设备时，复位位可能一直保持置位，最终超时。这样一来，原来安排在复位之后的端口移交就没有机会执行。[Ehci.c](Ehci.c) 在端口尚未启用且检测到 K 线状态时，直接把端口交给 [OHCI 配套控制器](../OhciDxe/README.md#中文)，由它完成低速设备的枚举。
