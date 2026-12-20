# A733 Mainline

[English](README.md)

本仓库面向全志 A733 的 **Radxa Cubie A7A**，汇总启动固件、Armbian 系统适配和 Linux 硬件加速。建议先确定启动方式，再按需要部署内核和用户态组件。

| 入口 | 主要内容 |
|---|---|
| [U-Boot](u-boot/README.zh-CN.md) | 沿用 Radxa R9 引导、重建 dlan17 软件包，或使用 Armbian Edge 启动 |
| [Armbian 额外补丁](armbian-build-patch/README.zh-CN.md) | Cortex-A76 大核调频、KDE 桌面配置、PowerVR 固件提前加载 |
| [硬件加速](a733-hardware-acceleration/README.zh-CN.md) | [PowerVR 与 Mesa](a733-hardware-acceleration/GPU/docs/README.zh-CN.md)、[Cedrus 与 FFmpeg](a733-hardware-acceleration/Cedrus/docs/README.zh-CN.md)、[etnaviv 与 Teflon](a733-hardware-acceleration/NPU/docs/README.zh-CN.md) |
| [EDK2](EDK2/README.md#中文说明) | 编译 A7A UEFI 固件，结合 Radxa 原厂早期启动组件制作镜像 |

## Armbian Edge

把 Armbian 构建框架放在与本仓库同级的目录中。如果需要从头准备工作区，在本仓库根目录执行以下命令。

```bash
git clone https://github.com/armbian/build.git ../armbian-build
git -C ../armbian-build checkout 3f4972ab998a51c0fb169a6ca4d350bc26c6555f
```

首次制镜可从[默认补丁组](armbian-build-patch/README.zh-CN.md)开始，使用 Linux 7.3.9 和 Debian Trixie。`--with-accelerators` 选项提供 `0236–0240` 和配套内核配置的快照。开发这些补丁时，可以按[硬件加速指南](a733-hardware-acceleration/README.zh-CN.md)从各模块重新生成。一次构建选择一种方式即可。