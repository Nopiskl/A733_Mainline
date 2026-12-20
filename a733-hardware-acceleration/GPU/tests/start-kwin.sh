#!/bin/bash
# Run on the test kernel only. Keep the stock desktop and library search path intact.
set -euo pipefail
test "$(id -u)" = 0
test "$(uname -r)" = 7.3.8-a733-gpu1
test -e /dev/dri/by-path/platform-display-engine-card
test -e /dev/dri/by-path/platform-1800000.gpu-render
test ! -e /run/user/1000/a733-gpu
test "$(id -u radxa)" = 1000
if loginctl list-sessions --no-legend | grep -qw tty8 || systemctl is-active --quiet display-manager; then
    echo 'Display in use, skipping automatic VT switch.' >&2
    exit 1
fi
python3 - <<'PY'
import fcntl
with open('/dev/tty0','wb',buffering=0) as fd:
    fcntl.ioctl(fd,0x5606,8)  # VT_ACTIVATE
PY
systemd-run --unit=a733-kwin-test --collect --uid=radxa --property=PAMName=login \
    --property=TTYPath=/dev/tty8 --property=StandardInput=tty \
    --property=StandardOutput=journal --property=StandardError=journal \
    --setenv=XDG_SESSION_TYPE=wayland --setenv=XDG_SEAT=seat0 --setenv=XDG_VTNR=8 \
    /home/radxa/a733-gpu-test/7.3.8-a733-gpu1/kwin-test.sh
for attempt in {1..20}; do
    if [ -S /run/user/1000/a733-gpu ] && systemctl is-active --quiet a733-kwin-test; then
        echo 'KWin socket ready on tty8'
        exit 0
    fi
    sleep 1
done
echo 'KWin startup failed. Inspect journalctl -b -u a733-kwin-test.' >&2
exit 1
