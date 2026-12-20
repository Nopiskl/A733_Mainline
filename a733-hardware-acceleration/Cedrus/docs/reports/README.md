# X733MHN AIC8800 · Cedrus decode results on Linux 6.6.98

**English** · [简体中文](README.zh-CN.md) · [A7A Edge deployment](../README.md) · [Project](../../../README.md)

**12 December 2026 · Allwinner A733 · Debian 11.** The corrected 6.6 BSP decoded H.264 Baseline, H.264 High, HEVC Main 8-bit and VP8 with byte-for-byte agreement against software in all ten rounds. MPEG-2 was repeatable with small differences from software. The test followed the video engine (VE) through NV12 readback. It required no desktop, GPU or display controller.

[Run log and factory retest](evidence/decode-results.txt) · [Compressed H.264 ioctl trace](evidence/h264-request.strace.gz) · [Checksums](evidence/SHA256SUMS) · [Original BSP report in Chinese](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/docs/A733_Cedrus_解码验证.md)

## 1. Keep the board and root filesystem constant

| Boot | Kernel | Decoder path |
|---|---|---|
| Factory | `6.6.98 #2` | Allwinner OMX and `/dev/cedar_dev` |
| First backport | `6.6.98-cedrus-test #3` | MiniMyth2 changes adapted to 6.6, FFmpeg 9.0 with V4L2 Request |
| Corrected backport | `6.6.98-cedrus-test #4` | Extra runtime power reference for the IOMMU-mapped VE |
| Restored | `6.6.98 #2` | Repeated the factory test and forced a Request decode as a negative control |

The board had a single 96 MiB eMMC partition labeled `boot`. Its full contents were backed up and verified. The test images retained Android boot header v2, 2048-byte pages and the original layout without a ramdisk. Only the VE and SRAM changes were merged into the board's embedded DTB. Both test kernels used a separate release suffix and matching modules including AIC8800. Each image was compared with the bytes written at the start of the partition before reboot. This layout is specific to the X733MHN.

The common input was a 12-frame, 160×96 H.264 Baseline stream. The factory `h264parse → omxh264dec → videoconvert` pipeline produced 276,480 bytes of NV12 identical to software while the `cedar_dev` interrupt counter rose from 0 to 12. On the factory kernel `/dev/media0` belonged to the camera driver `sunxi-vin-media`. The Media Request API was disabled.

## 2. Why the first backport changed

