# Deploy Cedrus video decoding on the A733

**English** · [简体中文](README.zh-CN.md) · [X733MHN decoder report](reports/README.md)

[Project](../../README.md) · [Graphics and Mesa](../../GPU/docs/README.md) · [Inference](../../NPU/docs/README.md)

The A7A decoder path is `VE_DEC → Cedrus → V4L2 Request → FFmpeg`. Start with H.264 High and HEVC Main 8-bit. You can read back NV12 without a display server. FFmpeg uses `drm_prime` to represent hardware frames.

## 1. Kernel patches

The changes follow the [MiniMyth2 A733 series](https://github.com/warpme/minimyth2/commit/dc5fbb4bcef84b10bbbb4eeca9ea90e6859466cb) and [Linux 7.3 recipe](https://github.com/warpme/minimyth2/blob/8a7490696f697b42409bf7ada8cc8a80afda876c/script/kernel/linux-7.3/Makefile). Use [linux.series](../../integration/edge/linux.series) for the application order.

| Patch | MiniMyth2 | Edge adaptation |
|---|---|---|
| [0237](../patches/linux/0237-clk-sunxi-ng-a733-chain-ve-dec-gates.patch) | `6055` | Connect `bus-ve-dec0` and `mbus-ve-dec0` to the corresponding AHB and MBUS master gates. Leave the encoder clocks unchanged. |
| [0238](../patches/linux/0238-media-cedrus-add-a733-decoder.patch) | `6057` | Add the A733 variant. Pulse bits 0 and 4 at `VE + 0x804` after clocks resume and after successful watchdog resets. Keep the DT clock rate and the codecs available in 7.3.9. Extra VC-1 and VP9 patches are outside this series. |
| [0239](../patches/linux/0239-arm64-dts-allwinner-a733-a7a-ve-dec.patch) | `6212` | Define `video-codec@1c0e000` in the SoC tree and enable `&ve_dec` on the A7A. Include the binding, SPI 49, `PD_VE_DEC`, PLL_VE0 and a 600 MHz module clock. |

**Two SRAM references.** One SYS_CFG controller handles `allwinner,sram = <&ve_sram 1>, <&de2_sram 1>`. Linux 7.3.9 already iterates the entries in `sunxi_sram_claim()`. They select `0x00[0]` and `0x04[24]`. Armbian's NPU setting at `0x08[1]` stays independent. The author based the ranges on A523 addresses. These phandles describe two selectors. Their count alone cannot establish physical SRAM capacity or bank count.

The [Edge fragment](../config/edge.fragment) enables `VIDEO_SUNXI=y` and `VIDEO_SUNXI_CEDRUS=m` and sets the default CMA size to 128 MiB. A boot argument of `cma=` overrides it. Check the final `olddefconfig` output for `VIDEO_DEV`, `MEDIA_CONTROLLER`, `V4L2_MEM2MEM_DEV`, `VIDEOBUF2_DMA_CONTIG`, `SUNXI_SRAM` and `SUN55I_PCK600`.

## 2. FFmpeg 9.0

Apply [ffmpeg.series](../../integration/edge/ffmpeg.series) using the [project instructions](../../README.md). It follows the BSP project's selection of `0001–0013` and `0173` from the [MiniMyth2 FFmpeg recipe](https://github.com/warpme/minimyth2/tree/7cf81fc7b682ec8852ce031cc1d64ee2878d7147/script/lib/ffmpeg9.0). The context in `0001` and `0005` matches the release version of `configure`. Patch `0173` propagates CAPTURE queue errors to FFmpeg.

Run from `a733-hardware-acceleration/`. Install `libdrm-dev`, `libudev-dev`, `pkg-config` and Linux UAPI headers with stateless H.264 and HEVC controls. For cross builds, export the target headers with `make ARCH=arm64 headers_install`.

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

Install the contents of `out/ffmpeg-root/` in the target root filesystem. The [minimal configuration](../config/ffmpeg-request.args) handles elementary streams, IVF and rawvideo. Keep the system FFmpeg for demuxing containers and software comparisons. Stateful `h264_v4l2m2m` and vendor CedarC use different interfaces.

## 3. Decode and compare

Install `v4l-utils` and identify Cedrus by driver name. Grant the application read and write access to the matching `/dev/media*` and `/dev/video*` nodes. Use a local `sample.h264` file. For HEVC, substitute a raw `.hevc` stream.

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

Check for `Using V4L2 media driver cedrus` and any CAPTURE errors. For GPU import, omit `hwdownload` and pass the DMA-BUF fd, per-plane stride and offset, fourcc, modifier, crop, color metadata and PTS. Recycle each buffer after its consumers release their references.

## 4. Local 6.6 BSP differences

See [cedrus/README-BSP.md](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/README-BSP.md) and [bsp-platform.patch](https://github.com/Nopiskl/Allwinner_Drivers/blob/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733/bsp-platform.patch). The `bsp_cedrus/` port takes a runtime power reference from device open through queue release on A733 with an IOMMU. The Edge device tree follows MiniMyth2's resources without the BSP IOMMU attachment. It keeps the upstream power management lifetime. The `1c0e000.ve` device path, `board-cedrus.dts`, boot image and X733MHN modules belong to the BSP.
