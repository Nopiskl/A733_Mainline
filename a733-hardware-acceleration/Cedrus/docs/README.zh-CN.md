# A733 Cedrus 解码部署

[English](README.md) · **简体中文** · [X733MHN 解码实机报告](reports/README.zh-CN.md)

[返回项目入口](../../README.zh-CN.md) · [图形与共享 Mesa](../../GPU/docs/README.zh-CN.md) · [推理](../../NPU/docs/README.zh-CN.md)

目标为 A7A 的 `VE_DEC → Cedrus → V4L2 Request → FFmpeg`。先用 H.264 High 和 HEVC Main 8-bit 码流。读回 NV12 可以独立于显示和桌面完成。`drm_prime` 是 FFmpeg 的硬件帧表示，使用它无需启动合成器。

## 1. 内核补丁

以 [MiniMyth2 的 A733 系列](https://github.com/warpme/minimyth2/commit/dc5fbb4bcef84b10bbbb4eeca9ea90e6859466cb) 为基础，按 [Linux 7.3 配方](https://github.com/warpme/minimyth2/blob/8a7490696f697b42409bf7ada8cc8a80afda876c/script/kernel/linux-7.3/Makefile) 的依赖拆分。按 [linux.series](../../integration/edge/linux.series) 顺序应用。

| 文件 | 对应作者补丁 | 针对 Edge 的处理 |
|---|---|---|
| [0237](../patches/linux/0237-clk-sunxi-ng-a733-chain-ve-dec-gates.patch) | `6055` | 将 `bus-ve-dec0` 和 `mbus-ve-dec0` 分别接到解码 AHB 和 MBUS 主门控，保留原来的编码时钟 |
| [0238](../patches/linux/0238-media-cedrus-add-a733-decoder.patch) | `6057` | 添加 A733 variant，恢复时钟后及 watchdog 成功复位后脉冲 `VE + 0x804` 的 bit 0、4。保留 DT 指定的时钟频率。能力位限于 7.3.9 已有实现，省去 MiniMyth2 额外的 VC-1、VP9 等依赖 |
| [0239](../patches/linux/0239-arm64-dts-allwinner-a733-a7a-ve-dec.patch) | `6212` | SoC 描述 `video-codec@1c0e000`，板级 `&ve_dec` 启用。加入 DT binding、SPI 49、`PD_VE_DEC`、PLL_VE0 和 600 MHz 模块时钟 |

**SRAM 的两个引用**　`allwinner,sram = <&ve_sram 1>, <&de2_sram 1>` 交给同一个 SYS_CFG 控制器。Linux 7.3.9 的 `sunxi_sram_claim()` 已有多条目遍历。这里分别处理 `0x00[0]` 和 `0x04[24]`，Armbian 为 NPU 设置的 `0x08[1]` 独立保留。作者沿用 A523 地址描述区段，两个 phandle 仅表明要操作两个选择字段，无法据此确定物理 SRAM 的数量或容量。

[Edge 配置片段](../config/edge.fragment) 打开 `VIDEO_SUNXI=y`、`VIDEO_SUNXI_CEDRUS=m`，把默认 CMA 调到 128 MiB。启动参数 `cma=` 可覆盖该值。检查 `olddefconfig` 的最终结果，确认 `VIDEO_DEV`、`MEDIA_CONTROLLER`、`V4L2_MEM2MEM_DEV`、`VIDEOBUF2_DMA_CONTIG`、`SUNXI_SRAM` 和 `SUN55I_PCK600` 已生效。

## 2. FFmpeg 9.0

按[公共步骤](../../README.zh-CN.md)应用 [ffmpeg.series](../../integration/edge/ffmpeg.series)。沿用本机 BSP 工程选择的 [MiniMyth2 FFmpeg 配方](https://github.com/warpme/minimyth2/tree/7cf81fc7b682ec8852ce031cc1d64ee2878d7147/script/lib/ffmpeg9.0) 中 `0001–0013` 和 `0173`。`0001`、`0005` 已按正式版 `configure` 刷新上下文。`0173` 将 CAPTURE 队列的错误标志传给 FFmpeg。

下例从 `a733-hardware-acceleration/` 运行。准备 `libdrm-dev`、`libudev-dev`、`pkg-config` 和含无状态 H.264、HEVC 控件的 Linux UAPI 头文件。交叉编译时可用 `make ARCH=arm64 headers_install` 导出目标头文件。

```bash
set -e
A733=$PWD
mapfile -t args < Cedrus/config/ffmpeg-request.args
(
  cd out/src/ffmpeg-9.0
  ./configure "${args[@]}"
  grep -Fx '#define CONFIG_H264_V4L2REQUEST_HWACCEL 1' config_components.h
  grep -Fx '#define CONFIG_HEVC_V4L2REQUEST_HWACCEL 1' config_components.h
  make -j"$(nproc)" ffmpeg
)
install -Dm755 out/src/ffmpeg-9.0/ffmpeg "$A733/out/ffmpeg-root/opt/a733/bin/ffmpeg-request"
```

将 `out/ffmpeg-root/` 的内容装入目标根目录。这个[精简配置](../config/ffmpeg-request.args) 面向裸码流、IVF 和 rawvideo，系统 FFmpeg 可继续用于容器解封装和软件参考。普通 `h264_v4l2m2m` 和厂商 CedarC 使用不同接口。

## 3. 使用解码器

安装 `v4l-utils`，按驱动名识别媒体设备。使用一份本地 `sample.h264`，需要读写对应的 `/dev/media*` 和 `/dev/video*` 节点。切换 HEVC 时使用 `.hevc` 裸流。

```bash
set -e
v4l2-ctl --list-devices
/opt/a733/bin/ffmpeg-request -hwaccels | grep v4l2request
/opt/a733/bin/ffmpeg-request -nostdin -loglevel verbose -xerror -threads 1 \
  -hwaccel v4l2request -hwaccel_output_format drm_prime -i sample.h264 \
  -vf hwdownload,format=nv12 -fps_mode passthrough -pix_fmt nv12 -f rawvideo hw.nv12
/usr/bin/ffmpeg -nostdin -v error -threads 1 -i sample.h264 \
  -vsync 0 -pix_fmt nv12 -f rawvideo sw.nv12
test -s hw.nv12
cmp hw.nv12 sw.nv12
```

检查日志中的 `Using V4L2 media driver cedrus` 和 CAPTURE 错误。接入 GPU 时去掉 `hwdownload`，传递 DMA-BUF fd、各平面的 stride 和 offset、fourcc、modifier、裁剪、色彩信息及 PTS。消费者释放引用后再回收缓冲区。

## 4. 与本机 6.6 BSP 的边界

BSP 移植参考 [cedrus/README-BSP.md](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/README-BSP.md) 和 [bsp-platform.patch](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp-platform.patch)。其中 `bsp_cedrus/` 的运行时电源引用覆盖打开设备到释放队列的过程，条件包括 A733 和 IOMMU。上述 Edge DT 使用 MiniMyth2 的资源描述，未挂接 BSP IOMMU。这里保留主线的电源管理周期。BSP 的 `1c0e000.ve`、`board-cedrus.dts`、boot 镜像和 X733MHN 模块均留在原工程。
