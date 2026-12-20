#!/usr/bin/env bash
# Create a new Armbian USERPATCHES_PATH. Never merge into an existing directory.
set -euo pipefail

root=$(cd -- "$(dirname -- "$0")" && pwd -P)
extra=no
if [[ ${1:-} == --with-accelerators ]]; then
    extra=yes
    shift
fi
if [[ $# != 1 || -z $1 || $1 == -* ]]; then
    echo "Usage: $0 [--with-accelerators] NEW_DIRECTORY" >&2
    exit 2
fi

dest=$(realpath -m -- "$1")
if [[ $dest == "$root/userpatches"/* || $dest == "$root/optional"/* || $dest =~ [[:space:]] ]]; then
    echo "Choose an output path outside the source overlays, without whitespace." >&2
    exit 2
fi
(cd "$root" && sha256sum --quiet -c SHA256SUMS)
mkdir -- "$1"
cp -a -- "$root/userpatches/." "$dest/"
if [[ $extra == yes ]]; then
    cp -a -- "$root/optional/accelerators/." "$dest/"
fi
printf '%s\n' "$dest"
