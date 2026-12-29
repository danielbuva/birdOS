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
# Pillow and FreeType versions can change the packed lengths. Compile both
# programs with the offsets and file tag from this exact run.
python3 -B "$root/tools/pigeonholes/generate-assets.py" --header "$out/.build/art.h" \
    --card "$out/card/Bird/app-files/pigeonholes/art.bird"
CC=${CC:-clang} sh "$root/tools/look/build.sh" pigeonholes "$out/.build" -include "$out/.build/art.h"
rm "$out/.build/art.h"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp "$root/tools/pigeonholes/MPLUS1p-OFL.txt" "$out/LICENSES/MPLUS1p-OFL.txt"
cp "$root/tools/pigeonholes/Nunito-OFL.txt" "$out/LICENSES/Nunito-OFL.txt"
