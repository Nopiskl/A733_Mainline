# See Rabs9/radxa-a7a-fedora44, bfa53296, plasma-login-kwin_wayland-software.conf.
# The greeter and the user profile are independent. The latter can opt back into GPU composition.
[[ -s "$SDCARD/usr/share/wayland-sessions/plasma.desktop" ]] || exit_with_error "Missing Plasma Wayland"
grep -qa DrmQPainterBackend "$SDCARD/usr/lib/aarch64-linux-gnu/libkwin.so.6" ||
    exit_with_error "KWin has no DRM QPainter backend"
install -d "$SDCARD"/etc/{sddm.conf.d,xdg/plasma-workspace/env} "$SDCARD/usr/local/libexec"
cat > "$SDCARD/usr/local/libexec/a7a-greeter" <<'GREETER'
#!/bin/sh
if [ -c /dev/dri/by-path/platform-display-engine-card ]; then
    export KWIN_DRM_DEVICES=/dev/dri/by-path/platform-display-engine-card
fi
export KWIN_FORCE_SW_CURSOR=1
export KWIN_COMPOSE=Q
exec /usr/bin/kwin_wayland --drm --no-lockscreen --no-global-shortcuts --locale1 "$@"
GREETER
chmod 0755 "$SDCARD/usr/local/libexec/a7a-greeter"
cat > "$SDCARD/etc/sddm.conf.d/60-a7a-wayland.conf" <<'INI'
[General]
DisplayServer=wayland
GreeterEnvironment=QT_QUICK_BACKEND=software

[Wayland]
CompositorCommand=/usr/local/libexec/a7a-greeter
INI
cat > "$SDCARD/etc/xdg/plasma-workspace/env/a7a-pvr.sh" <<'ENV'
# Mesa 26.1 requires this opt-in for the A733 PowerVR variant.
export PVR_I_WANT_A_BROKEN_VULKAN_DRIVER=1
export KWIN_FORCE_SW_CURSOR=1
if [ -c /dev/dri/by-path/platform-display-engine-card ]; then
    export KWIN_DRM_DEVICES=/dev/dri/by-path/platform-display-engine-card
fi
ENV
chmod 0755 "$SDCARD/etc/xdg/plasma-workspace/env/a7a-pvr.sh"
display_alert "Applied A7A Wayland configuration" "SDDM software greeter, Plasma PowerVR opt-in" "info"
