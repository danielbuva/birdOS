#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fills the theme's folder: sh build.sh OUT. CC is clang (it links with lld).
# The programs are freestanding, so no C library goes with them.
set -eu
out=$1
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build"
cp "$here/app.tsv" "$out/app.tsv"
python3 -B "$root/tools/look/sounds.py" waxbill "$out/sounds"
CC=${CC:-clang} sh "$root/tools/look/build.sh" waxbill "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp "$root/tools/tanager/Quicksand-OFL.txt" "$out/LICENSES/Quicksand-OFL.txt"
cp "$root/tools/waxbill/art/LICENSE-CC0.txt" "$out/LICENSES/GamePal-CC0.txt"
# Our own screens, the in-game menu among them, in the same colours.
cp "$here/look" "$out/look"
