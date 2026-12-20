# Deploy PowerVR and Mesa on the A733

**English** · [简体中文](README.zh-CN.md) · [GPU and desktop report](reports/README.md)

[Project](../../README.md) · [Decoding](../../Cedrus/docs/README.md) · [Inference](../../NPU/docs/README.md)

The Cubie A7A uses a PowerVR BXM-4-64 MC1, BVNC `36.56.104.183`. EGL/GLES applications render through Zink, PowerVR Vulkan and the `powervr` kernel driver. `sun4i-drm` drives the display. `etnaviv` serves the NPU. Identify devices by their sysfs paths and drivers. DRM node numbers can change between boots.

## 1. Kernel and firmware

Follow the [Edge build instructions](../../README.md). Armbian patches `0065–0068` supply GPU clocks and device tree nodes. Patches `0202–0205` cover power and frequency scaling. Keep `CONFIG_DRM_POWERVR=m` and `CONFIG_DRM_SUN4I=m`. [Patch 0236](../patches/linux/0236-powervr-declare-a733-firmware.patch) adds `MODULE_FIRMWARE` in `pvr_drv.c` so kmod and initramfs tools can discover the file. Install the firmware separately.

Check `powervr/rogue_36.56.104.183_v1.fw` on the target. The file is available from [Armbian firmware](https://github.com/armbian/firmware/tree/316863bcae02ba6829e65f479e35cac8ebf4d657/powervr). Review the [license information](https://github.com/armbian/firmware/pull/164) before redistribution. Set `KREL` to the installed Edge kernel release. A per-kernel override preserves an existing file with a different digest.

```bash
set -e
: "${KREL:?Set KREL to the target Edge kernel release}"
fw=powervr/rogue_36.56.104.183_v1.fw
sha=3974e79f77e0228f6a76d9523bc77a638e679f05e0e97afcb1aa27e7f870c072
modinfo -k "$KREL" -F firmware powervr | grep -Fx "$fw"
if ! echo "$sha  /lib/firmware/$fw" | sha256sum --quiet -c -; then
  tmp=$(mktemp)
  curl -fL "https://raw.githubusercontent.com/armbian/firmware/316863bcae02ba6829e65f479e35cac8ebf4d657/$fw" -o "$tmp"
  echo "$sha  $tmp" | sha256sum -c -
  sudo install -Dm644 "$tmp" "/lib/firmware/updates/$KREL/$fw"
  rm -f "$tmp"
fi
sudo update-initramfs -u -k "$KREL"
```

The local Armbian [a7a-display.sh](../../../armbian-build-patch/userpatches/extensions/a7a-display.sh) checks the original `usr/lib/firmware/powervr/` path and installs an early firmware hook. When using that extension, supply the file at the original path during image creation.

## 2. Build Mesa for both devices

Prepare Mesa 26.1.7 and apply [mesa.series](../../integration/edge/mesa.series) once using the [project instructions](../../README.md). Mesa already recognizes this BVNC. The [PowerVR patch](../patches/mesa/0001-pvr-preserve-drm-plane-offset.patch) comes from [MiniMyth2](https://github.com/warpme/minimyth2/commit/4d494bb1717b3af68b5c32a96cd1534175b46d05). The local adaptation also initializes the offset to zero for images without a modifier.

**Why the plane offset affects video color.** A single DMA-BUF can hold both NV12 planes. Zink can import Y and UV as separate images. UV usually starts at a nonzero `pPlaneLayouts[0].offset`. The patch saves it in `pvr_pick_modifier()`, adds it during `pvr_BindImageMemory2()` and returns it in the subresource layout. Pass the actual stride, offset and modifier for each plane. The fix covers linear layouts accepted by the driver.

Prepare Meson 1.4+, Ninja, Python 3.10+, Mako, PyYAML, pycparser, and development packages for libdrm, Wayland, X11/XCB, GLVND and Vulkan. Imagination requires Mesa shader tools. Building them from source requires LLVM, Clang and a matching major version of LLVMSPIRVLib. On Debian, enable source repositories and start with `apt build-dep mesa`.

```bash
# Run from the A733 directory.
set -e
mapfile -t args < integration/edge/mesa.args
meson setup out/build-mesa out/src/mesa-26.1.7 "${args[@]}"
meson compile -C out/build-mesa
DESTDIR="$PWD/out/mesa-root" meson install -C out/build-mesa
find out/mesa-root -name '*powervr*' -o -name libteflon.so -o -name 'zink_dri.so'
```

When cross-compiling from x86_64, build `mesa_clc`, `vtn_bindgen2` and `pco_clc` natively from the same Mesa version. Enable `-Dinstall-mesa-clc=true -Dinstall-precomp-compiler=true`. Put the tools on `PATH` and add `--cross-file <cross-file> -Dmesa-clc=system -Dprecomp-compiler=system` to the ARM64 setup. This keeps the x86_64 `pco_clc` build from linking against ARM64 `powervr_compiler`.

Install `out/mesa-root/opt/a733/mesa-26.1.7` at the same absolute prefix under `/opt` on the target, preserving symlinks. This prefix also supplies [Teflon](../../NPU/docs/README.md). Use a subshell to keep the graphics overrides local.

```bash
(
  p=/opt/a733/mesa-26.1.7
  export LD_LIBRARY_PATH="$p/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  export VK_DRIVER_FILES="$p/share/vulkan/icd.d/powervr_mesa_icd.json"
  export __EGL_VENDOR_LIBRARY_FILENAMES="$p/share/glvnd/egl_vendor.d/50_mesa.json"
  export LIBGL_DRIVERS_PATH="$p/lib/dri"
  export PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1
  vulkaninfo --summary
  MESA_LOADER_DRIVER_OVERRIDE=zink eglinfo -B
)
```

## 3. Armbian KDE sessions

- The local [a7a-kde.sh](../../../armbian-build-patch/userpatches/extensions/a7a-kde.sh) installs Trixie backports packages. `a7a-pvr` selects the ICD under `/usr/share/vulkan/icd.d/`. For the plane offset fix, use the custom prefix or packages built from the patched sources.
- [wayland.sh](../../../armbian-build-patch/userpatches/a7a-kde/wayland.sh) selects QPainter for the SDDM greeter and the display controller for KWin KMS. [90-a7a-compositor.sh](../../../armbian-build-patch/userpatches/a7a-kde/90-a7a-compositor.sh) also selects software composition for new users. To enable desktop GPU composition, check `~/.config/plasma-workspace/env/` for those overrides, move the relevant file aside and sign in again. Keep the greeter settings separate.
- Look for PowerVR in Vulkan and Zink over PowerVR in GLES. If you see llvmpipe, softpipe or GC9000, inspect the process's ICD, DRI path and environment. HDMI output alone only confirms that the display works.
- `GPU/desktop/` and some `GPU/tests/` scripts assume the R9 filesystem layout and kernel release. Use the steps above on Armbian.
