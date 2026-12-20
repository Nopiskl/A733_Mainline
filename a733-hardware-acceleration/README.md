# Radxa Cubie A7A · Open source acceleration for the Allwinner A733

**English** · [简体中文](README.zh-CN.md)

These patches target Armbian `radxa-cubie-a7a`, `BRANCH=edge` and Debian 13 Trixie. Start with the kernel, then build the user space components you need. Cedrus can decode video without a desktop. PowerVR and the NPU share one Mesa build.

| Deployment guide | Provided by Armbian | Added here |
|---|---|---|
| [GPU](GPU/docs/README.md) | BXM, power, clocks, HDMI and PowerVR DRM | `0236` firmware metadata and a Mesa fix for DMA-BUF plane offsets |
| [Cedrus](Cedrus/docs/README.md) | CCU, PCK600, multiple SRAM claims and generic Cedrus | `0237–0239` decoder clocks, VCU, A7A device tree and bindings, media configuration and FFmpeg Request |
| [NPU](NPU/docs/README.md) | NPU SRAM, AHB, resets, device tree and GC9000 hardware data in `0230–0234` | `0240` MMUv2, command submission and completion, Mesa etnaviv and Teflon |

## Board reports

| Report | Platform | What the records cover |
|---|---|---|
| [Boot and CPU clocks](integration/docs/README.md) | Cubie A7A, R9 boot chain and Armbian Edge | One-shot boot, recovery menu, Cortex-A76 clock parent and 12 operating points |
| [GPU and desktop](GPU/docs/reports/README.md) | Cubie A7A, 6.6.98, 7.3.8 and 7.3.9 | Vendor baseline, ten minutes of concurrent rendering, KMS capture, Plasma and QPainter comparison |
| [Cedrus decoding](Cedrus/docs/reports/README.md) | X733MHN AIC8800, BSP 6.6.98 | Power management comparison, ten rounds of pixel checks, Request trace and factory restore |
| [NPU device identification](NPU/docs/reports/README.md) | Cubie A7A, 7.3.8 | etnaviv binding, GC9000 identification and KWin device selection |

Read each result against its board, kernel and user space versions. The graphics runs used Mesa 26.1.6. The recipe below builds 26.1.7. The X733MHN decoder results apply to the 6.6 BSP.

Each report links to its logs or captures. The NPU and GPU reports share the same device records. To verify the included files from this directory, run the following command.

```bash
for dir in GPU/docs/reports/evidence Cedrus/docs/reports/evidence integration/docs/evidence; do
  (cd "$dir" && sha256sum --quiet -c SHA256SUMS) || exit 1
done
```

## 1. Prepare an Armbian build

