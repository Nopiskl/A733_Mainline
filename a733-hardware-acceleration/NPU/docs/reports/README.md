# Cubie A7A NPU device identification

**English** · [简体中文](README.zh-CN.md) · [NPU deployment](../README.md) · [Graphics report](../../../GPU/docs/reports/README.md)

**On 15 December 2026, Linux exposed the A733 NPU through etnaviv alongside a separate PowerVR graphics device.** The R9 Debian 13 KDE installation ran `7.3.8-a733-gpu1` and Mesa `26.1.6-1~bpo13+1`. The [device probe](../../../GPU/docs/reports/evidence/kwin-7.3.8/probe.txt) and [later boot snapshot](../../../integration/docs/evidence/r9-boot/board-status.txt) agree on the device mapping.

| Driver | Nodes in these logs | Role |
|---|---|---|
| `sun4i-drm` | `card0`, `card0-HDMI-A-1` | Display controller and HDMI scanout |
| `powervr` | `card1`, `renderD128` | BXM-4-64 graphics |
| `etnaviv` | `card2`, `renderD129` | VIP9000Nano-DI, identified as GC9000 rev 9202 |

DRM numbers reflect probe order. The [process sample](../../../GPU/docs/reports/evidence/kwin-7.3.8/soak-drm.txt) shows why this matters. KWin opened `card0` for display and `renderD128` for graphics. Both graphics clients used `renderD128`. Seeing a second render node alone tells us nothing about where a particular workload ran.

## How GC9000 appeared in the greeter

After a power cycle the [SDDM session log](../../../GPU/docs/reports/evidence/plasma-7.3.8/cold-boot.txt) recorded `Class=greeter`, HDMI at 75 Hz and `OpenGL renderer string: Vivante GC9000 rev 9202`. This identifies the renderer selected by that greeter. The monitor stayed black. The sample also reported zero `drmPrimeFDToHandle` errors. The record cannot isolate the cause of the black screen.

To identify devices on a different boot, resolve the driver symlink for each render node before selecting it.

```bash
for node in /sys/class/drm/renderD*; do
  [ -e "$node/device/driver" ] || continue
  printf '%s  ' "${node##*/}"
  readlink -f "$node/device/driver"
done
```

## Scope of the evidence

These observations cover driver binding and device selection. The current [Edge patch 0240](../../patches/linux/0240-drm-etnaviv-a733-vip9000-pdmode.patch) adds MMU configuration, NN command submission and completion handling on a different kernel base. The 7.3.8 records predate it.

For inference, use the [Teflon procedure](../README.md) and record the model, delegated operator partitions, etnaviv submissions and completions, and output comparison against the CPU. Only then can the runtime of those operators be attributed to the NPU. The GPU frame rates in the linked report describe graphics workloads only.

[Graphics evidence checksums](../../../GPU/docs/reports/evidence/SHA256SUMS) · [Boot evidence checksums](../../../integration/docs/evidence/SHA256SUMS)
