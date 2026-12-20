#!/bin/bash
# Select one test boot. No reboot here. Stock extlinux.conf stays unchanged.
set -euo pipefail
test "$(id -u)" = 0
test "$(tr -d '\0' </proc/device-tree/model)" = "Radxa Cubie A7A"
cd /boot/a733-7.3.8-a733-gpu1
sha256sum -c r9.sha256
sha256sum -c SHA256SUMS
test "$(findmnt -nro TARGET -T /boot)" = /
root=$(findmnt -nro SOURCE /)
[[ "$root" =~ ^/dev/mmcblk[0-9]+p3$ ]]
disk=${root%p3}
test "$(cat "/sys/class/block/${disk##*/}/device/type")" = SD
test -f /config/config.txt
test "$(findmnt -nro SOURCE -t vfat -T /config/config.txt)" = "${disk}p1"
grep -Fq "root=UUID=$(findmnt -nro UUID /) " trial.conf
test -r /boot/vmlinuz-6.6.98-8-aw2511
test -r /boot/initrd.img-6.6.98-8-aw2511
test -d /lib/modules/7.3.8-a733-gpu1
test "$(sha256sum boot.scr | cut -d' ' -f1)" = 5454fdc098b48f16750775443d4dd1757c79c1d335c9113a1db07ae25797d049
test "$(stat -c %s initrd)" -lt 83886080
for file in /boot.scr /boot.scr.uimg /extlinux/extlinux.conf /config/a7atry.flg; do
    if [ -e "$file" ] || [ -L "$file" ]; then echo "Existing $file, aborting" >&2; exit 1; fi
done
install -m644 boot.scr /boot.scr
cmp /boot.scr boot.scr
sync
printf 'A7AGPU01' > /config/a7atry.flg
sync
test "$(cat /config/a7atry.flg)" = A7AGPU01
echo 'One test boot armed. Reboot when ready.'
