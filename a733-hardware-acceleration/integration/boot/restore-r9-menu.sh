#!/bin/bash
# Also works offline on the mounted third partition. Do not rely on mmc numbering.
set -euo pipefail
test "$(id -u)" = 0
root=$(realpath -e "${1:-/}")
mountpoint -q "$root"
cd "$root"
test "$(findmnt -nro FSTYPE -T .)" = ext4
test -s boot/vmlinuz-6.6.98-8-aw2511
test -s boot/initrd.img-6.6.98-8-aw2511
test -d usr/lib/linux-image-6.6.98-8-aw2511
board=boot/a733-7.3.8-a733-gpu1
test -f "$board/desktop.sha256"
test -f "$board/extlinux.r9.conf"
test ! -e boot.scr
cmp "$board/extlinux.r9.conf" boot/extlinux/extlinux.conf
grep -qx 'default l0' boot/extlinux/extlinux.conf
grep -qx 'label l0r' boot/extlinux/extlinux.conf
grep -q 'a733_desktop=1' "$board/desktop.conf"
test -f extlinux/extlinux.conf
test ! -L extlinux
test ! -L extlinux/extlinux.conf
cmp "$board/desktop.conf" extlinux/extlinux.conf
dest=extlinux/desktop.disabled.$(date -u +%Y%m%dT%H%M%SZ)
test ! -e "$dest"
mv extlinux/extlinux.conf "$dest"
sync
echo "Disabled the desktop menu at $root/$dest. Next boot uses the stock /boot/extlinux menu."
echo 'The original IMG kernel and user-space GPU packages remain uninstalled.'
