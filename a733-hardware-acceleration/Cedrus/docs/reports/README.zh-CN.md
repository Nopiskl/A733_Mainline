# X733MHN AIC8800 · Linux 6.6.98 上的 Cedrus 解码实机记录

[English](README.md) · **简体中文** · [A7A Edge 部署](../README.zh-CN.md) · [项目首页](../../../README.zh-CN.md)

**2026 年 12 月 12 日 · 全志 A733 · Debian 11。** 在修正后的 6.6 BSP 上，H.264 Baseline、H.264 High、HEVC Main 8-bit 和 VP8 十轮输出均与软件解码逐字节一致。MPEG-2 的硬件输出可重复，与软件参考有少量差异。测试从视频引擎 VE 一直核对到 NV12 像素回读，无需桌面、GPU 或显示控制器。

[逐轮日志与原厂复测](evidence/decode-results.txt) · [H.264 ioctl 压缩跟踪](evidence/h264-request.strace.gz) · [校验值](evidence/SHA256SUMS) · [BSP 中文原始报告](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/docs/A733_Cedrus_解码验证.md)

## 1. 固定开发板和根文件系统

| 启动顺序 | 内核 | 解码路径 |
|---|---|---|
| 原厂基线 | `6.6.98 #2` | 全志 OMX 和 `/dev/cedar_dev` |
| 回移首版 | `6.6.98-cedrus-test #3` | 将 MiniMyth2 的修改适配到 6.6，使用带 V4L2 Request 的 FFmpeg 9.0 |
| 回移修正版 | `6.6.98-cedrus-test #4` | 为使用 IOMMU 的 VE 增加运行时电源引用 |
| 恢复原厂 | `6.6.98 #2` | 复测原厂栈并强制执行 Request 解码作为反向对照 |

板上的 eMMC 只有一个标为 `boot` 的 96 MiB 分区。先备份并校验整个分区。测试镜像保留 Android boot header v2、2048 字节页和无 ramdisk 的原始布局。以板上内嵌 DTB 为底，只合入 VE 和 SRAM 的改动。两个测试内核均使用独立于原厂的版本后缀和匹配模块，包括 AIC8800。重启前将每个镜像与分区起始位置实际写入的内容比较。这里描述的启动布局属于 X733MHN。

各阶段共用一份 160×96、12 帧的 H.264 Baseline 码流。原厂 `h264parse → omxh264dec → videoconvert` 输出 276,480 字节 NV12，与软件解码一致，同时 `cedar_dev` 中断由 0 增至 12。原厂内核中的 `/dev/media0` 属于摄像头驱动 `sunxi-vin-media`，Media Request API 处于关闭状态。

## 2. 为什么需要修改首版

