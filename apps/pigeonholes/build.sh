#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fills the theme's folder: sh build.sh OUT. CC is clang (it links with lld).
# The programs are freestanding, so no C library goes with them.
set -eu
out=$1
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build" "$out/card/Bird/app-files/pigeonholes"
cp "$here/app.tsv" "$out/app.tsv"
python3 -B "$root/tools/look/sounds.py" pigeonholes "$out/sounds"
CC=${CC:-clang} sh "$root/tools/look/build.sh" pigeonholes "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
# The pictures the menu reads once it is up (needs numpy and Pillow).
python3 -B "$root/tools/pigeonholes/generate-assets.py" --card "$out/card/Bird/app-files/pigeonholes/art.bird"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp "$root/tools/pigeonholes/MPLUS1p-OFL.txt" "$out/LICENSES/MPLUS1p-OFL.txt"