Both builds used [MiniMyth2](https://github.com/warpme/minimyth2/commit/dc5fbb4bcef84b10bbbb4eeca9ea90e6859466cb) patches `6055`, `6057` and `6212` as the starting point. The [BSP adaptation](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp-platform.patch) connects the VE bus clocks, keeps the board's IOMMU mapping, enables Request support and handles two SRAM selectors in one SYS_CFG controller, `0x00[0]` and `0x04[24]`. Both builds reset the VCU at `VE + 0x804`. The separate local `a733_cedrus.patch` was excluded.

The first small decode passed. Reopening the device exposed intermittent bad frames. In one case byte **23,041** differed, the start of frame 2 because `160 × 96 × 3 / 2 = 23,040` bytes per frame. FFmpeg reported `0 decode errors` even though a dequeued CAPTURE buffer carried `V4L2_BUF_FLAG_ERROR`. MiniMyth2's [FFmpeg patch 0173](../../patches/ffmpeg/0173-ffmpeg-v4l2request-report-capture-errors.patch) exposed that error. Pixel comparison also caught silent errors.

The following counts come from the original #3 terminal notes. Each cell counts exact NV12 matches with the same input and error-reporting FFmpeg. The archived ten-round log below belongs to #4.

| Runtime PM on #3 | H.264 Baseline | HEVC Main | VP8 |
|---|---:|---:|---:|
| First `auto` group | 1/6 | 2/6 | 4/6 |
| First `on` group | 6/6 | 6/6 | 6/6 |
| Second `auto` group | 2/6 | 1/6 | 3/6 |
| Second `on` group | 6/6 | 6/6 | 6/6 |
| Wait for suspend, then power up before each open | 10/10 | 10/10 | 10/10 |

The [streaming code](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp_cedrus/cedrus_video.c) already took a power reference when OUTPUT started. FFmpeg created and exported buffers **before STREAMON**. The extra reference in #4 covers that earlier interval. The [probe](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp_cedrus/cedrus_hw.c) limits `CEDRUS_QUIRK_IOMMU_PM_ON_OPEN` to the A733 configuration with `device_iommu_mapped()`. The [open path](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp_cedrus/cedrus.c) takes the reference as follows.

```c
if (dev->quirks & CEDRUS_QUIRK_IOMMU_PM_ON_OPEN) {
    ret = pm_runtime_resume_and_get(dev->dev);
    if (ret < 0)
        goto err_free;
}
```

Close releases the queues before dropping this reference. The streaming reference remains paired with STREAMOFF. With `power/control=auto`, opening and closing the device alone produced `suspended → active → suspended`. The comparison supports the change in timing. It does not identify the internal register or cache responsible for the bad frames. This workaround belongs to the 6.6 BSP.

## 3. Corrected build and pixel comparisons

The [board script](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/docs/verify-decode.sh) waited for runtime suspend before **each** of 50 separate FFmpeg invocations. It forced `v4l2request` and `drm_prime`, checked for the Cedrus driver and capture errors, then used `hwdownload,format=nv12` and `cmp`. The output uses visible rows after cropping the allocated heights of 1088 and 368 to 1080 and 360.

| Stream | Frames per run | NV12 bytes | Comparison over ten rounds |
|---|---:|---:|---|
| H.264 Baseline 160×96 | 12 | 276,480 | 10/10 match software |
| H.264 High 1920×1080 with B frames | 24 | 74,649,600 | 10/10 match software |
| HEVC Main 8-bit 640×360 with B frames | 24 | 8,294,400 | 10/10 match software |
| VP8 320×240 | 24 | 2,764,800 | 10/10 match software |
| MPEG-2 Main 320×240 | 24 | 2,764,800 | First hardware output retained, all nine repeats identical |

**MPEG-2.** Of 2,764,800 Y, U and V components, 19,278 differed from software by one and 56 by two. The maximum absolute difference was 2 and the overall PSNR was 69.65 dB.

**Separate multi-slice check.** H.264 High 1280×720 at 24 FPS, 240 frames with four slices each, produced 331,776,000 bytes. The SHA-256 matched software at `4f63c7be67f0a354172bd902d54d3d13def51e6fd53d48465c9196080c0eb5c0`.

## 4. Follow a 12-frame request through the driver

1. The archived trace opened `/dev/media0` and `/dev/video0` for Cedrus. After the count queries, `VIDIOC_CREATE_BUFS` allocated four OUTPUT and six CAPTURE buffers. `VIDIOC_EXPBUF` exported all six CAPTURE buffers before streaming.
2. `MEDIA_IOC_REQUEST_ALLOC` returned fds 13–16. Each was queued three times. Two setup calls plus twelve per-frame calls account for 14 `VIDIOC_S_EXT_CTRLS` operations. Each queue recorded twelve successful enqueues and dequeues. Across both queues, 24 more nonblocking `VIDIOC_DQBUF` calls returned `EAGAIN` while waiting for a buffer.
3. [cedrus_device_run()](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp_cedrus/cedrus_dec.c) applies the controls and calls the codec's setup and trigger routines. The VE interrupt handler completes the buffers. The `1c0e000.ve` counter rose from 4092 to 4104, and the output matched software. No CAPTURE buffer returned an error flag in this trace.
4. FFmpeg used `drm_prime` for DMA-BUF frame descriptors and downloaded the pixels to CPU memory. The trace contains no opens of GPU, KMS or private Cedar device nodes.

## 5. Debian compatibility and return to factory

The system FFmpeg 4.3.9 lacked the Request backend. The separate FFmpeg 9.0 executable was rebuilt against the board's glibc 2.31 sysroot and exported BSP UAPI headers after a generic build required `GLIBC_2.33`. GStreamer 1.18.4 enumerated the stateless decoders but returned `EINVAL` on H.264 `VIDIOC_G_EXT_CTRLS` and VP8 `VIDIOC_S_EXT_CTRLS`. Both produced zero bytes. The H.264 plugin requested older control IDs. The VP8 log establishes the failing ioctl only.

After writing back the backup and again after reboot, the full partition SHA-256 matched the original `2007ea455ca5f358a1e6b1a0d3ad2a6ad77fbc4d920e95078473f43a10889daf`. The factory driver returned. A forced Request run exited 218 with zero output. A fast OMX replay initially reached EOS without output. With paced input, AU alignment and explicit YV12 conversion, the factory interrupt count rose from 12 to 24. The restored output matched the original software and Cedrus NV12 digest `2ed4f7b371ad0c391fbf1e7c2e52387217b7bcdde11afeb2aa36dde1c2917a65`.
