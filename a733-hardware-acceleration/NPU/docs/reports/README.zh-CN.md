# Cubie A7A 的 NPU 设备识别记录

[English](README.md) · **简体中文** · [NPU 部署](../README.zh-CN.md) · [图形报告](../../../GPU/docs/reports/README.zh-CN.md)

**2026 年 12 月 15 日，Linux 通过 etnaviv 暴露了 A733 的 NPU，另有独立的 PowerVR 图形设备。** 当时使用 R9 Debian 13 KDE、`7.3.8-a733-gpu1` 和 Mesa `26.1.6-1~bpo13+1`。[设备探测](../../../GPU/docs/reports/evidence/kwin-7.3.8/probe.txt)与[后续启动快照](../../../integration/docs/evidence/r9-boot/board-status.txt)记录的对应关系一致。

| 驱动 | 当次节点 | 用途 |
|---|---|---|
| `sun4i-drm` | `card0`、`card0-HDMI-A-1` | 显示控制器和 HDMI 扫描输出 |
| `powervr` | `card1`、`renderD128` | BXM-4-64 图形渲染 |
| `etnaviv` | `card2`、`renderD129` | VIP9000Nano-DI，识别为 GC9000 rev 9202 |

DRM 编号受探测顺序影响。[进程采样](../../../GPU/docs/reports/evidence/kwin-7.3.8/soak-drm.txt)中，KWin 打开 `card0` 负责显示，打开 `renderD128` 负责渲染，两个图形客户端也使用 `renderD128`。仅凭系统中出现第二个渲染节点，无法判断某个任务在哪个设备上运行。

## 为什么登录界面会出现 GC9000

断电重启后，[SDDM 会话日志](../../../GPU/docs/reports/evidence/plasma-7.3.8/cold-boot.txt)同时记录了 `Class=greeter`、HDMI 75 Hz 和 `OpenGL renderer string: Vivante GC9000 rev 9202`。这说明当次登录界面的渲染器选择落在 GC9000。显示器仍然黑屏，采样中的 `drmPrimeFDToHandle` 错误计数为零。仅凭这份记录无法确定黑屏原因。

在另一次启动中选择设备前，可以先检查各个渲染节点的驱动符号链接。

```bash
for node in /sys/class/drm/renderD*; do
  [ -e "$node/device/driver" ] || continue
  printf '%s  ' "${node##*/}"
  readlink -f "$node/device/driver"
done
```

## 记录能说明什么

这些观察覆盖驱动绑定和设备选择。当前的 [Edge 补丁 0240](../../patches/linux/0240-drm-etnaviv-a733-vip9000-pdmode.patch) 在另一版内核上增加 MMU 配置、NN 命令提交和完成处理。7.3.8 的记录早于这项修改。

判断模型推理时，按 [Teflon 部署步骤](../README.zh-CN.md)记录模型、委派给后端的算子分区、etnaviv 命令提交与完成情况，以及和 CPU 基准的输出对比。具备这些数据后，才能把相应算子的执行时间归到 NPU。图形报告中的帧率只描述图形负载。

[图形日志校验值](../../../GPU/docs/reports/evidence/SHA256SUMS) · [启动日志校验值](../../../integration/docs/evidence/SHA256SUMS)
