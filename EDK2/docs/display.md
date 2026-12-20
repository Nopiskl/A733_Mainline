# Display path from the boot menu to HDMI

[Architecture](README.md) · [中文](#中文) · [Menu screenshot](images/v1.3-main-menu.png)

Two DXE drivers share one physical framebuffer. [SunxiSimpleFbGopDxe](../Drivers/SunxiSimpleFbGopDxe/SunxiSimpleFbGopDxe.c) gives EFI applications the Graphics Output Protocol (GOP). [SunxiHdmiDxe](../Drivers/SunxiHdmiDxe/SunxiHdmiDxe.c) programs the display engine and HDMI link that turn the pixels in memory into a signal. Both are packed by [CubieA7A.fdf](../CubieA7A.fdf).

```text
ByaiMenu → ByaiGfxPresent() → GOP.Blt() → framebuffer at 0xFE000000
                                               │
                               DE 3.5.2 VCH0 layer 0
                                               ↓
                                  blender → formatter
                                               ↓
                             TCON-TV → DW HDMI TX → PHY → display
```

## The shared framebuffer

[ByaiGfxPresent()](../Library/ByaiGfxLib/ByaiGfxLib.c) submits only the changed rectangle using `EfiBltBufferToVideo`. `GopBlt()` copies the pixels in software and performs cache maintenance on the destination rows. The display engine (DE) reads those rows independently. This path works without a PowerVR rendering driver.

| Property | Value | Where it matters |
|---|---|---|
| Physical base | `0xFE000000` | GOP reserves pages at this address. `DeStage2()` writes the same base to `DE_VCH0 + 0x18`. |
| Reservation | `0x00800000` (8 MiB) | `SunxiSimpleFbGopEntry()` requests `EfiReservedMemoryType`. |
| Geometry | 1920 × 1080, 7680 bytes per row | The visible frame occupies 8,294,400 bytes. |
| Format | GOP `PixelBlueGreenRedReserved8BitPerColor` | The DE reads XRGB8888 on little-endian AArch64. |
| Timing | 60 Hz, 2200 × 1125 total, 148.5 MHz | TCON-TV timing and HDMI PHY setup are fixed in the HDMI driver. |

The GOP driver reads the geometry and pitch from [DSC configuration values](../CubieA7A.dsc). The [HDMI module](../Drivers/SunxiHdmiDxe/SunxiHdmiDxe.inf) consumes only `PcdSunxiFramebufferBase`. Its own `FB_W`, `FB_PITCH`, layer dimensions and timing registers encode 1080p. Changing only the DSC width or pitch would make the CPU and DE disagree about where each row starts.

## Signal generation and handoff

1. `SunxiHdmiDxeEntry()` sets up clocks, routing, the DesignWare transmitter and the two PHY stages. It uses a 26 MHz reference for the top PHY, then programs the Synopsys PHY over the transmitter's internal PHY I²C interface. TCON-TV generates the timing.
2. The transmitter briefly selects its internal solid-colour generator. `DeStage2()` programs VCH0, the blender and formatter. On success the driver clears `FC_DBGFORCE`, selects the DE as the TCON source and registers the exit callback.
3. `HdmiOnExitBootServices()` disables VCH0 layer 0 and the blender pipes. This stops DMA reads from the UEFI buffer before the vendor kernel enables its IOMMU and sets up its own display mappings. A blank interval between the menu and the kernel display is consistent with that handoff.

| Block | MMIO base | Access |
|---|---|---|
| DE / VCH0 | `0x05000000` / `0x05101000` | 32-bit |
| TCON-TOP1 / TCON-TV | `0x05510000` / `0x05730000` | 32-bit |
| DesignWare HDMI TX | `0x05520000` | Byte registers, see `Rd8()` and `Wr8()` |
| Top PHY | `0x05600000` | 32-bit |

## What the available evidence tells you

- A `SunxiSimpleFbGop:` success message establishes GOP registration. To check the signal path separately, look for `HDMI: TOPPHY lock=`, `HDMI: SNPS PHY lock=` and `HDMI: up` in the UART output.
- `MaxMode` is 1. `GopSetMode()` accepts only mode 0. [A733EdidLib](../Library/A733EdidLib/EdidModes.c) parses monitor data and selects a mode in the [host test build](../Test/CubieA7APkgHostTest.dsc). The shipped DXE path has no EDID-based mode selection.
- The upstream [Linux desktop photo](images/gpu-6.18-about.jpg) shows an Orange Pi 4 Pro. Linux takes over graphics after the firmware stops scanning out its framebuffer. The screenshot cannot establish GPU acceleration in the UEFI menu.

## 中文

[SunxiSimpleFbGopDxe](../Drivers/SunxiSimpleFbGopDxe/SunxiSimpleFbGopDxe.c) 和 [SunxiHdmiDxe](../Drivers/SunxiHdmiDxe/SunxiHdmiDxe.c) 共用一块物理帧缓冲。前者向 EFI 应用提供图形输出协议（GOP），后者负责让显示引擎从内存取像素并通过 HDMI 输出。两者都打包进了当前固件。

### 从菜单到屏幕

[ByaiGfxPresent()](../Library/ByaiGfxLib/ByaiGfxLib.c) 把菜单上发生变化的矩形交给 `GOP.Blt()`。`GopBlt()` 由 CPU 复制像素，对写入的行执行缓存维护。DE 3.5.2 从 VCH0 的图层 0 读取这块内存，经过混合器、格式化器、TCON-TV 和 HDMI 发射器送往显示器。整个过程无需 PowerVR 渲染驱动。

[DSC](../CubieA7A.dsc) 把帧缓冲放在 `0xFE000000`，预留 8 MiB。每行 1920 个像素，每像素 4 字节，一行 7680 字节，1080 行共占 8,294,400 字节。GOP 的蓝、绿、红、保留字节顺序对应小端内存中的 XRGB8888。

这里容易遇到一个配置问题。GOP 从 DSC 读取分辨率和行距，而 [HDMI 模块](../Drivers/SunxiHdmiDxe/SunxiHdmiDxe.inf)只读取基地址。`DeStage2()` 内部另外定义了行距、图层尺寸，TCON-TV 和 PHY 也有固定的时序参数。只改 DSC 的行距，CPU 和显示引擎就会对下一行从哪里开始产生不同理解。

### 信号建立与系统接管

1. `SunxiHdmiDxeEntry()` 配置时钟、路由和 DesignWare HDMI TX。Top PHY 使用 26 MHz 参考时钟，驱动再通过发射器内部的 PHY I²C 接口配置 Synopsys PHY。TCON-TV 使用 2200 × 1125 的总时序，像素时钟 148.5 MHz，对应 1080p60。各模块寄存器基址见上表，其中 HDMI TX 按字节访问。
2. 发射器先使用内部纯色发生器。`DeStage2()` 配好 VCH0、混合器和格式化器后，驱动清除 `FC_DBGFORCE`，切到 DE 输出，并注册退出回调。
3. `HdmiOnExitBootServices()` 会关闭 VCH0 图层和混合器通道。原厂内核启用 IOMMU 时，显示驱动可能还没有建立自己的地址映射。此时若 DE 仍在读取固件缓冲区，就可能触发地址错误。因此从菜单切到 Linux 时，中间允许出现短暂黑屏。

### 怎样判断显示走到了哪一步

- `SunxiSimpleFbGop:` 成功表示 GOP 已注册。要判断 HDMI 信号链，还可以在串口日志中查找 `HDMI: TOPPHY lock=`、`HDMI: SNPS PHY lock=` 和 `HDMI: up`。
- GOP 只提供模式 0。[A733EdidLib](../Library/A733EdidLib/EdidModes.c) 中的显示器信息解析和模式选择逻辑接入了[主机测试](../Test/CubieA7APkgHostTest.dsc)，固件 DXE 路径仍然固定输出 1080p60。
- 原项目的 [Linux 桌面照片](images/gpu-6.18-about.jpg)展示了 Orange Pi 4 Pro 在操作系统接管后的环境。它无法证明 UEFI 菜单使用了 GPU 加速。
