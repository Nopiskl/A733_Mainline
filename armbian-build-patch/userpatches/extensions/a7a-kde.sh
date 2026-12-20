# Use the Armbian Plasma session and retain console access on the Cubie A7A.
function post_customize_image__a7a_kde() {
    [[ ${A7A_KDE:-no} == yes && $BOARD == radxa-cubie-a7a && $BRANCH == edge &&
        $RELEASE == trixie && $BUILD_DESKTOP == yes && $DESKTOP_ENVIRONMENT == kde-plasma ]] ||
        exit_with_error "Unexpected target for the A7A KDE extension"

    display_alert "Installing Mesa PowerVR and Zink" "Trixie backports" "info"
    use_clean_environment=yes apt_logging="-q" chroot_sdcard_apt_get_install \
        mesa-vulkan-drivers/trixie-backports libgl1-mesa-dri/trixie-backports \
        mesa-libgallium/trixie-backports libegl-mesa0/trixie-backports \
        libglx-mesa0/trixie-backports libgbm1/trixie-backports \
        libdrm-tests mesa-utils vulkan-tools wayland-utils xwayland openssh-server

    local f
    for f in usr/bin/kwin_wayland usr/bin/startplasma-wayland usr/bin/sddm \
        usr/share/wayland-sessions/plasma.desktop usr/share/vulkan/icd.d/powervr_mesa_icd.json \
        usr/lib/aarch64-linux-gnu/libvulkan_powervr_mesa.so usr/lib/aarch64-linux-gnu/dri/zink_dri.so \
        usr/lib/aarch64-linux-gnu/dri/swrast_dri.so; do
        [[ -s "$SDCARD/$f" ]] || exit_with_error "Missing A7A desktop component" "$f"
    done
    install -d "$SDCARD"/etc/systemd/{sleep.conf.d,logind.conf.d,system} "$SDCARD"/usr/local/bin
    cat > "$SDCARD/etc/systemd/sleep.conf.d/90-a7a-awake.conf" <<'AWAKE'
[Sleep]
AllowSuspend=no
AllowHibernation=no
AllowSuspendThenHibernate=no
AllowHybridSleep=no
AWAKE
    printf '[Login]\nIdleAction=ignore\n' > "$SDCARD/etc/systemd/logind.conf.d/90-a7a-awake.conf"
    for f in sleep suspend hibernate hybrid-sleep suspend-then-hibernate; do
        ln -sfn /dev/null "$SDCARD/etc/systemd/system/$f.target"
    done
    install -m 0755 "$USERPATCHES_PATH/a7a-kde/a7a-pvr" "$SDCARD/usr/local/bin/"
    install -m 0755 "$USERPATCHES_PATH/a7a-kde/a7a-gpu-check" "$SDCARD/usr/local/bin/"
    display_alert "Verified A7A Plasma and Mesa files" "Wayland, Vulkan, Zink and software fallback" "info"
}
