# Use the builder's QEMU for systemd-sysusers on hosts with old binfmt handlers.
function pre_install_distribution_specific__a7a_build_qemu() {
    [[ $ARCH == arm64 && $BOARD == radxa-cubie-a7a ]] || return 0
    local cmd="$SDCARD/usr/bin/systemd-sysusers" tmp="$SDCARD/run/a7a-build"
    [[ -x "$cmd" && -x "$SDCARD/usr/bin/qemu-aarch64" ]] || exit_with_error "Missing sysusers or QEMU"
    mkdir -p "$tmp"
    cp "$cmd" "$tmp/sysusers"
    cat > "$tmp/invoke" <<'EOF'
#!/bin/sh
exec /usr/bin/qemu-aarch64 /run/a7a-build/sysusers "$@"
EOF
    chmod 755 "$tmp/invoke"
    mount --bind "$tmp/invoke" "$cmd"
    display_alert "Using builder QEMU for systemd-sysusers" "temporary bind mount" "info"
}
function post_post_debootstrap_tweaks__a7a_build_qemu() {
    [[ $ARCH == arm64 && $BOARD == radxa-cubie-a7a ]] || return 0
    local cmd="$SDCARD/usr/bin/systemd-sysusers" tmp="$SDCARD/run/a7a-build"
    umount "$cmd"
    cmp "$cmd" "$tmp/sysusers"
    rm -f "$tmp/invoke" "$tmp/sysusers"
    rmdir "$tmp"
    display_alert "Verified original systemd-sysusers" "builder QEMU helper removed" "info"
}
