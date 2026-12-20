# Cubie A7A graphics and desktop results

**English** · [简体中文](README.zh-CN.md) · [GPU deployment](../README.md) · [Boot and CPU clocks](../../../integration/docs/README.md)

**PowerVR rendered both Vulkan and GLES in an isolated KWin session.** The strongest evidence is the combination of process file descriptors, the renderer string, pixel readback and the KMS capture below. A separate Armbian desktop comparison found the most responsive configuration for that session at 1080p60 with QPainter and 100% scaling.

| Date | Kernel and environment | What the run establishes |
|---|---|---|
| 2026-12-15 | R9 `6.6.98-8-aw2511` | Vendor GLES and Vulkan baseline |
| 2026-12-15 | `7.3.8-a733-gpu1`, R9 boot chain and Debian 13 KDE | Concurrent rendering in KWin, then a short Plasma session and a separate cold boot |
| 2026-12-16 | Armbian `7.3.9-edge-sun60iw2`, Debian 13, Plasma 6.3.6 | Firmware loading, CMA pressure, compositor comparison and offscreen rendering |

The open driver runs used Mesa `26.1.6-1~bpo13+1`. The [current recipe](../../../integration/edge/mesa.args) targets Mesa 26.1.7. These measurements predate the current DMA-BUF plane offset patch.

## 1. Which stack rendered the frames?

The factory [R9 probe](evidence/r9/probe.txt) identified `pvrsrvkm`. The [vendor baseline](evidence/r9/gpu-baseline.txt) reported GLES 3.2 on BXM-4-64. The 120-frame vendor Vulkan cube exited successfully. Selecting only the open Mesa ICD on that kernel failed at device enumeration.

With 7.3.8, [the probe](evidence/kwin-7.3.8/probe.txt) mapped `card0` to `sun4i-drm`, `renderD128` to `powervr` and `renderD129` to `etnaviv`. Firmware `rogue_36.56.104.183_v1.fw` came from the kernel-specific updates directory. The kernel reported build 6852738 OS. The factory file with the same name had a different digest.

[Library selection tests](evidence/kwin-7.3.8/defaults.txt) explain why changing only the kernel was insufficient. The R9 search path selected Mesa 24.0.1 softpipe. The probe rejected software rendering with exit code 2. Debian Mesa required `PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1`. With that flag and the Debian libraries, automatic Zink selection passed a 30-frame check even after removing both explicit Zink overrides.

## 2. Isolated KWin on 7.3.8

| Check | Observation |
|---|---|
| [Vulkan device](evidence/kwin-7.3.8/vulkan.txt) and [Wayland cube](evidence/kwin-7.3.8/wayland-180.txt) | `DRIVER_ID_IMAGINATION_OPEN_SOURCE_MESA`, API 1.2.354, BXM-4-64 MC1. A separate 180-frame run exited 0. Mesa issued its Vulkan conformance warning. |
| [GLES pixel checks](evidence/kwin-7.3.8/egl-pixels.txt) | Zink, GLES 2.0. All 300 frames passed. Each frame sampled two pixels, inside and outside an alternating red or green triangle on a blue 64×64 target. |
| [KWin and KMS](evidence/kwin-7.3.8/kwin-drm.txt) | Zink OpenGL 2.1, HDMI-A-1 at 1920×1080 and 60 Hz. Scaling gave a 1670×939 logical desktop. |
| [Process and device sample](evidence/kwin-7.3.8/soak-drm.txt) | KWin, vkcube and es2gears_wayland opened the PowerVR render node and loaded `libvulkan_powervr_mesa.so`. |

The first attempt locked the screen after about five minutes. GLES progress stopped and vkcube exited 134 when the session ended. That run was excluded. Screen locking was disabled only for the second isolated session.

The [second run](evidence/kwin-7.3.8/summary.txt) lasted 604 seconds from 11:01:02 to 11:11:06 UTC. Both clients stopped at the configured 600-second limit with `timeout` status 124. The [kernel log](evidence/kwin-7.3.8/kernel.txt) showed no GPU timeout, reset, IOMMU fault or DRM error during the run.

