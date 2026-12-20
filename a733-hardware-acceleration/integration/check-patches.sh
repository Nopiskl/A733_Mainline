#!/bin/bash
# Replay the ordered patch list in a private Git index, without modifying the source.
set -euo pipefail
cd "$(dirname "$0")/.."
# Historical R9 test only. The stand-alone Linux tree is no longer kept here.
src=$(realpath -e ../linux-7.3.8) || {
    echo 'R9 requires ../linux-7.3.8. For Armbian Edge see README.md and integration/edge.py.' >&2
    exit 1
}
test "$(git -C "$src" rev-parse v7.3.8^{commit})" = 5c986616994475d0e5f56f22dfddd2fadcd2c07b
git -C ../armbian-build cat-file -e '75472e6eb96f46129ff47a49059832d25ea64ce1^{commit}'
sha256sum --quiet -c integration/patches/linux/sha256sums
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
export GIT_INDEX_FILE=$tmp/index
git -C "$src" read-tree v7.3.8
while IFS= read -r patch; do git -C "$src" apply --cached --whitespace=nowarn "$PWD/$patch"; done <integration/patches/linux/series
tree=$(git -C "$src" write-tree)
printf 'replayed tree %s\n' "$tree"
test "$tree" = d2bf386a80a18bc61e248ffc63cdf5e797d4a2a9
git -C "$src" diff --exit-code --stat
test -z "$(git -C "$src" ls-files --others --exclude-standard)"
