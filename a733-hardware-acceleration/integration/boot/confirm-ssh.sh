#!/bin/bash
# Confirm a successful SSH login and remove only the temporary selector.
set -euo pipefail
test "$(id -u)" = 0
test "$(uname -r)" = 7.3.8-a733-gpu1
grep -qw 'a733_trial=1' /proc/cmdline
systemctl is-active --quiet ssh.service
cd /boot/a733-7.3.8-a733-gpu1
sha256sum -c r9.sha256
test -f /config/config.txt
test ! -e /config/a7atry.flg
touch /run/a733-ssh-confirmed
if systemctl is-active --quiet a733-trial-recovery.timer; then
    systemctl stop a733-trial-recovery.timer
fi
if [ -f /boot.scr ]; then
    cmp -s /boot.scr boot.scr
    unlink /boot.scr
    sync
fi
echo 'Trial confirmed. Next boot uses the original R9 menu.'
