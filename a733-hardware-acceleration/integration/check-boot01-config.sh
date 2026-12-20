#!/bin/bash
# Reconstruct the archived boot01 config from the locked Edge defconfig and
# a retrospective scripts/diffconfig -m delta. No board access or kernel build.
set -euo pipefail
cd "$(dirname "$0")/.."
# Historical R9 test only. The stand-alone Linux tree is no longer kept here.
src=$(realpath -e ../linux-7.3.8) || {
    echo 'R9 requires ../linux-7.3.8. For Armbian Edge see README.md and integration/edge.py.' >&2
    exit 1
}
obj=$PWD/out/7.3.8-a733-gpu/config-audit
host=$PWD/out/host-tools/root/usr
edge=../armbian-build/config/kernel/linux-sun60iw2-edge.config
delta=integration/config/edge-to-boot01.fragment
first=integration/config/first-boot.config
test "$(git -C "$src" rev-parse HEAD)" = 5c986616994475d0e5f56f22dfddd2fadcd2c07b
git -C ../armbian-build cat-file -e '75472e6eb96f46129ff47a49059832d25ea64ce1^{commit}'
export ARCH=arm64 LOCALVERSION="" LC_ALL=C
if [ -z "${CROSS_COMPILE:-}" ]; then
    tc=$PWD/../../qihua-x73x-linux6.6/prebuilt/rootfsbuilt/aarch64/toolchain-sunxi-glibc-gcc-1320/toolchain
    export CROSS_COMPILE="$(realpath "$tc/bin")/aarch64-openwrt-linux-gnu-"
fi
export STAGING_DIR="${STAGING_DIR:-$PWD/out/host-tools/empty-sysroot}"
if [ -d "$host/include" ]; then
    export PATH="$host/bin:$PATH"
    export HOSTCFLAGS="-I$host/include"
    export HOSTLDFLAGS="-L$host/lib/x86_64-linux-gnu"
fi
mkdir -p "$obj"
printf '%s  %s\n' \
    b34f609bb81910dd1648e9d68e66b644eb984197e2cd28d07b428f0934690f79 "$edge" \
    bd773353dfbb18292eaa50200f3cfbed87e7d747142b57f2a6430326b51265d9 "$delta" \
    a15185c724ac494fcfba2618cab978d78025e8ff73f41c7cd91805720c807e62 "$first" \
    | sha256sum -c -
cp "$edge" "$obj/.config"
make -s -j8 -C "$src" O="$obj" olddefconfig
cp "$obj/.config" "$obj/edge-expanded.config"
"$src/scripts/diffconfig" -m "$obj/edge-expanded.config" "$first" > "$obj/reconstructed.fragment"
cmp "$delta" "$obj/reconstructed.fragment"
"$src/scripts/kconfig/merge_config.sh" -m -O "$obj" "$obj/.config" "$delta" > "$obj/recover.log"
make -s -j8 -C "$src" O="$obj" olddefconfig
cmp "$obj/.config" "$first"
sha256sum "$first" out/7.3.8-a733-gpu/config-audit/.config
echo 'Edge + reconstructed delta matches boot01 byte for byte.'
