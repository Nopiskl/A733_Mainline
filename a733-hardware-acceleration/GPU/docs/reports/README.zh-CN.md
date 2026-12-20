# Cubie A7A 图形与桌面实机记录

[English](README.md) · **简体中文** · [GPU 部署](../README.zh-CN.md) · [启动与 CPU 时钟](../../../integration/docs/README.zh-CN.md)

**在独立 KWin 会话里，PowerVR 同时完成了 Vulkan 和 GLES 渲染。** 进程打开的设备、渲染器名称、像素回读和下方的 KMS 截图可以相互印证。另一次 Armbian 桌面对照中，1080p60 下使用 QPainter 和 100% 缩放时操作最流畅。

| 日期 | 内核和环境 | 记录范围 |
|---|---|---|
| 2026-12-15 | R9 `6.6.98-8-aw2511` | 原厂 GLES 与 Vulkan 基线 |
| 2026-12-15 | `7.3.8-a733-gpu1`，R9 引导链和 Debian 13 KDE | KWin 双窗口并行渲染、短时 Plasma 会话和独立的冷启动记录 |
| 2026-12-16 | Armbian `7.3.9-edge-sun60iw2`，Debian 13，Plasma 6.3.6 | 固件加载、CMA 余量、合成器对照和离屏渲染 |

开源驱动测试使用 Mesa `26.1.6-1~bpo13+1`。[当前构建配方](../../../integration/edge/mesa.args) 使用 Mesa 26.1.7。测试时还没有引入当前的 DMA-BUF 平面偏移补丁。

## 1. 如何确认谁在渲染

[R9 设备探测](evidence/r9/probe.txt) 显示原厂内核使用 `pvrsrvkm`。[原厂基线](evidence/r9/gpu-baseline.txt) 在 BXM-4-64 上报告 GLES 3.2，厂商 Vulkan 方块程序跑完 120 帧正常退出。在同一内核上只选开源 Mesa ICD，会在枚举设备时失败。

7.3.8 的[探测记录](evidence/kwin-7.3.8/probe.txt) 显示，`card0` 对应 `sun4i-drm`，`renderD128` 对应 `powervr`，`renderD129` 对应 `etnaviv`。`rogue_36.56.104.183_v1.fw` 来自该内核版本专用的 updates 目录，内核报告 build 6852738 OS。原厂同名文件的摘要不同。

[库选择对照](evidence/kwin-7.3.8/defaults.txt) 解释了为什么只换内核还不够。按 R9 默认搜索顺序会加载 Mesa 24.0.1 的 softpipe，探测程序识别出软件渲染并返回 2。切到 Debian 库后，Mesa 还需要 `PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1`。满足这两个条件后，去掉两项强制指定 Zink 的设置，自动选择 Zink 也能通过 30 帧检查。

## 2. 7.3.8 的独立 KWin 会话

| 检查项 | 观察结果 |
|---|---|
| [Vulkan 设备](evidence/kwin-7.3.8/vulkan.txt)和 [Wayland 方块](evidence/kwin-7.3.8/wayland-180.txt) | `DRIVER_ID_IMAGINATION_OPEN_SOURCE_MESA`，API 1.2.354，BXM-4-64 MC1。单独跑 180 帧返回 0。Mesa 输出了 Vulkan 一致性警告。 |
| [GLES 像素](evidence/kwin-7.3.8/egl-pixels.txt) | Zink，GLES 2.0，300 帧全部通过。每帧在 64×64 蓝色背景上交替画红色和绿色三角形，分别回读三角形内外各一点。 |
| [KWin 与 KMS](evidence/kwin-7.3.8/kwin-drm.txt) | Zink OpenGL 2.1，HDMI-A-1 为 1920×1080、60 Hz，缩放后桌面逻辑尺寸为 1670×939。 |
| [进程与设备](evidence/kwin-7.3.8/soak-drm.txt) | KWin、vkcube 和 es2gears_wayland 都打开了 PowerVR 渲染节点并加载 `libvulkan_powervr_mesa.so`。 |

第一次运行约五分钟后桌面锁屏，GLES 停止推进，会话结束时 vkcube 返回 134。这次数据不计入统计。第二次只在独立测试会话内禁用了锁屏。

[第二次记录](evidence/kwin-7.3.8/summary.txt) 从 UTC 11:01:02 到 11:11:06，共 604 秒。两个客户端都在设定的 600 秒时限到达后由 `timeout` 结束，状态码为 124。期间[内核日志](evidence/kwin-7.3.8/kernel.txt) 中没有 GPU 超时、复位、IOMMU 故障或 DRM 错误。

