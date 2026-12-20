#!/bin/sh
# Non-destructive probe. No driver loading or session changes.
set -u
printf 'kernel=%s\n' "$(uname -r)"
if [ -r /proc/device-tree/model ]; then
    tr -d '\000' </proc/device-tree/model
    printf '\n'
fi
for node in /sys/class/drm/renderD* /sys/class/drm/card[0-9]*; do
    [ -e "$node/device/driver" ] || continue
    printf '%s driver=%s\n' "${node##*/}" "$(readlink -f "$node/device/driver")"
done
for file in /sys/class/drm/card*-HDMI-*/status; do
    [ -r "$file" ] || continue
    printf '%s %s\n' "$file" "$(cat "$file")"
done
for fw in /lib/firmware/updates/"$(uname -r)" /lib/firmware/updates /lib/firmware/"$(uname -r)" /lib/firmware; do
    file="$fw/powervr/rogue_36.56.104.183_v1.fw"
    if [ -f "$file" ]; then sha256sum "$file"; fi
done
for path in /etc/vulkan/icd.d /usr/share/vulkan/icd.d /usr/share/glvnd/egl_vendor.d; do
    [ ! -d "$path" ] || ls -1 "$path"
done
if command -v dpkg-query >/dev/null; then
    dpkg-query -W -f='${Package} ${Version}\n' 'mesa-vulkan-drivers' 'libegl-mesa0' 'libgl1-mesa-dri' 'libvulkan1' 'libegl1' 2>/dev/null || :
fi
if command -v vulkaninfo >/dev/null; then
    timeout 30 vulkaninfo --summary 2>&1 | grep -E 'deviceName|deviceType|driverName|driverInfo|ERROR|WARNING|Vulkan Instance'
fi
if command -v eglinfo >/dev/null; then
    timeout 30 eglinfo -B 2>&1 | grep -Ei 'platform:|EGL vendor|EGL driver|OpenGL.*renderer|failed' | head -35
fi
