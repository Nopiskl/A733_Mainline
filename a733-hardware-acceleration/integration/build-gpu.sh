#!/bin/bash
# Rebuild the A7A test kernel from the already patched Linux tree.
set -euo pipefail
cd "$(dirname "$0")/.."
project=$PWD
# Historical R9 test only. The stand-alone Linux tree is no longer kept here.
src=$(realpath -e ../linux-7.3.8) || {
    echo 'R9 requires ../linux-7.3.8. For Armbian Edge see README.md and integration/edge.py.' >&2
    exit 1
}
out=$project/out/7.3.8-a733-gpu
obj=$out/kernel
stage=$out/stage
host=$project/out/host-tools/root/usr
expected=7.3.8-a733-gpu1
export ARCH=arm64 LOCALVERSION="" LC_ALL=C
if [ -z "${CROSS_COMPILE:-}" ]; then
    base="$project/../../qihua-x73x-linux6.6/prebuilt/rootfsbuilt/aarch64/toolchain-sunxi-glibc-gcc-1320/toolchain"
    export CROSS_COMPILE="$(realpath "$base/bin")/aarch64-openwrt-linux-gnu-"
fi
export STAGING_DIR="${STAGING_DIR:-$project/out/host-tools/empty-sysroot}"
mkdir -p "$obj" "$STAGING_DIR/usr/include" "$STAGING_DIR/usr/lib"
if [ -d "$host/include" ]; then
    export PATH="$host/bin:$PATH"
    export HOSTCFLAGS="-I$host/include"
    export HOSTLDFLAGS="-L$host/lib/x86_64-linux-gnu"
fi
test "$(git -C "$src" rev-parse v7.3.8^{commit})" = 5c986616994475d0e5f56f22dfddd2fadcd2c07b
sha256sum --quiet -c integration/patches/linux/sha256sums
test -r "$src/arch/arm64/boot/dts/allwinner/sun60i-a733-cubie-a7a.dts"
grep -q 'PVR_PACKED_BVNC(36, 56, 104, 183)' "$src/drivers/gpu/drm/imagination/pvr_device.c"
fw=powervr/rogue_36.56.104.183_v1.fw
echo "3974e79f77e0228f6a76d9523bc77a638e679f05e0e97afcb1aa27e7f870c072  $out/firmware/$fw" | sha256sum -c -
kernel_make() { make -C "$src" O="$obj" -j"${JOBS:-10}" "$@"; }
cp integration/config/a733-gpu1.config "$obj/.config"
kernel_make olddefconfig
for sym in INET UNIX IPV6 EXT4_FS MMC_SUNXI DWMAC_SUN55I DRM_SUN4I DRM_SUN8I_DW_HDMI RD_GZIP; do
    grep -qx "CONFIG_$sym=y" "$obj/.config" || { echo "Missing $sym" >&2; exit 1; }
done
for sym in DRM_POWERVR ZRAM; do grep -qx "CONFIG_$sym=m" "$obj/.config"; done
dtb=allwinner/sun60i-a733-cubie-a7a.dtb
kernel_make "$dtb"
kernel_make Image modules
test "$(cat "$obj/include/config/kernel.release")" = "$expected"
# Generate a fresh stage without any stale modules from a previous build.
tmp=$(mktemp -d "$out/stage.XXXXXX")
kernel_make INSTALL_MOD_PATH="$tmp" INSTALL_MOD_STRIP=1 modules_install
if [ -L "$tmp/lib/modules/$expected/build" ]; then unlink "$tmp/lib/modules/$expected/build"; fi
boot=$tmp/boot/a733-$expected
install -D -m644 "$out/firmware/$fw" "$tmp/lib/firmware/updates/$expected/$fw"
install -D -m644 "$obj/arch/arm64/boot/Image" "$boot/Image"
install -m644 "$obj/.config" "$boot/config"
install -m644 "$obj/System.map" "$obj/arch/arm64/boot/dts/$dtb" "$boot/"
fdtget "$boot/${dtb##*/}" / model |grep -qx 'Radxa Cubie A7A'
test "$(fdtget -tx "$boot/${dtb##*/}" /reserved-memory/tf-a@48000000 reg)" = '0 48000000 0 1000000'
modinfo -b "$tmp" -k "$expected" -F firmware powervr |grep -Fx "$fw"
if [ -d "$stage" ]; then mv "$stage" "$out/stage.previous.$(date +%s)"; fi
mv "$tmp" "$stage"
(cd "$stage"; find . -type f | sort | xargs sha256sum) > "$out/SHA256SUMS"
tar -czf "$out/a733-$expected.tar.gz" -C "$stage" boot lib
sha256sum "$out/a733-$expected.tar.gz"
