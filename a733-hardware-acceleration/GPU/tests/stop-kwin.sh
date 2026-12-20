#!/bin/bash
# Release only the transient KWin display started by start-kwin.sh.
set -euo pipefail
test "$(id -u)" = 0
test "$(uname -r)" = 7.3.8-a733-gpu1
unit=a733-kwin-test.service
systemctl is-active --quiet "$unit"
pid=$(systemctl show "$unit" -p MainPID --value)
test "$pid" -gt 1
session=$(loginctl list-sessions --no-legend | awk -v pid="$pid" '$3 == "radxa" && $5 == pid && $7 == "tty8" {print $1}')
[[ "$session" =~ ^[0-9]+$ ]]
test "$(loginctl show-session "$session" -p Leader --value)" = "$pid"
test "$(loginctl show-session "$session" -p TTY --value)" = tty8
if [ "$(cat /sys/class/tty/tty0/active)" = tty8 ]; then
    python3 - <<'PY'
import fcntl
with open('/dev/tty0', 'wb', buffering=0) as fd:
    fcntl.ioctl(fd, 0x5606, 1)  # VT_ACTIVATE
    fcntl.ioctl(fd, 0x5607, 1)  # VT_WAITACTIVE
PY
fi
systemctl stop "$unit"
if loginctl show-session "$session" >/dev/null 2>&1; then
    loginctl terminate-session "$session"
fi
echo 'KWin test session stopped.'
