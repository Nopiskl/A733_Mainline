#!/bin/sh
set -eu
cd "$HOME/a733-gpu-test/7.3.8-a733-gpu1"
. ./mesa-env.sh
export XDG_SESSION_TYPE=wayland
export XDG_CONFIG_HOME="$PWD/kwin-test-config"
export XDG_CACHE_HOME="$PWD/kwin-test-cache"
export KWIN_DRM_DEVICES=/dev/dri/by-path/platform-display-engine-card
export QT_LOGGING_RULES='kwin_core.info=true;kwin_wayland_drm.info=true'
mkdir -p "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
kwriteconfig6 --file "$XDG_CONFIG_HOME/kscreenlockerrc" --group Daemon --key Autolock --type bool false
unset GALLIUM_DRIVER MESA_LOADER_DRIVER_OVERRIDE
cp --no-preserve=mode /usr/bin/kwin_wayland ./kwin_wayland
chmod 755 ./kwin_wayland
exec dbus-run-session -- ./kwin_wayland --drm --no-lockscreen --socket a733-gpu