两个版本都以 [MiniMyth2](https://github.com/warpme/minimyth2/commit/dc5fbb4bcef84b10bbbb4eeca9ea90e6859466cb) 的 `6055`、`6057` 和 `6212` 为基础。[BSP 适配](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp-platform.patch)补齐 VE 总线时钟关系，保留板上 IOMMU 映射，启用 Request 支持，并处理同一 SYS_CFG 控制器里的两项 SRAM 选择位 `0x00[0]` 和 `0x04[24]`。两版都在 `VE + 0x804` 执行 VCU 复位。另一个本地文件 `a733_cedrus.patch` 没有参与这次构建。

首版第一次解码小样本通过，反复打开设备后出现偶发错误帧。有一次输出从第 **23,041** 字节开始不同。每帧占 `160 × 96 × 3 / 2 = 23,040` 字节，差异正好出现在第二帧开头。FFmpeg 报告 `0 decode errors`，但出队的 CAPTURE 缓冲区带有 `V4L2_BUF_FLAG_ERROR`。引入 MiniMyth2 的 [FFmpeg 补丁 0173](../../patches/ffmpeg/0173-ffmpeg-v4l2request-report-capture-errors.patch) 后能上报这类错误。像素比较还捕获了没有报错的异常输出。

以下数字来自首版 #3 的终端记录。各组使用相同码流和带错误上报的 FFmpeg，格内为 NV12 与软件参考逐字节相同的次数。下节附带的十轮日志来自修正版 #4。

| #3 的运行时电源策略 | H.264 Baseline | HEVC Main | VP8 |
|---|---:|---:|---:|
| 第一次 `auto` | 1/6 | 2/6 | 4/6 |
| 第一次 `on` | 6/6 | 6/6 | 6/6 |
| 第二次 `auto` | 2/6 | 1/6 | 3/6 |
| 第二次 `on` | 6/6 | 6/6 | 6/6 |
| 每次先等设备休眠，再于打开前上电 | 10/10 | 10/10 | 10/10 |

[原有队列代码](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp_cedrus/cedrus_video.c)在 OUTPUT 开始串流时取得电源引用。FFmpeg 在 **STREAMON 之前**就已经创建并导出了缓冲区。修正版 #4 新增的引用覆盖了更早的这段时间。[探测代码](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp_cedrus/cedrus_hw.c)只在 A733 变体满足 `device_iommu_mapped()` 时启用 `CEDRUS_QUIRK_IOMMU_PM_ON_OPEN`。下面是[打开设备时](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp_cedrus/cedrus.c)取得引用的代码。

```c
if (dev->quirks & CEDRUS_QUIRK_IOMMU_PM_ON_OPEN) {
    ret = pm_runtime_resume_and_get(dev->dev);
    if (ret < 0)
        goto err_free;
}
```

关闭时先释放队列，再归还这份引用。原有串流引用继续与 STREAMOFF 配对。设为 `power/control=auto` 后，仅打开和关闭设备就能观察到 `suspended → active → suspended`。对照结果支持调整上电时机。具体哪个内部寄存器或缓存引发错误帧，现有证据无法确定。这项处理属于 6.6 BSP。

## 3. 修正版的像素对照

[板端脚本](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/docs/verify-decode.sh)先后独立启动 FFmpeg 50 次，**每次**都等 VE 进入运行时休眠。脚本强制选择 `v4l2request` 和 `drm_prime`，检查 Cedrus 驱动名称及 CAPTURE 错误，再通过 `hwdownload,format=nv12` 回读并用 `cmp` 比较。分配高度为 1088 和 368 行的帧分别裁到 1080 和 360 行，按可见区域比较。

| 码流 | 每次帧数 | NV12 字节数 | 十轮对照 |
|---|---:|---:|---|
| H.264 Baseline 160×96 | 12 | 276,480 | 10/10 与软件一致 |
| H.264 High 1920×1080，含 B 帧 | 24 | 74,649,600 | 10/10 与软件一致 |
| HEVC Main 8-bit 640×360，含 B 帧 | 24 | 8,294,400 | 10/10 与软件一致 |
| VP8 320×240 | 24 | 2,764,800 | 10/10 与软件一致 |
| MPEG-2 Main 320×240 | 24 | 2,764,800 | 保留首轮硬件输出，后续九轮与首轮一致 |

**MPEG-2 像素误差。** 在 2,764,800 个 Y、U、V 分量中，19,278 个与软件相差 1，56 个相差 2。最大绝对差为 2，整体 PSNR 为 69.65 dB。

**独立的多 slice 对照。** H.264 High 1280×720、24 FPS，共 240 帧，每帧四个 slice。输出 331,776,000 字节，SHA-256 与软件参考一致，为 `4f63c7be67f0a354172bd902d54d3d13def51e6fd53d48465c9196080c0eb5c0`。

## 4. 沿着 12 帧样本跟踪驱动调用

1. 归档跟踪中打开了 Cedrus 的 `/dev/media0` 和 `/dev/video0`。完成数量查询后，`VIDIOC_CREATE_BUFS` 创建四个 OUTPUT 和六个 CAPTURE 缓冲区。开始串流前，`VIDIOC_EXPBUF` 已导出全部六个 CAPTURE 缓冲区。
2. `MEDIA_IOC_REQUEST_ALLOC` 得到 fd 13–16，各提交三次。两次初始化加十二次逐帧设置，共调用 14 次 `VIDIOC_S_EXT_CTRLS`。两个队列各成功入队和出队十二次。另有 24 次非阻塞 `VIDIOC_DQBUF` 返回 `EAGAIN`，表示当时还没有可取的缓冲区。
3. [cedrus_device_run()](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp_cedrus/cedrus_dec.c)应用控制参数，调用对应编码格式的 setup 和 trigger 函数，VE 中断处理函数完成缓冲区。`1c0e000.ve` 计数从 4092 增至 4104，输出与软件相同。该次跟踪的 CAPTURE 缓冲区均未返回错误标记。
4. FFmpeg 用 `drm_prime` 表达 DMA-BUF 帧描述符，将像素下载到 CPU 内存。跟踪中没有打开 GPU、KMS 或原厂 Cedar 私有设备节点。

## 5. Debian 兼容性与原厂恢复

系统 FFmpeg 4.3.9 缺少 Request 后端。最初通用构建的 FFmpeg 9.0 依赖 `GLIBC_2.33`，后来使用板上 glibc 2.31 的 sysroot 和 BSP 导出的 UAPI 头文件重编独立程序。GStreamer 1.18.4 能枚举无状态解码插件，但 H.264 在 `VIDIOC_G_EXT_CTRLS`、VP8 在 `VIDIOC_S_EXT_CTRLS` 处返回 `EINVAL`，均输出零字节。H.264 插件请求了旧版控制 ID。VP8 日志只能定位到失败的 ioctl。

写回备份后以及再次启动后，整个分区的 SHA-256 均与原始值 `2007ea455ca5f358a1e6b1a0d3ad2a6ad77fbc4d920e95078473f43a10889daf` 一致。原厂驱动恢复。强制走 Request 时返回 218，输出零字节。快速送入短码流时原厂 OMX 曾在流结束前没有输出。放慢输入、使用 AU 对齐并显式转换 YV12 后，原厂中断计数从 12 增至 24。恢复后的 NV12 摘要与最初软件参考和 Cedrus 输出相同，为 `2ed4f7b371ad0c391fbf1e7c2e52387217b7bcdde11afeb2aa36dde1c2917a65`。
