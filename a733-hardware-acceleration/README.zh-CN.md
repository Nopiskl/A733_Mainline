# Radxa Cubie A7A · A733 开源加速补丁

[English](README.md) · **简体中文**

面向 Armbian `radxa-cubie-a7a`、`BRANCH=edge`、Debian 13 Trixie。先在构建机生成内核补丁目录，再按需要构建 Mesa 和 FFmpeg。解码可以独立部署，GPU 和 NPU 共用一份 Mesa 源码。

| 组件 | Armbian 已有内容 | 本目录的增量 |
|---|---|---|
| [GPU 部署](GPU/docs/README.zh-CN.md) | BXM、供电、时钟、HDMI、PowerVR DRM | `0236` 固件声明、Mesa 的 DMA-BUF 平面偏移处理 |
| [Cedrus 部署](Cedrus/docs/README.zh-CN.md) | CCU、PCK600、SRAM 多条目申请和通用 Cedrus | `0237–0239` 解码门控、VCU、A7A 设备树和绑定，媒体配置，FFmpeg Request |
| [NPU 部署](NPU/docs/README.zh-CN.md) | `0230–0234` 中的 NPU SRAM、AHB、复位、DT 和 GC9000 硬件表 | `0240` MMUv2、命令提交及完成同步，Mesa etnaviv 和 Teflon |

## 实机报告

| 记录 | 测试平台 | 主要内容 |
|---|---|---|
| [启动与 CPU 调频](integration/docs/README.zh-CN.md) | Cubie A7A，R9 引导及 Armbian Edge | 单次启动、恢复菜单、Cortex-A76 父时钟及 12 档 OPP |
| [GPU 与桌面](GPU/docs/reports/README.zh-CN.md) | Cubie A7A，6.6.98、7.3.8、7.3.9 | 厂商基线、10 分钟并发渲染、KMS 截图、Plasma 与 QPainter 对照 |
| [Cedrus 解码](Cedrus/docs/reports/README.zh-CN.md) | X733MHN AIC8800，BSP 6.6.98 | 电源管理对照、10 轮像素比对、Request 跟踪和原厂系统恢复 |
| [NPU 设备识别](NPU/docs/reports/README.zh-CN.md) | Cubie A7A，7.3.8 | etnaviv 绑定、GC9000 识别及 KWin 设备选择 |

请按报告中的板型、内核及用户态版本解读结果。图形记录使用 Mesa 26.1.6，本指南构建 26.1.7。X733MHN 的解码结果对应 6.6 BSP。

各报告均链接到对应日志或截图，NPU 和 GPU 共用同一组设备记录。可在本目录执行以下命令，校验收录的文件。

```bash
for dir in GPU/docs/reports/evidence Cedrus/docs/reports/evidence integration/docs/evidence; do
  (cd "$dir" && sha256sum --quiet -c SHA256SUMS) || exit 1
done
```

## 1. 生成 Armbian 配置

