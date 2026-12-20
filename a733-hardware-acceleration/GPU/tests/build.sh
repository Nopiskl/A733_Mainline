#!/bin/bash
# Cross-build the two AArch64 probes and a host-side PNG encoder.
set -euo pipefail
cd "$(dirname "$0")/../.."
out="$PWD/out/7.3.8-a733-gpu"
host="$PWD/out/host-tools"
cc=${AARCH64_CC:-"$PWD/../../qihua-x73x-linux6.6/out/toolchain/gcc-arm-10.3-2021.07-x86_64-aarch64-none-linux-gnu/bin/aarch64-none-linux-gnu-gcc"}
lib=${AARCH64_GLVND_DIR:-"$PWD/../../tina-aiot/out/a733/cubie_a7z/debian/rootfs_def/usr/lib/aarch64-linux-gnu"}
headers=${GL_HEADERS:-"$host/gfx-headers"}
drm=${DRM_HEADERS:-"$host/uapi/include/drm"}
mkdir -p "$out" "$host"
flags=(-O2 -Wall -Wextra -Werror)
"$cc" -std=c11 "${flags[@]}" -DEGL_NO_X11 -I"$headers" GPU/tests/egl-smoke.c \
    -o "$out/egl-smoke" -Wl,-rpath-link,"$lib" "$lib/libEGL.so.1" "$lib/libGLESv2.so.2"
"$cc" "${flags[@]}" -I"$drm" -I"$drm/.." GPU/tests/scanout.c -o "$out/scanout"
"${HOSTCC:-cc}" "${flags[@]}" GPU/tests/rgb-to-png.c -o "$host/rgb-to-png" -lz
readelf -d "$out/egl-smoke" | grep NEEDED
sha256sum "$out/egl-smoke" "$out/scanout" "$host/rgb-to-png"