- The Vulkan client made 12,820 `wl_surface.commit` calls. This is a protocol count and includes window operations.
- GLES reported 12,779 frames over 595.2 seconds across 119 complete intervals, about 21.47 FPS with both windows active and protocol tracing enabled.
- Across 60 samples, GPU frequency peaked at 1008 MHz. The highest temperature across readable zones was 43.4 °C.

![Vulkan cube at left and GLES gears at right in the KMS framebuffer](evidence/kwin-7.3.8/hdmi-380s.png)

*Framebuffer readback at about 380 seconds.* The capture tool did not synchronize to vblank. An earlier capture at 362 seconds had a horizontal discontinuity. The readback alone cannot establish whether tearing was visible on the monitor. See the [probe and capture sources](../../tests/).

## 3. Plasma login and cold boot on R9

The [R9 transition](../../desktop/install-mesa.sh) removed the vendor X server package and IMG DKMS module, restored Debian-managed session and Xorg files, and kept the system KWin executable. The session set the PowerVR opt-in and selected the display controller through `KWIN_DRM_DEVICES`.

A one-time SDDM autologin opened a [full Plasma session](evidence/plasma-7.3.8/desktop-before-reboot.txt). KWin and Plasma Shell used the PowerVR node. GLX reported acceleration. The [session checks](evidence/plasma-7.3.8/session-checks-before-reboot.txt) show 30 successful EGL frames, zero restarts for both services and a normal logout. The initial [greeter](evidence/plasma-7.3.8/greeter.txt) had repeated `drmPrimeFDToHandle` errors. The logged-in compositor did not show those messages during the short check.

SSH did not return after a warm reboot. After power cycling, the [cold boot log](evidence/plasma-7.3.8/cold-boot.txt) shows that the greeter selected Vivante GC9000 at 1080p75 while the monitor stayed black. Switching the greeter to QPainter produced [a running greeter with zero PRIME warnings](../../../integration/docs/evidence/r9-boot/board-status.txt). That record covers the greeter only. Several conditions changed between boots, so the logs cannot isolate one cause of the black screen.

## 4. Armbian Edge desktop comparison on 7.3.9

The [excerpt from the Armbian notes in Chinese](evidence/armbian-7.3.9/board-results.zh-CN.txt) describe changes made on the SD card. Missing early firmware caused probe error `-2`. Rebinding the GPU and selecting 60 Hz restored the signal. With only 1,796 KiB free in a 32 MiB CMA pool, KWin logged 732 `CREATE_DUMB` failures and 366 swapchain buffer failures. A 1080p 32-bit buffer alone takes 8,294,400 bytes.

After adding the firmware hook, rebuilding initrd and uInitrd and setting `cma=128M`, firmware loaded automatically and allocation failures disappeared. KWin still reported 13 main thread stalls. CPU6 and CPU7 were running at 26 MHz. The following comparison predates the [CPU clock correction](../../../integration/docs/README.md).

| KWin backend | Scale | Callbacks/s | Median | P95 | Maximum |
|---|---:|---:|---:|---:|---:|
| Zink + PowerVR | 115% | 4.09 | 240.2 ms | 281.8 ms | 282.8 ms |
| QPainter | 115% | 54.47 | 16.7 ms | 28.9 ms | 167.3 ms |
| QPainter | 100% | 59.73 | 16.7 ms | 17.2 ms | 18.7 ms |

Each row measures one 10-second GTK 3 Wayland progress-bar animation with the first second discarded. These are application frame-clock callbacks. HDMI refresh, client rendering rates and 3D throughput are separate measures. The operator confirmed normal pointer movement and window dragging at 100% with QPainter.

The earlier [7.3.8 Wayland registry](evidence/kwin-7.3.8/wayland.txt) advertised `zwp_linux_dmabuf_v1` version 4. The 7.3.9 software session exposed `wl_shm` but did not advertise linux-dmabuf. The PowerVR Wayland cube failed to create a swapchain, and Wayland EGL reported llvmpipe. Four offscreen PowerVR/Zink clear and RGBA readback cases passed on a 64×64 target. This explains how offscreen GPU success and a failed native Wayland window could coexist.

[Evidence checksums](evidence/SHA256SUMS) · [NPU identification](../../../NPU/docs/reports/README.md)
