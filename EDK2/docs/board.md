# Cubie A7A board and memory

[Architecture](README.md) · [中文](#中文) · [Image layout](../tools/firmware/README.md)

[`A733GetBoardDesc()`](../Library/CubieA7ABoardLib/CubieA7ABoardLib.c) returns one static [`A733_BOARD_DESC`](../Include/Library/A733BoardLib.h) for `radxa,cubie-a7a`. The DXE drivers read the pin numbers and active levels from this table. The vendor device tree and the original board measurements explain those choices. The table supplies the values at runtime.

## Why the memory probe matters

The [upstream A7A notes](https://github.com/by-ai-for-ai/edk2-a733/blob/4414d2d3533193513bf587d4bbc5f98f2d36f6bf/docs/ports/A733-BOARD-FACTS.md) record a 4 GiB Cubie A7A on which Radxa boot0 V0.601 reported 6144 MiB. A write at `0x160000000` changed the word at `0x60000000`, exactly 4 GiB lower. Publishing both addresses as independent RAM would let one allocation corrupt another. This observation concerns that board and boot0 combination.

1. [CubieA7A.dsc](../CubieA7A.dsc) starts with a 1 GiB window at `0x40000000`. [A733DramSizeFromBoot0](../Library/A733PlatformLib/A733PlatformLib.c) checks the item header at `0x4A000000` and reads the upper 16 bits of `para2` at offset `0x4C`. An invalid header leaves the initial window in use.
2. `A733DramVerifiedSize()` probes successively larger windows before the MMU is enabled. `A733DramNotRealAt()` saves and restores the probe words, checking for both failed readback and writes that reappear at lower addresses. The first failing boundary caps usable RAM. With the MMU already on, the code keeps the initial window.
3. [MemoryInitPeiLib.c](../Library/A733MemoryInitPeiLib/MemoryInitPeiLib.c) publishes the additional verified RAM to DXE through hand-off blocks. It reserves 16 MiB at `0x48000000` for the secure monitor and associated firmware, and marks the variable store's RAM copy as runtime memory.

## Wiring and drivers

| Peripheral | Connection on Cubie A7A | Firmware owner |
|---|---|---|
| PCIe | PE11 enables slot power, PE13 asserts PERST# low, PE12 is driven high for WAKE# | [SunxiPcieDxe](../Drivers/SunxiPcieDxe/SunxiPcieDxe.c) |
| USB host | PL2 enables VBUS0, PM5 enables VBUS1, both high | [SunxiUsbDxe](../Drivers/SunxiUsbDxe/SunxiUsbDxe.c) |
| USB Wi-Fi | PM0 switches 3.3 V, PM1 asserts CHIP_EN high | [AicUsbBus.c](../Drivers/SunxiAic8800Dxe/AicUsbBus.c) and [AicDxe.c](../Drivers/SunxiAic8800Dxe/AicDxe.c) |
| Ethernet PHY | AXP8191 DC1SW1 supplies 3.3 V, PH16 resets the PHY low | [SunxiPmicDxe](../Drivers/SunxiPmicDxe/SunxiPmicDxe.c) and [SunxiGmacPlatformDxe](../Drivers/SunxiGmacPlatformDxe/SunxiGmacPlatformDxe.c) |
| SD slot | SMHC0 at `0x04020000` | [SunxiMmcDxe](../Drivers/SunxiMmcDxe/SunxiMmcDxe.c) |
| NPU SRAM | DXE clears bit 1 of `SYS_CFG + 0x08` at `0x03000008` to return SRAM to the NPU | [SunxiSocHandoffDxe](../Drivers/SunxiSocHandoffDxe/SunxiSocHandoffDxe.c) |

**USB input.** [EHCI](../Drivers/EhciDxe/README.md) hands low-speed devices to [OHCI](../Drivers/OhciDxe/README.md) before reset. A keyboard needs both VBUS and a working companion controller. [UsbBusDxe](../Drivers/UsbBusDxe/README.md) handles device configuration after enumeration starts.

**NVMe.** [SunxiPcieDxe](../Drivers/SunxiPcieDxe/SunxiPcieDxe.c) configures the root complex and PHY for a Gen3 x1 link. Once the endpoint is reachable, `NvmeHandOff()` checks the controller registers and registers the BAR as a non-discoverable MMIO device for `NvmExpressDxe`. The installer sees the resulting Block I/O device.

**Ethernet.** On the recorded boot path, DC1SW1 was off when firmware took over. The PMIC driver checks the AXP8191 at address `0x36` on R_TWI0 before setting bit 3 of register `0x11`. The GMAC driver programs `0x00011146` at `0x04508000` for GMAC0 at `0x04500000`, handles PHY reset and publishes the [EQoS platform protocol](../Include/Protocol/DwcEqosPlatformDevice.h). [DwcEqosSnpDxe](../Drivers/DwcEqosSnpDxe/) exposes the Simple Network Protocol (SNP) to NetworkPkg.

**Wi-Fi.** The board's AIC8800D80 sits behind a USB hub. `SunxiUsbDxe` turns on PM0 and PM1 before enumeration. The USB transport recognizes `a69c:8d80` in ROM and `a69c:8d81` with firmware running. It looks for USB firmware under `aic8800d80-usb` on a FAT volume. The SDIO flag in the board table is therefore false.

## Where UEFI settings live

The [SD image tool](../tools/firmware/a733-make-card) places boot0 at sector 256 and the boot package at sector 24576. The settings area lies in the gap before the first MBR partition. All sectors here are 512 bytes.

| Region | Start | Size |
|---|---|---|
| [SD settings window](../Include/Protocol/SunxiSdNv.h) | LBA 64000 | 1040 sectors through LBA 65039 |
| First partition | LBA 65536 or later | Defined by the OS image |
| Variable store in RAM | `0x412C0000` | `0x40000` bytes |
| Fault-tolerant write working and spare areas | `0x41300000` and `0x41302000` | `0x2000` and `0x40000` bytes |

`MmcSettingsWindowFree()` checks the MBR signature, partition bounds and boot0 magic at sector 16 or 256. GPT protective entries or an overlapping partition disable persistence. General SD Block I/O is read-only. Only `SUNXI_SD_NV_PROTOCOL` can write the reserved window.

[SunxiSdFvbDxe](../Drivers/SunxiSdFvbDxe/SunxiSdFvbDxe.c) presents a firmware volume block interface. Before `ExitBootServices()` it verifies card writes by reading them back, then updates RAM. Without a usable firmware card it works in RAM only. After handoff it serves reads from RAM and returns `EFI_WRITE_PROTECTED` for writes and erases. The SPI image option in the packer does not provide a separate SPI variable store.

## 中文

[板级描述表](../Library/CubieA7ABoardLib/CubieA7ABoardLib.c)集中定义了 `radxa,cubie-a7a` 的接线和有效电平。原厂设备树和原项目的寄存器记录提供了依据，DXE 驱动运行时通过 `A733GetBoardDesc()` 读取这张表。

### 为什么还要探测内存容量

[原项目的板级记录](https://github.com/by-ai-for-ai/edk2-a733/blob/4414d2d3533193513bf587d4bbc5f98f2d36f6bf/docs/ports/A733-BOARD-FACTS.md)中有一块 4 GiB 的 A7A，Radxa boot0 V0.601 报告了 6144 MiB。往 `0x160000000` 写入数据后，低 4 GiB 的 `0x60000000` 也随之改变。两个地址落到了同一块物理内存。如果把它们分别交给分配器，两个使用者就会互相覆盖。这条记录对应特定板卡和 boot0 版本。

1. [DSC](../CubieA7A.dsc) 从 `0x40000000` 起先划出 1 GiB 的启动窗口。[A733DramSizeFromBoot0()](../Library/A733PlatformLib/A733PlatformLib.c) 检查 `0x4A000000` 处的条目头，从偏移 `0x4C` 的 `para2` 高 16 位读取容量。头部不可信时沿用初始窗口。
2. `A733DramVerifiedSize()` 在启用 MMU 前逐次扩大探测范围。`A733DramNotRealAt()` 保存探测位置的原值，写入后检查高地址能否读回、低地址有没有被改写，再恢复原值。首次失败的位置限定可用容量。如果 MMU 已经开启，则只使用初始窗口。
3. [内存初始化库](../Library/A733MemoryInitPeiLib/MemoryInitPeiLib.c)通过 HOB 将确认可用的额外内存交给 DXE，给 BL31 等固件预留从 `0x48000000` 开始的 16 MiB，并将变量存储的内存副本标记为运行时可用。

### 接线与驱动分工

- **PCIe 和 USB**　PE11 拉高给插槽供电，PE13 低电平复位，PE12 拉高。PL2、PM5 分别控制 USB0、USB1 的 VBUS。低速键盘还依赖 [EHCI](../Drivers/EhciDxe/README.md#中文) 在复位前把端口交给 [OHCI](../Drivers/OhciDxe/README.md#中文)。进入枚举阶段后，由 [UsbBusDxe](../Drivers/UsbBusDxe/README.md#中文) 选择设备配置。
- **NVMe**　[SunxiPcieDxe](../Drivers/SunxiPcieDxe/SunxiPcieDxe.c) 按 Gen3 x1 配置根控制器和 PHY。链路建立后，`NvmeHandOff()` 检查控制器寄存器，将 BAR 对应的 MMIO 区域注册给 `NvmExpressDxe`。安装器通过上层的 Block I/O 接口访问磁盘。
- **有线网络**　原项目记录的交接状态下，PHY 的 3.3 V 电源开关 DC1SW1 处于关闭状态。[PMIC 驱动](../Drivers/SunxiPmicDxe/SunxiPmicDxe.c)先确认 R_TWI0 总线地址 `0x36` 上的 AXP8191，再置位寄存器 `0x11` 的第 3 位。[GMAC 平台驱动](../Drivers/SunxiGmacPlatformDxe/SunxiGmacPlatformDxe.c)负责 PH16 复位和 RGMII 配置，向 `0x04508000` 写入 `0x00011146`。EQoS 驱动通过平台协议获得配置，再向 NetworkPkg 提供 SNP。
- **无线网络**　AIC8800D80 挂在 USB Hub 后面。USB 驱动先用 PM0 打开 3.3 V，再用 PM1 使能芯片。ROM 阶段的 USB ID 是 `a69c:8d80`，芯片固件运行后为 `a69c:8d81`。驱动从 FAT 卷的 `aic8800d80-usb` 目录查找固件。这也解释了板级表里 SDIO 标志为什么关闭。
- **NPU**　[SunxiSocHandoffDxe](../Drivers/SunxiSocHandoffDxe/SunxiSocHandoffDxe.c) 在 DXE 阶段清除 `0x03000008` 的第 1 位，将启动时映射给 CPU 的 SRAM 交还 NPU。

### 为什么有时能保存启动项，有时重启就丢失

SD 镜像把 boot0 放在扇区 256，启动包放在扇区 24576。在第一个分区之前，[变量专用窗口](../Include/Protocol/SunxiSdNv.h)占用扇区 64000 至 65039，共 1040 个 512 字节扇区。对应的内存副本从 `0x412C0000` 开始，包含变量区和容错写入所需的工作区、备用区。

[SD 驱动](../Drivers/SunxiMmcDxe/SunxiMmcDxe.c)检查 MBR 签名、分区起点和扇区 16 或 256 的 boot0 标识。遇到 GPT 保护分区或分区起点早于扇区 65536 时，设置只留在内存中。SD 对普通 Block I/O 只读，专用协议只允许写入上述窗口。

[SunxiSdFvbDxe](../Drivers/SunxiSdFvbDxe/SunxiSdFvbDxe.c) 在 `ExitBootServices()` 前先写卡、回读确认，再更新内存。没有可用的固件卡时使用内存副本。系统接管后只从内存读取，写入和擦除返回 `EFI_WRITE_PROTECTED`。打包工具可以生成 SPI 启动镜像，当前固件的变量存储仍走这套 SD 或内存路径。
