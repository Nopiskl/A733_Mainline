#!/bin/bash
# By default use the old isolated display. --desktop tests the real login environment.
set -eu
cd "$(dirname "$0")"
if [[ ${1:-} == --desktop ]]; then
    shift
    test "${XDG_SESSION_TYPE:-}" = wayland
    test "${XDG_CURRENT_DESKTOP:-}" = KDE
    test -n "${WAYLAND_DISPLAY:-}"
    systemctl --user is-active --quiet plasma-workspace-wayland.target
    test -z "${LD_LIBRARY_PATH:-}${GALLIUM_DRIVER:-}${MESA_LOADER_DRIVER_OVERRIDE:-}${VK_DRIVER_FILES:-}${LIBGL_ALWAYS_SOFTWARE:-}"
else
    . ./mesa-env.sh
    export WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-a733-gpu}
    unset EGL_PLATFORM
fi
test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"
seconds=${1:-600}
log=$(mktemp -d "$PWD/soak.XXXXXX")
echo "results=${log##*/}"
exec > >(tee "$log/timeline.log") 2>&1
date -u +%FT%TZ
timeout -k 10 "$seconds" env WAYLAND_DEBUG=client stdbuf -oL -eL vkcube --wsi wayland --width 480 --height 480 > >(awk '
    /wl_surface[@#][0-9]+[.]commit[(]/ {frames++; t=systime(); if(t-last>=10){print "utc_epoch=" t,"commits=" frames; fflush(); last=t}; next}
    /Selected GPU|WARNING:|^MESA:|[Ee]rror:/ {print; fflush()}
    END {print "surface_commits=" frames}
' > "$log/vkcube.log") 2>&1 &
v=$!
timeout -k 10 "$seconds" stdbuf -oL -eL es2gears_wayland -info >"$log/es2gears.log" 2>&1 &
g=$!
trap 'kill "$v" "$g" 2>/dev/null || :' EXIT
while kill -0 "$v" 2>/dev/null && kill -0 "$g" 2>/dev/null; do
    printf 't=%s freq=%s max_temp_mC=%s ' "$(cut -d. -f1 /proc/uptime)" "$(cat /sys/class/devfreq/1800000.gpu/cur_freq)" "$(sort -rn /sys/class/thermal/thermal_zone*/temp |head -1)"
    printf 'clients='
    ps -o comm=,time= --ppid "$v,$g" | tr '\n' ' '
    printf '\n'
    sleep 10
done
vs=0; gs=0
wait "$v" || vs=$?
wait "$g" || gs=$?
trap - EXIT
date -u +%FT%TZ
echo "timeout_status vkcube=$vs gears=$gs"
grep -E 'Selected GPU' "$log/vkcube.log" || :
awk '/frames in/ {n++;total+=$1} END {print "gears_reports=" n, "gears_frames=" total}' "$log/es2gears.log"
test "$vs" = 124 && test "$gs" = 124