在本目录执行。需要 Python 3.8+、Git 和 GNU coreutils。默认从与 A733_Mainline 仓库同级的 `armbian-build` 读取基础配置。参考 [Armbian 3f4972ab](https://github.com/armbian/build/tree/3f4972ab998a51c0fb169a6ca4d350bc26c6555f) 的 [板型](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/boards/radxa-cubie-a7a.csc) 和 [系列配置](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/sources/families/sun60iw2.conf)。固定 Linux [v7.3.9](https://github.com/gregkh/linux/tree/d88db0afbbce4f1e9d73fcd16ec4ed872b6a5bc5)，以免默认的 `linux-7.3.y` 随时间变化。

```bash
set -e
A733=$PWD
ARMBIAN=$(realpath ../../armbian-build)
UP="$A733/out/userpatches-edge"
```

需要同时加入 CPU-B 调频补丁 `0235` 和 KDE 扩展时，在下一步之前执行以下可选命令。[本地补丁目录](../armbian-build-patch/README.zh-CN.md)提供这组配置。Armbian 只读取本次指定的 `USERPATCHES_PATH`。

```bash
mkdir -p "$A733/out"
UP="$(../armbian-build-patch/prepare.sh "$A733/out/userpatches-kde")"
```

然后生成补丁目录并编译内核。

```bash
python3 integration/edge.py stage "$UP" --armbian "$ARMBIAN"
(
  cd "$ARMBIAN"
  ./compile.sh kernel BOARD=radxa-cubie-a7a BRANCH=edge RELEASE=trixie \
    KERNELBRANCH=tag:v7.3.9 KERNEL_CONFIGURE=no USERPATCHES_PATH="$UP"
)
```

[edge.py](integration/edge.py) 校验 237 个 Armbian 基础补丁及 Edge 配置，按 [linux.series](integration/edge/linux.series) 复制 5 个增量到 `$UP/kernel/archive/sun60iw2-7.3/`。三个 `config/edge.fragment` 合并成 `$UP/linux-sun60iw2-edge.config`。同内容可重复生成，冲突时保留原文件。构建产物在 Armbian 的 `output/debs/`。将同一构建的内核、模块和 DTB 配套安装。A7A 使用 `allwinner/sun60i-a733-cubie-a7a.dtb`。

## 2. 对已有源码应用补丁

| 目标 | 输入目录 | 顺序 |
|---|---|---|
| `linux` | 已应用 Armbian `sun60iw2-7.3` 基础系列的 Linux 7.3.9 | [5 个内核补丁](integration/edge/linux.series) |
| `mesa` | [Mesa 26.1.7](https://archive.mesa3d.org/mesa-26.1.7.tar.xz) 解包目录 | [PowerVR 和 etnaviv 共 20 个补丁](integration/edge/mesa.series) |
| `ffmpeg` | [FFmpeg 9.0](https://ffmpeg.org/releases/ffmpeg-9.0.tar.xz) 解包目录 | [14 个 Request 补丁](integration/edge/ffmpeg.series) |

`check` 在临时目录按顺序重放修改，`apply` 先执行相同检查再修改指定的源码。每份源码仅执行一次 `apply`。如果使用上面的 `stage` 和 Armbian 构建，内核补丁已交给框架处理，跳过手工 `apply linux`。

```bash
# 独立内核树示例。LINUX 指向已应用 Armbian 基础系列的源码副本。
set -e
: "${LINUX:?指定独立内核树}" "${UP:?指定 stage 输出目录}"
test -s "$UP/linux-sun60iw2-edge.config"
test ! -e "$LINUX/.config"
python3 integration/edge.py check linux "$LINUX"
python3 integration/edge.py apply linux "$LINUX"
cp "$UP/linux-sun60iw2-edge.config" "$LINUX/.config"
make -C "$LINUX" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
make -C "$LINUX" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- -j"$(nproc)" \
  Image modules allwinner/sun60i-a733-cubie-a7a.dtb
```

## 3. 用户态源码

在本目录运行。可按模块只下载其中一项。GPU 与 NPU 只运行一次 `apply mesa`。内核构建命令不会替换发行版 Mesa 或 FFmpeg。

```bash
set -e
A733=$PWD
mkdir -p out/src
(
  cd out/src
  curl -fLO https://archive.mesa3d.org/mesa-26.1.7.tar.xz
  curl -fLO https://ffmpeg.org/releases/ffmpeg-9.0.tar.xz
  echo '25e0a669e6638c3563e7be32a0a09f1888317e6eed0d047dc41d49dc8de26c7d  mesa-26.1.7.tar.xz' | sha256sum -c -
  echo '7f607a00dd0d28a729d5a4811205812eef01cf6ef6155025febb6f36a9062d52  ffmpeg-9.0.tar.xz' | sha256sum -c -
  tar xf mesa-26.1.7.tar.xz
  tar xf ffmpeg-9.0.tar.xz
)
python3 integration/edge.py apply mesa out/src/mesa-26.1.7
python3 integration/edge.py apply ffmpeg out/src/ffmpeg-9.0
```

继续阅读 [Mesa 构建](GPU/docs/README.zh-CN.md)、[FFmpeg 构建](Cedrus/docs/README.zh-CN.md) 和 [Teflon 加载](NPU/docs/README.zh-CN.md)。模块指南中的用户态构建示例使用 ARM64 原生环境。在 x86_64 交叉构建时，Meson 需要 ARM64 cross file，FFmpeg 需要目标 sysroot 以及目标架构的 pkg-config 路径。

## 4. 版本与回退

- 新增量由 [校验清单](integration/edge/sha256sums) 管理。运行 `sha256sum --quiet -c integration/edge/sha256sums` 检查文件。
- 切回原 `USERPATCHES_PATH` 可恢复原构建配置。保留原系统介质，试用另一张 SD 卡。切换内核时同步切换 DTB、模块及 initramfs。使用独立前缀部署用户态时，移除进程的环境覆盖即可恢复系统库。
- [integration/sources.lock](integration/sources.lock)、[旧系列](integration/patches/linux/series)、`integration/boot/` 和 `GPU/config/arm64-gpu.fragment` 专供 R9 引导加 Linux 7.3.8。其 `0235` 调整 BL31 保留区，与 Armbian 的 CPU 补丁同号。两条构建路径分开使用。
- 全志 6.6 BSP 的设备树、私有驱动和启动镜像属于独立平台。对应的 Cedrus 回移见 [Allwinner_Drivers](https://github.com/Nopiskl/Allwinner_Drivers/tree/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733)。

旧 R9 重放脚本按本目录的相对路径定位依赖。复现时按 [sources.lock](integration/sources.lock) 的版本分别准备 `A733_Mainline/armbian-build` 和 `A733_Mainline/linux-7.3.8`。Edge 流程使用与 A733_Mainline 同级的 Armbian 仓库。
