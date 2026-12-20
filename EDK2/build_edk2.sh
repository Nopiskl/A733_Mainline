#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Build the A733 overlay against an external TianoCore workspace.
set -eo pipefail

usage() {
    echo 'Usage: ./build_edk2.sh [--target DEBUG|RELEASE]'
    echo 'Build Radxa Cubie A7A firmware. Set EDK2_DIR, GCC_AARCH64_PREFIX and JOBS as needed.'
}

target=DEBUG
case ${1:-} in
    --target) [[ $# == 2 ]] || { usage >&2; exit 2; }; target=$2 ;;
    -h|--help) usage; exit 0 ;;
    '') [[ $# == 0 ]] || { usage >&2; exit 2; } ;;
    *) usage >&2; exit 2 ;;
esac
case $target in DEBUG|RELEASE) ;; *) usage >&2; exit 2 ;; esac

overlay=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
dsc=CubieA7A.dsc
edk2=${EDK2_DIR:-"$HOME/edk2"}
if [[ ! -f "$edk2/edksetup.sh" || ! -x "$edk2/BaseTools/Source/C/bin/GenFw" ]]; then
    echo "Prepare EDK2_DIR and build BaseTools first. See $overlay/README.md" >&2
    exit 1
fi
cd "$edk2"
if [[ -e $dsc && ! $dsc -ef "$overlay/$dsc" ]]; then
    echo "Another platform shadows this overlay in $PWD/$dsc" >&2
    exit 1
fi
export WORKSPACE=$PWD EDK_TOOLS_PATH="$PWD/BaseTools" CONF_PATH="$PWD/Conf"
export PACKAGES_PATH="$overlay${PACKAGES_PATH:+:$PACKAGES_PATH}"
export GCC_AARCH64_PREFIX=${GCC_AARCH64_PREFIX:-aarch64-linux-gnu-}
# edksetup.sh reads unset variables and changes the shell error options.
source ./edksetup.sh BaseTools || exit 1
set -eo pipefail
build -p "$dsc" -a AARCH64 -t GCC -b "$target" -n "${JOBS:-$(nproc)}"

fd="$WORKSPACE/Build/CubieA7A/${target}_GCC/FV/CUBIEA7A_EFI.fd"
test -s "$fd" || { echo "Missing firmware $fd" >&2; exit 1; }
python3 "$overlay/tools/firmware/patch-entry.py" "$fd"