Run the commands from this directory in Bash. The staging tool needs Python 3.8+, Git and GNU coreutils. Place the Armbian checkout next to the A733_Mainline repository. The reference [Armbian commit](https://github.com/armbian/build/tree/3f4972ab998a51c0fb169a6ca4d350bc26c6555f) defines the [board](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/boards/radxa-cubie-a7a.csc) and [family](https://github.com/armbian/build/blob/3f4972ab998a51c0fb169a6ca4d350bc26c6555f/config/sources/families/sun60iw2.conf). Pin Linux [v7.3.9](https://github.com/gregkh/linux/tree/d88db0afbbce4f1e9d73fcd16ec4ed872b6a5bc5) to keep the build reproducible as `linux-7.3.y` advances.

```bash
set -e
A733=$PWD
ARMBIAN=$(realpath ../../armbian-build)
UP="$A733/out/userpatches-edge"
```

To include the CPU-B fix and KDE hooks, run this optional block before staging. The [local overlay](../armbian-build-patch/README.md) supplies CPU patch `0235`. Armbian reads only the selected `USERPATCHES_PATH`.

```bash
mkdir -p "$A733/out"
UP="$(../armbian-build-patch/prepare.sh "$A733/out/userpatches-kde")"
```

Now stage the patches and build the kernel.

```bash
python3 integration/edge.py stage "$UP" --armbian "$ARMBIAN"
(
  cd "$ARMBIAN"
  ./compile.sh kernel BOARD=radxa-cubie-a7a BRANCH=edge RELEASE=trixie \
    KERNELBRANCH=tag:v7.3.9 KERNEL_CONFIGURE=no USERPATCHES_PATH="$UP"
)
```

[edge.py](integration/edge.py) verifies 237 Armbian patches and the Edge config. It copies the five entries in [linux.series](integration/edge/linux.series) into `$UP/kernel/archive/sun60iw2-7.3/` and merges three `config/edge.fragment` files into `$UP/linux-sun60iw2-edge.config`. Identical files can be staged again. A conflict stops the operation before any replacements. Install the matching kernel, modules and device tree packages from Armbian's `output/debs/`. The A7A uses `allwinner/sun60i-a733-cubie-a7a.dtb`.

## 2. Apply patches to existing sources

| Target | Input tree | Patch order |
|---|---|---|
| `linux` | Linux 7.3.9 with the Armbian `sun60iw2-7.3` base series already applied | [5 kernel patches](integration/edge/linux.series) |
| `mesa` | Extracted [Mesa 26.1.7](https://archive.mesa3d.org/mesa-26.1.7.tar.xz) | [20 PowerVR and etnaviv patches](integration/edge/mesa.series) |
| `ffmpeg` | Extracted [FFmpeg 9.0](https://ffmpeg.org/releases/ffmpeg-9.0.tar.xz) | [14 Request patches](integration/edge/ffmpeg.series) |

`check` replays the series in a temporary directory. `apply` performs the same check before modifying the specified source. Apply each series once per tree. Skip the following block when Armbian applies the kernel patches from `stage`.

```bash
# Use a separate Linux source tree with the Armbian base patches already applied.
set -e
: "${LINUX:?Set LINUX to the separate kernel tree}" "${UP:?Set UP to the stage output directory}"
test -s "$UP/linux-sun60iw2-edge.config"
test ! -e "$LINUX/.config"
python3 integration/edge.py check linux "$LINUX"
python3 integration/edge.py apply linux "$LINUX"
cp "$UP/linux-sun60iw2-edge.config" "$LINUX/.config"
make -C "$LINUX" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- olddefconfig
make -C "$LINUX" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- -j"$(nproc)" \
  Image modules allwinner/sun60i-a733-cubie-a7a.dtb
```

## 3. Prepare user space sources

Run from this directory. Download just the source you need, or run the full block for both. Run `apply mesa` once for the GPU and NPU together. Building the kernel leaves the distribution's Mesa and FFmpeg packages in place.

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

Continue with [Mesa](GPU/docs/README.md), [FFmpeg](Cedrus/docs/README.md) or [Teflon](NPU/docs/README.md). The guides assume native ARM64 builds. Cross-compiling from x86_64 requires an ARM64 Meson cross file and a target sysroot with matching pkg-config paths for FFmpeg.

## 4. Versions and rollback

- Run `sha256sum --quiet -c integration/edge/sha256sums` to check the [manifest](integration/edge/sha256sums).
- Return to the original `USERPATCHES_PATH` to restore the build configuration. Keep the original boot medium and use a separate SD card. Switch the kernel, DTB, modules and initramfs together. With a private installation prefix, clearing the process overrides restores the system libraries.
- [integration/sources.lock](integration/sources.lock), the [older patch series](integration/patches/linux/series), `integration/boot/` and `GPU/config/arm64-gpu.fragment` belong to R9 with Linux 7.3.8. Its `0235` reserves memory for BL31. Armbian uses the same number for a CPU clock fix. Keep the two series separate.
- The Allwinner 6.6 BSP has its own device tree, proprietary drivers and boot image. See the [Cedrus backport](https://github.com/Nopiskl/Allwinner_Drivers/tree/3ea390248311a8ad8ea8048ffc98f579915ba3d1/VE_drivers/A733).

The historical R9 replay scripts resolve paths relative to this directory. Use separate checkouts at `A733_Mainline/armbian-build` and `A733_Mainline/linux-7.3.8` for the revisions in [sources.lock](integration/sources.lock). The Edge workflow uses the Armbian checkout beside A733_Mainline.
