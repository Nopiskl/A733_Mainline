#!/bin/bash
# Invoke as radxa using systemd-run --user --pipe --wait --quiet <absolute path>.
# Use the actual login environment, without the boot01 isolation overrides.
set -euo pipefail
cd "$(dirname "$0")"
test "$(uname -r)" = 7.3.8-a733-gpu1
test "$XDG_SESSION_TYPE" = wayland
test "$XDG_CURRENT_DESKTOP" = KDE
test -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY"
test -z "${LD_LIBRARY_PATH:-}${GALLIUM_DRIVER:-}${MESA_LOADER_DRIVER_OVERRIDE:-}${VK_DRIVER_FILES:-}${LIBGL_ALWAYS_SOFTWARE:-}"
test "${PVR_I_WANT_A_BROKEN_VULKAN_DRIVER:-}" = 1
date -u +%FT%TZ
printf 'kernel=%s desktop=%s type=%s WAYLAND_DISPLAY=%s\n' "$(uname -r)" "$XDG_CURRENT_DESKTOP" "$XDG_SESSION_TYPE" "$WAYLAND_DISPLAY"
for u in plasma-workspace-wayland.target plasma-kwin_wayland.service plasma-plasmashell.service \
    plasma-kded6.service plasma-ksmserver.service plasma-powerdevil.service; do
    printf '%s ' "$u"
    systemctl --user is-active "$u"
done
qdbus6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell.evaluateScript \
    'print("screens=" + screenCount + " panels=" + panels().length + " desktops=" + desktops().length)'
info=$(qdbus6 org.kde.KWin /KWin supportInformation)
grep -E '^Name: HDMI|^Geometry:|^Refresh Rate:|^Compositing Type:|^OpenGL (vendor|renderer|version|platform)' <<<"$info"
grep -q 'OpenGL renderer string: .*BXM-4-64' <<<"$info"
grep -q 'Compositing Type: OpenGL' <<<"$info"
kscreen-doctor -o | sed -r 's/\x1B\[[0-9;]*[mK]//g' |grep -E '^(Output:|[[:space:]]*(enabled|connected|Modes:|Geometry:|Scale:))' | cut -c1-140
vk=$(timeout 30 vulkaninfo --summary 2>&1)
grep -E 'GPU[0-9]+:|driverID |deviceName |driverInfo ' <<<"$vk"
grep -q 'DRIVER_ID_IMAGINATION_OPEN_SOURCE_MESA' <<<"$vk"
glx=$(timeout 20 glxinfo -B 2>&1)
grep -E 'direct rendering|Accelerated:|OpenGL renderer string' <<<"$glx"
grep -q 'Accelerated: yes' <<<"$glx"
grep -q 'OpenGL renderer string: .*BXM-4-64' <<<"$glx"
echo 'Wayland EGL with desktop defaults'
pixels=$(timeout 60 ./egl-smoke 300)
printf '%s\n' "$pixels"
grep -q 'GL_RENDERER=.*BXM-4-64' <<<"$pixels"
echo 'Surfaceless EGL'
EGL_PLATFORM=surfaceless timeout 60 ./egl-smoke 300
timeout 40 vkcube --wsi wayland --c 180
echo 'Wayland: 180 Vulkan frames completed'
timeout 40 vkcube --wsi xcb --c 180
echo 'Xwayland: 180 Vulkan frames completed'
date -u +%FT%TZ
