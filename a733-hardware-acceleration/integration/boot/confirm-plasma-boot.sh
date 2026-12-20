#!/bin/bash
set -euo pipefail
test "$(id -u)" = 0
test "$(uname -r)" = 7.3.8-a733-gpu1
grep -qw a733_desktop=1 /proc/cmdline
systemctl is-active --quiet ssh
cd /boot/a733-7.3.8-a733-gpu1
sha256sum -c desktop.sha256
sha256sum -c r9.sha256
cmp /extlinux/extlinux.conf desktop.conf
touch /run/a733-desktop-confirmed
systemctl disable --now a733-desktop-check.timer
unlink /etc/systemd/system/a733-desktop-check.timer
unlink /etc/systemd/system/a733-desktop-check.service
systemctl daemon-reload
echo 'Desktop kernel boot confirmed. R9 choices retained.'
