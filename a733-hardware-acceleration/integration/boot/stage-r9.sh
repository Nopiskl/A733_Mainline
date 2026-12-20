#!/bin/bash
# Run as root in the verified upload directory. This does not select a new kernel.
set -euo pipefail
rel=7.3.8-a733-gpu1
dir=/boot/a733-$rel
mod=/lib/modules/$rel
fw=/lib/firmware/updates/$rel
stock=/boot/extlinux/extlinux.conf
dtb=$dir/sun60i-a733-cubie-a7a.dtb
test "$(uname -r)" = "6.6.98-8-aw2511"
test "$(tr -d '\0' </proc/device-tree/model)" = "Radxa Cubie A7A"
test "$(findmnt -nro SOURCE /)" = "/dev/mmcblk1p3"
test "$(cat /sys/class/block/mmcblk1/device/type)" = SD
test "$(findmnt -nro FSTYPE /)" = ext4
test "$(findmnt -nro TARGET -T /boot)" = /
test -f /config/config.txt
test "$(findmnt -nro SOURCE -t vfat -T /config/config.txt)" = /dev/mmcblk1p1
for file in "$dir" "$mod" "$fw" /boot.scr /boot.scr.uimg /config/a7atry.flg /extlinux/extlinux.conf; do
    if [ -e "$file" ] || [ -L "$file" ]; then echo "Already exists: $file" >&2; exit 1; fi
done
grep -qx 'default l0' "$stock"
grep -qx 'label l0r' "$stock"
uuid=$(findmnt -nro UUID /)
test -n "$uuid"
grep -Fq "root=UUID=$uuid " "$stock"
tmp=$(mktemp -d /var/tmp/a7a-stage.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
tar --no-same-owner -xzf kernel.tar.gz -C "$tmp"
(cd "$tmp" && sha256sum --quiet -c -) < SHA256SUMS
cp -a "$tmp$dir" "$dir"
cp -a "$tmp$mod" "$mod"
install -d "$(dirname "$fw")"
cp -a "$tmp$fw" "$fw"
cp -a "$stock" "$dir/extlinux.r9.conf"
sha256sum "$stock" > "$dir/r9.sha256"
install -m644 boot.scr "$dir/boot.scr"
sed "s/@ROOT_UUID@/$uuid/" trial.conf.in > "$dir/trial.conf"
# Keep the DHCP identity of the onboard R9 port on this board only.
mac=$(cat /sys/class/net/end0/address)
test "$(cat /sys/class/net/end0/addr_assign_type)" = 0
test "$(fdtget "$dtb" /aliases ethernet0)" = /soc/ethernet@4500000
read -ra parts <<< "${mac//:/ }"
test "${#parts[@]}" -eq 6
fdtput -t bx "$dtb" /soc/ethernet@4500000 local-mac-address "${parts[@]}"
fdtput -t bx "$dtb" /soc/ethernet@4500000 mac-address "${parts[@]}"
depmod -a "$rel"
modinfo -k "$rel" -F vermagic powervr
cp -a /etc/initramfs-tools "$tmp/initramfs"
install -m755 zz-a733-recovery "$tmp/initramfs/scripts/local-bottom/zz-a733-recovery"
mkinitramfs -d "$tmp/initramfs" -o "$dir/initrd" "$rel"
lsinitramfs "$dir/initrd" > "$dir/initrd.list"
grep -qx 'scripts/local-bottom/zz-a733-recovery' "$dir/initrd.list"
grep -E '(^|/)(sh|ln|cat|mkdir|init)$' "$dir/initrd.list" | head -12
sha256sum -c "$dir/r9.sha256"
(cd "$dir" && sha256sum Image initrd *.dtb boot.scr trial.conf > SHA256SUMS)
ls -lh "$dir"
sync
