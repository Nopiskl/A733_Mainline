# Radxa Cubie A7A 的 Armbian Edge 额外修复

[English](README.md) · **简体中文**

适用于全志 A733 的 **Radxa Cubie A7A**，Debian 13 Trixie、ARM64。参考版本为 [Armbian 3f4972ab](https://github.com/armbian/build/tree/3f4972ab998a51c0fb169a6ca4d350bc26c6555f) 和 [Linux v7.3.9](https://github.com/gregkh/linux/tree/d88db0afbbce4f1e9d73fcd16ec4ed872b6a5bc5)。基础系列 `sun60iw2-7.3` 的 237 个补丁由 Armbian 提供。

## 选择哪一组

想恢复之前板上使用的大核调频修复和 KDE 配置，使用默认的 [userpatches](userpatches/) 即可。这里的 13 个文件逐一匹配原有的 CPU 和 KDE 构建清单。只有 **0235** 修改内核源码，其余是板级配置、镜像扩展和辅助脚本。

[optional/accelerators](optional/accelerators/) 单独保存 A733 加速项目后续的 **0236–0240** 及配套内核配置。需要继续做 GPU、Cedrus、NPU 适配时再合入。Radxa R9 的 Linux 7.3.8 也有一个 `0235`，它为 BL31 预留内存，与本目录的 CPU 补丁用途不同。

| 文件 | 解决的问题或作用 |
|---|---|
| [0235 CPU-B PLL](userpatches/kernel/archive/sun60iw2-7.3/0235-clk-sunxi-ng-a733-restore-cpu-b-pll.patch) | 两个 Cortex-A76 核心停在 26 MHz。满足条件时切换到专用 PLL，在原子上下文轮询锁定，超时恢复寄存器。 |
| [板级配置](userpatches/config/boards/radxa-cubie-a7a.csc) | Minimal 自动加载 `sun50i_cpufreq_nvmem`。Trixie Edge KDE 构建开启视频输出选项。 |
| [KDE 扩展](userpatches/extensions/a7a-kde.sh) | 安装 Trixie backports 的 Mesa 和 GPU 检查工具，禁用系统挂起和休眠。 |
| [Wayland 入口](userpatches/customize-image-host.sh)与[会话配置](userpatches/a7a-kde/wayland.sh) | 优先按设备路径选择显示引擎，使用软件光标，SDDM 登录界面使用 QPainter。 |
| [显示扩展](userpatches/extensions/a7a-display.sh) | 加入 `cma=128M`，将 PowerVR 固件放进 initramfs，配置 CPUFreq 自动加载，为新用户安装 QPainter 配置。 |
| [CPU 保护服务](userpatches/a7a-kde/a7a-cpu-guard.service) | 仅当服务启动时 policy6 的实测值为 26000 kHz，才把 UID 1000 限制到 CPU0–5。修复时钟的是 `0235`。 |
| [构建机 QEMU 扩展](userpatches/extensions/a7a-build-qemu.sh) | 处理旧 binfmt 环境中 `systemd-sysusers` 锁定账户文件失败的问题。只在打包期间临时使用。 |

[原 Image 重建脚本](userpatches/a7a-cpu/build-image.sh)保留了当时的内核摘要、工作目录及 `cache/a7a-host/run` 依赖。普通 Armbian 构建无需运行它。

## 1. 准备独立的补丁目录

在本文件夹打开 Bash。下方假定 `armbian-build` 与 A733_Mainline 仓库同级。[prepare.sh](prepare.sh) 会按 [SHA256SUMS](SHA256SUMS) 校验文件，生成一份新副本并输出绝对路径。目标已存在时直接退出。使用副本可以让 Armbian 补齐默认模板，保留原始补丁目录。

```bash
set -e
ARMBIAN="$(realpath ../../armbian-build)"
UP="$(./prepare.sh ../../userpatches-a7a)"
```

如果需要同时加入加速补丁，将上面最后一行换成下面这行。

```bash
UP="$(./prepare.sh --with-accelerators ../../userpatches-a7a-accel)"
```

可选组包含 PowerVR 固件声明（`0236`）、Cedrus 时钟、解码器和设备树（`0237–0239`）、etnaviv VIP9000 支持（`0240`）。配套的 `linux-sun60iw2-edge.config` 由 `a733-hardware-acceleration/integration/edge.py stage` 生成。选择这组后不用再执行该命令。Mesa 和 FFmpeg 用户态补丁仍由各自项目管理。

## 2. 交给 Armbian 构建

在同一 Bash 会话中运行。Armbian 只读取本次指定的 `USERPATCHES_PATH`，不会自动合并原来的 `userpatches`。

```bash
cd "$ARMBIAN"
opts=(BOARD=radxa-cubie-a7a BRANCH=edge RELEASE=trixie KERNELBRANCH=tag:v7.3.9
      KERNEL_CONFIGURE=no USERPATCHES_PATH="$UP")
./compile.sh kernel "${opts[@]}"
```

仅构建内核不会执行制镜钩子。需要 KDE 桌面时，使用上面的 `opts` 参数构建整盘镜像。

```bash
./compile.sh build "${opts[@]}" BUILD_DESKTOP=yes BUILD_MINIMAL=no A7A_KDE=yes \
  DESKTOP_ENVIRONMENT=kde-plasma DESKTOP_TIER=minimal \
  ENABLE_EXTENSIONS=a7a-kde,a7a-display
```

如果旧构建机出现 `Failed to take /etc/passwd lock: Invalid argument`，将扩展列表改为 `ENABLE_EXTENSIONS=a7a-build-qemu,a7a-kde,a7a-display`。该扩展需要目标根文件系统中已有 `/usr/bin/qemu-aarch64`。原构建使用 `AIC8800_VERSION=5.0+git20260123.5f7be68d-12`，软件源中的版本可能变化。

## 3. 如何核对结果

原板端记录中，CPU-B 父时钟恢复为 `pll-cpu-b`，12 档 OPP 升降共 24 次均匹配目标频率。系统预留了 128 MiB CMA，并在启动时加载 `rogue_36.56.104.183_v1.fw`。KWin 使用 QPainter 软件合成。PowerVR 离屏渲染通过，该会话中的原生 Wayland Vulkan 窗口呈现仍然失败。

这些结论对应当时修正后的 SD 卡。工作站中的旧整盘镜像早于板端修复。可选组另做了源码补丁重放检查。实际运行时可用下面的命令查看。

```bash
sudo cat /sys/kernel/debug/clk/cpu-b/clk_parent
cat /sys/devices/system/cpu/cpufreq/policy6/cpuinfo_cur_freq
grep '^Cma' /proc/meminfo
sudo dmesg | grep -E 'CPU-B clock|powervr.*loaded firmware'
# 在 Plasma 会话的终端中执行
a7a-gpu-check
```

后续构建如要切回原配置，移除本次的 `USERPATCHES_PATH` 和 A7A 桌面选项即可。
