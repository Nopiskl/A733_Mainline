# Apply the A7A Wayland settings only to the local Plasma image.
if [[ ${A7A_KDE:-no} == yes && $BOARD == radxa-cubie-a7a && $BRANCH == edge &&
      $RELEASE == trixie && $BUILD_DESKTOP == yes && $DESKTOP_ENVIRONMENT == kde-plasma ]]; then
    source "$USERPATCHES_PATH/a7a-kde/wayland.sh"
fi