- Vulkan 客户端调用了 12,820 次 `wl_surface.commit`。这个协议计数也包含窗口操作。
- GLES 在 119 个完整统计区间内共报告 12,779 帧，累计 595.2 秒。双窗口并行且开启协议跟踪时约为 21.47 FPS。
- 60 次采样中，GPU 频率最高 1008 MHz，各可读温区的最高值为 43.4 °C。

![KMS 帧缓冲中左侧为 Vulkan 方块，右侧为 GLES 齿轮](evidence/kwin-7.3.8/hdmi-380s.png)

*约第 380 秒的帧缓冲回读。* 截图工具没有等待垂直消隐。第 362 秒的另一张截图曾出现水平断层，仅凭回读无法判断显示器上是否能看到撕裂。可参阅[探测与截图工具源码](../../tests/)。

## 3. R9 上的 Plasma 登录和冷启动

[R9 切换脚本](../../desktop/install-mesa.sh) 移除了厂商 X Server 包与 IMG DKMS 模块，恢复 Debian 管理的会话与 Xorg 文件，保留系统 KWin 可执行文件。会话启用 PowerVR 的驱动开关，并用 `KWIN_DRM_DEVICES` 选择显示控制器。

通过一次性 SDDM 自动登录进入[完整 Plasma 会话](evidence/plasma-7.3.8/desktop-before-reboot.txt)。KWin 和 Plasma Shell 使用 PowerVR 节点，GLX 报告已启用加速。[会话检查](evidence/plasma-7.3.8/session-checks-before-reboot.txt) 记录了 30 帧 EGL 校验通过、两个服务重启次数均为零、正常注销。最初的[登录界面](evidence/plasma-7.3.8/greeter.txt) 反复报 `drmPrimeFDToHandle` 错误，短时登录后的合成器日志中没有出现相同错误。

热重启后 SSH 没有恢复。断电重上后，[冷启动日志](evidence/plasma-7.3.8/cold-boot.txt) 显示登录界面选中 Vivante GC9000，输出为 1080p75，显示器黑屏。将登录界面切换到 QPainter 后，[状态记录](../../../integration/docs/evidence/r9-boot/board-status.txt) 显示登录界面运行中，PRIME 警告为零。这次检查只覆盖登录界面。两次启动之间有多个条件变化，日志不足以确定黑屏的单一原因。

## 4. Armbian Edge 7.3.9 桌面对照

[Armbian 原始记录节选](evidence/armbian-7.3.9/board-results.zh-CN.txt) 记载了 SD 卡上的调整过程。早期启动缺少固件，GPU 探测返回 `-2`。重新绑定 GPU 并切换到 60 Hz 后恢复信号。当 32 MiB CMA 池只剩 1,796 KiB 时，KWin 记录了 732 次 `CREATE_DUMB` 失败和 366 次交换链缓冲区分配失败。单个 1080p 的 32 位缓冲区就需要 8,294,400 字节。

增加固件钩子、重建 initrd 和 uInitrd 并设置 `cma=128M` 后，固件可以自动加载，分配错误消失。KWin 仍记录了 13 次主线程停顿。当时 CPU6 和 CPU7 还在 26 MHz 运行。下表数据采集于 [CPU 时钟修复](../../../integration/docs/README.zh-CN.md) 之前。

| KWin 后端 | 缩放 | 每秒回调次数 | 间隔中位数 | P95 | 最大间隔 |
|---|---:|---:|---:|---:|---:|
| Zink + PowerVR | 115% | 4.09 | 240.2 ms | 281.8 ms | 282.8 ms |
| QPainter | 115% | 54.47 | 16.7 ms | 28.9 ms | 167.3 ms |
| QPainter | 100% | 59.73 | 16.7 ms | 17.2 ms | 18.7 ms |

每组用 GTK 3 Wayland 进度条动画测量 10 秒，丢弃第一秒。数据表示应用收到的帧时钟回调，不能直接换算成 HDMI 刷新率、客户端渲染帧率或 3D 吞吐量。现场反馈确认 QPainter 配合 100% 缩放时鼠标移动和窗口拖动正常。

此前的 [7.3.8 Wayland 全局接口列表](evidence/kwin-7.3.8/wayland.txt)中有第 4 版 `zwp_linux_dmabuf_v1`。7.3.9 的软件合成会话公布了 `wl_shm`，没有公布 linux-dmabuf。PowerVR 的 Wayland 方块程序创建交换链失败，Wayland EGL 显示 llvmpipe。离屏 PowerVR/Zink 在 64×64 目标上的四组清屏与 RGBA 回读均通过。这解释了为什么 GPU 离屏测试能通过，同时原生 Wayland 窗口仍可能创建失败。

[证据文件校验值](evidence/SHA256SUMS) · [NPU 设备识别](../../../NPU/docs/reports/README.zh-CN.md)
