# USB device configuration

This driver is derived from TianoCore EDK2 `MdeModulePkg/Bus/Usb/UsbBusDxe` at `b03a21a63e3b`, BSD-2-Clause-Patent. It has its own `FILE_GUID` in the [firmware volume](../../CubieA7A.fdf).

[UsbDefaultConfig()](UsbEnumer.c) is called during enumeration and [port reset](UsbBus.c). It normally selects the first USB configuration. When every interface in that configuration is vendor-specific, it looks for a later CDC ECM or NCM communication interface. This lets the standard EDK2 USB network drivers bind to compatible adapters.

The Realtek RTL8152 (`0bda:8152`) stays in its first configuration because the original port observed repeated link loss with its ECM configuration. The RTL8153 uses the normal selection rule. The Cubie A7A's onboard Ethernet uses [GMAC0 and EQoS](../../docs/board.md#wiring-and-drivers).

## 中文

USB 枚举和端口复位都会调用 `UsbDefaultConfig()`。通常选择设备的第一个配置。如果其中全部接口都是厂商自定义类，驱动会继续查找带 CDC ECM 或 NCM 通信接口的配置，供 EDK2 的标准 USB 网卡驱动使用。

RTL8152（`0bda:8152`）有单独的处理。原项目记录了该型号在 ECM 配置下反复掉线的现象，因此保留首个配置。RTL8153 按通用规则选择。A7A 板载有线网络走 [GMAC0 和 EQoS](../../docs/board.md#中文)。
