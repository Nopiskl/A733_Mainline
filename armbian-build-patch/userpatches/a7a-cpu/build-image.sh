#!/bin/bash
# Build a second Image from the exact 7.3.9 Armbian worktree and configuration.
set -euo pipefail
cd "$(dirname "$0")/../.."
exec cache/a7a-host/run /bin/bash -euc '
export LC_ALL=C
base=$PWD/cache/sources/linux-kernel-worktree/7.3__sun60iw2__arm64
work=$PWD/.tmp/a7a-cpub-739
dest=$PWD/output/a7a/cpu
fix=$PWD/userpatches/kernel/archive/sun60iw2-7.3/0235-clk-sunxi-ng-a733-restore-cpu-b-pll.patch
mkdir -p "$dest"
test "$(cat "$base/include/config/kernel.release")" = 7.3.9-edge-sun60iw2
sha256sum -c <<<"6f9f76cdffe0f40b227fdcd5643ed7b8d900ef52f56d4cc96a62273e482f812a  $base/arch/arm64/boot/Image"
cmp "$base/.config" output/a7a/linux-7.3.9-edge-sun60iw2.config
if [[ ! -d $work ]]; then
    cp -a --reflink=auto "$base" "$work"
    [[ ! -f $work/.git ]] || mv "$work/.git" "$work/.original-git-reference"
fi
test -f "$work/.original-git-reference"
if ! patch -R -f -s --dry-run -d "$work" -p1 < "$fix" >/dev/null; then
    patch --batch --forward -d "$work" -p1 < "$fix"
fi
cd "$work"
make -j10 ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=-edge-sun60iw2 \
    KCFLAGS="-fdiagnostics-color=always -Wno-error=misleading-indentation" \
    KBUILD_BUILD_VERSION=2 KBUILD_BUILD_USER=build KBUILD_BUILD_HOST=armbian-a7a-cpub \
    KBUILD_BUILD_TIMESTAMP="Tue Dec 15 19:09:59 UTC 2026" \
    KGZIP=pigz KBZIP2=pbzip2 Image > "$dest/build.log" 2>&1 || { tail -32 "$dest/build.log"; exit 1; }
cmp .config "$base/.config"
cmp include/config/kernel.release "$base/include/config/kernel.release"
cmp include/generated/utsrelease.h "$base/include/generated/utsrelease.h"
cmp "$base/modules.builtin" modules.builtin
cmp <(grep -w vmlinux "$base/Module.symvers") vmlinux.symvers
grep -aFq "CPU-B PLL selection failed" arch/arm64/boot/Image
grep -aFq "armbian-a7a-cpub" arch/arm64/boot/Image
install -m 0644 arch/arm64/boot/Image "$dest/Image-7.3.9-a7a-cpub"
install -m 0644 System.map "$dest/System.map-7.3.9-a7a-cpub"
cd "$dest"
sha256sum Image-7.3.9-a7a-cpub System.map-7.3.9-a7a-cpub >SHA256SUMS
cat SHA256SUMS
tail -12 build.log
'
