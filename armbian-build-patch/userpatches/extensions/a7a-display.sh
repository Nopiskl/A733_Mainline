# Load A733 firmware during early DRM probing. Keep enough CMA for 1080p scanout.
function post_customize_image__a7a_display() {
    [[ $BOARD == radxa-cubie-a7a && $BRANCH == edge && ${A7A_KDE:-no} == yes ]] ||
        exit_with_error "Unexpected target for a7a-display"
    local fw=usr/lib/firmware/powervr/rogue_36.56.104.183_v1.fw
    [[ -s "$SDCARD/$fw" ]] || exit_with_error "Missing A733 firmware" "$fw"
    install -Dm755 "$USERPATCHES_PATH/a7a-kde/a7a-powervr" "$SDCARD/etc/initramfs-tools/hooks/a7a-powervr"
    install -Dm755 "$USERPATCHES_PATH/a7a-kde/90-a7a-compositor.sh" \
        "$SDCARD/etc/skel/.config/plasma-workspace/env/90-a7a-compositor.sh"
    install -d "$SDCARD/etc/modules-load.d" "$SDCARD/etc/systemd/system/multi-user.target.wants"
    printf '%s\n' sun50i_cpufreq_nvmem > "$SDCARD/etc/modules-load.d/a7a-cpufreq.conf"
    install -Dm644 "$USERPATCHES_PATH/a7a-kde/a7a-cpu-guard.service" "$SDCARD/etc/systemd/system/a7a-cpu-guard.service"
    ln -sfn ../a7a-cpu-guard.service "$SDCARD/etc/systemd/system/multi-user.target.wants/a7a-cpu-guard.service"
}

function image_specific_armbian_env_ready__a7a_display() {
    local envfile="$SDCARD/boot/armbianEnv.txt"
    if grep -q '^extraargs=' "$envfile"; then
        sed -Ei '/^extraargs=/ { s/^extraargs=cma=[^[:space:]]*[[:space:]]*/extraargs=/; s/[[:space:]]+cma=[^[:space:]]*//g; s/[[:space:]]*$/ cma=128M/; s/^extraargs= /extraargs=/; }' "$envfile"
    else
        printf '\nextraargs=cma=128M\n' >> "$envfile"
    fi
    grep -Eq '^extraargs=(.* )?cma=128M$' "$envfile" || exit_with_error "Missing A733 CMA reservation"
}

function extension_prepare_config__a7a_display_suffix() {
    EXTRA_IMAGE_SUFFIXES+=("_cma128")
}
