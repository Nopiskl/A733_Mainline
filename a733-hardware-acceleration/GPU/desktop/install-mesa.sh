#!/bin/bash
# Switch this R9 image from the IMG vendor packages to Debian Mesa and Plasma.
set -euo pipefail
export LC_ALL=C DEBIAN_FRONTEND=noninteractive
test "$(id -u)" = 0
test "$(uname -r)" = 7.3.8-a733-gpu1
test "$(tr -d '\0' </proc/device-tree/model)" = "Radxa Cubie A7A"
test -c /dev/dri/by-path/platform-1800000.gpu-render
test -c /dev/dri/by-path/platform-display-engine-card
test -e /usr/share/vulkan/icd.d/powervr_mesa_icd.json
test -e /usr/lib/aarch64-linux-gnu/libvulkan_powervr_mesa.so
if systemctl is-active --quiet display-manager.service || pgrep -x kwin_wayland >/dev/null; then
    echo "Stop the graphical session first" >&2
    exit 1
fi
backup=/var/backups/a733-mesa-transition
test ! -e "$backup"
install -d -m700 "$backup"
vendor=xserver-xorg-img-bxm-1.21.1-2.deb
for f in /usr/bin/Xorg /usr/lib/xorg/modules/{libglamoregl.so,drivers/modesetting_drv.so} \
         /usr/share/wayland-sessions/plasma.desktop /usr/bin/{plasma-discover,sddm-greeter-qt6}; do
    test -s "$f.bak"
    test "$(dpkg-divert --truename "$f")" = "$f.bak"
    sha256sum "$f.bak" |sed 's/\.bak$//' >> "$backup/debian-files.sha256"
done
sim=$(apt-get -s purge "$vendor" img-bxm-dkms picom)
printf '%s\n' "$sim" | grep -E '^(Remv|Purg|Inst) '
diff -u <(printf '%s\n' "$vendor" task-a733 task-a733-xorg img-bxm-dkms picom |sort) \
        <(awk '/^(Remv|Purg|Inst) / {print $2}' <<<"$sim" |sort)
cp -a /etc/environment "$backup/"
cp -a /var/lib/sddm/state.conf "$backup/"
cp -a /home/radxa/.config/kwinrc "$backup/"
cp -a /boot/extlinux/extlinux.conf "$backup/"
apt-mark showauto > "$backup/auto-before.txt"
test ! -e /etc/udev/rules.d/90-pwm-fan-enable.rules
install -m644 /lib/udev/rules.d/90-pwm-fan-enable.rules /etc/udev/rules.d/
apt-mark manual task-allwinner task-allwinner-xorg task-a733-camera task-a733-vpu
systemctl disable --now a733-kmscon-hotplug.path kmsconvt@tty1.service
# task-a733-xorg.postrm restores diverted Xorg files. First detach their
# replacements so dpkg-divert never overwrites a live binary. Hold triggers
# until both dependent metapackages have gone.
dpkg --no-triggers --remove task-a733
dpkg --no-triggers --force-depends --remove "$vendor"
dpkg --no-triggers --purge task-a733-xorg img-bxm-dkms picom
dpkg --triggers-only --pending
sha256sum -c "$backup/debian-files.sha256"
ldconfig
depmod -a 6.6.98-8-aw2511
test -z "$(find /lib/modules -name 'pvrsrvkm.ko*' -print -quit)"
test ! -e /usr/share/vulkan/icd.d/img_icd.json
test ! -e /usr/local/lib/libEGL.so.1
test ! -e /etc/ld.so.conf.d/00_xserver-xorg-img-bxm.conf
test ! -e /etc/xdg/kwinrc
# Retain other PAM settings, remove only the vendor LD_LIBRARY_PATH assignment.
sed -e '/^export LD_LIBRARY_PATH=\$LD_LIBRARY_PATH:\/usr\/local\/lib$/d' \
    -e '/^PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=/d' -e '/^KWIN_DRM_DEVICES=/d' \
    "$backup/environment" > /etc/environment
cat >> /etc/environment <<'ENV'
PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1
KWIN_DRM_DEVICES=/dev/dri/by-path/platform-display-engine-card
ENV
chmod 644 /etc/environment
install -d /etc/environment.d /etc/sddm.conf.d /etc/systemd/system/sddm.service.d
ln -s /dev/null /etc/environment.d/60-kwin-gles.conf
cat > /etc/sddm.conf.d/60-a733-wayland.conf <<'INI'
[General]
DisplayServer=wayland

[Wayland]
CompositorCommand=/usr/bin/kwin_wayland --drm --no-lockscreen --no-global-shortcuts --locale1
INI
cat > /etc/systemd/system/sddm.service.d/60-a733-mesa.conf <<'INI'
[Unit]
After=systemd-udev-trigger.service
Conflicts=kmsconvt@tty1.service kmsconvt@tty2.service kmsconvt@tty7.service

[Service]
Environment=PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1
Environment=KWIN_DRM_DEVICES=/dev/dri/by-path/platform-display-engine-card
Environment=KWIN_DRM_NO_DIRECT_SCANOUT=1
INI
sed -i 's|^Session=.*$|Session=/usr/share/wayland-sessions/plasma.desktop|' /var/lib/sddm/state.conf
runuser -u radxa -- kwriteconfig6 --file kwinrc --group Compositing --key LastFailureTimestamp --delete
systemctl daemon-reload
udevadm control --reload
apt-get check
dpkg --audit
cmp /boot/extlinux/extlinux.conf "$backup/extlinux.conf"
echo 'Debian graphics packages restored. No autologin configured.'
