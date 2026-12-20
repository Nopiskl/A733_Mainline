#!/bin/bash
# Port Rabs9/radxa-a7a-fedora44 bfa53296e9b60d4b14d2d40d6d3a4a159d5bed83
# tools/board/systemd/plasma-login-kwin_wayland-software.conf and
# tools/board/pvr-desktop to Debian 13 SDDM. Keep the overrides greeter-only.
set -euo pipefail
test "$(id -u)" = 0
test "$(tr -d '\0' </proc/device-tree/model)" = "Radxa Cubie A7A"
grep -qa DrmQPainterBackend /usr/lib/aarch64-linux-gnu/libkwin.so.6
test -z "$(loginctl list-sessions --no-legend |awk '$4=="seat0" && $3!="sddm"{print $1}')"
test -f /etc/sddm.conf.d/60-a733-wayland.conf
cat > /etc/sddm.conf.d/60-a733-wayland.conf <<'INI'
[General]
DisplayServer=wayland
GreeterEnvironment=QT_QUICK_BACKEND=software

[Wayland]
CompositorCommand=/usr/bin/env KWIN_COMPOSE=Q /usr/bin/kwin_wayland --drm --no-lockscreen --no-global-shortcuts --locale1
INI
sed -i '/^Environment=KWIN_DRM_NO_DIRECT_SCANOUT=/d' /etc/systemd/system/sddm.service.d/60-a733-mesa.conf
systemctl daemon-reload
systemctl restart sddm
