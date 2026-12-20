#!/bin/bash
# R9 scans /extlinux before /boot/extlinux. Keep the fallback menu independently bootable.
set -euo pipefail
rel=7.3.8-a733-gpu1
dir=/boot/a733-$rel
menu=/extlinux/extlinux.conf
test "$(id -u)" = 0
test "$(uname -r)" = "$rel"
test "$(tr -d '\0' </proc/device-tree/model)" = "Radxa Cubie A7A"
test "$(findmnt -nro TARGET -T /boot)" = /
root=$(findmnt -nro SOURCE /)
[[ "$root" =~ ^/dev/mmcblk[0-9]+p3$ ]]
disk=${root%p3}
test "$(cat "/sys/class/block/${disk##*/}/device/type")" = SD
test "$(findmnt -nro SOURCE -t vfat -T /config/config.txt)" = "${disk}p1"
cd "$dir"
sha256sum -c r9.sha256
sha256sum -c SHA256SUMS
grep -Fq "root=UUID=$(findmnt -nro UUID /) " trial.conf
test -f /boot/vmlinuz-6.6.98-8-aw2511
test -s /boot/initrd.img-6.6.98-8-aw2511
test -f /usr/share/wayland-sessions/plasma.desktop
test "$(systemctl get-default 2>/dev/null)" = graphical.target
systemctl is-enabled --quiet sddm
systemctl is-active --quiet ssh
for path in /extlinux /boot.scr /config/a7atry.flg /etc/systemd/system/a733-desktop-check.timer; do
    if [ -e "$path" ] || [ -L "$path" ]; then echo "Existing $path" >&2; exit 1; fi
done
test ! -e initrd.desktop
mkinitramfs -o initrd.desktop.new "$rel"
lsinitramfs initrd.desktop.new > desktop-initrd.list
grep -Fqx "usr/lib/firmware/updates/$rel/powervr/rogue_36.56.104.183_v1.fw" desktop-initrd.list
grep -q '/imagination/powervr.ko' desktop-initrd.list
if grep -Eq 'pvrsrvkm|rgx\.(fw|sh)|a733-recovery|00_xserver-xorg-img' desktop-initrd.list; then exit 1; fi
test "$(stat -c%s initrd.desktop.new)" -lt 83886080
mv initrd.desktop.new initrd.desktop
{
    printf 'default desktop\nmenu title A7A Linux - Plasma Wayland or R9 recovery\nprompt 1\ntimeout 30\n\n'
    sed -n '/^label gpu/,$p' trial.conf | sed -e 's/^label gpu$/label desktop/' \
        -e 's/7.3.8 GPU trial/7.3.8 Mesa - Plasma Wayland/' -e '/^ *initrd /s|/initrd$|/initrd.desktop|' \
        -e 's/systemd.unit=multi-user.target a733_trial=1/consoleblank=0 a733_desktop=1/'
    printf '\n'
    sed -n '/^label l0$/,$p' /boot/extlinux/extlinux.conf
} > desktop.conf
test "$(grep -c '^label ' desktop.conf)" -eq 3
grep -qx 'label l0r' desktop.conf
grep -Fq "initrd $dir/initrd.desktop" desktop.conf
grep -Fq 'a733_desktop=1' desktop.conf
! grep -q 'a733_trial=1' desktop.conf || exit 1
sha256sum Image sun60i-a733-cubie-a7a.dtb initrd.desktop desktop.conf > desktop.sha256
# This guard exists only during commissioning. It requests R9 on the next reboot
# if the desktop boot reaches systemd but no one can confirm SSH within 6 min.
cat > /etc/systemd/system/a733-desktop-check.timer <<'TIMER'
[Unit]
Description=First Plasma boot SSH confirmation deadline
ConditionKernelCommandLine=a733_desktop=1
[Timer]
OnBootSec=6min
AccuracySec=2s
[Install]
WantedBy=timers.target
TIMER
cat > /etc/systemd/system/a733-desktop-check.service <<'SERVICE'
[Unit]
Description=Restore R9 boot selection after an unconfirmed desktop boot
ConditionKernelCommandLine=a733_desktop=1
ConditionPathExists=!/run/a733-desktop-confirmed
[Service]
Type=oneshot
ExecStart=/usr/bin/cmp /extlinux/extlinux.conf /boot/a733-7.3.8-a733-gpu1/desktop.conf
ExecStart=/usr/bin/mv /extlinux/extlinux.conf /extlinux/desktop.unconfirmed
ExecStart=/usr/bin/sync
ExecStart=/usr/bin/systemctl --no-block reboot
SERVICE
systemctl daemon-reload
systemctl enable a733-desktop-check.timer
install -d -m755 /extlinux
install -m644 desktop.conf "$menu.new"
cmp desktop.conf "$menu.new"
sync
mv "$menu.new" "$menu"
sync
sha256sum -c desktop.sha256
grep -E '^default|^label|menu label' "$menu"
echo 'Desktop menu ready. Run confirm-plasma-boot.sh via SSH after reboot.'
