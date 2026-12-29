#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fills the theme's folder: sh build.sh OUT. CC is clang (it links with lld).
# The programs are freestanding, so no C library goes with them.
set -eu
out=$1
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build"
# The card overlay stays outside early/ so the first picture never waits for it.
python3 -B "$root/tools/nightjar/generate-models.py" "$out/card/Bird/app-files/nightjar"
cp "$here/app.tsv" "$out/app.tsv"
python3 -B "$root/tools/look/sounds.py" nightjar "$out/sounds"
CC=${CC:-clang} sh "$root/tools/look/build.sh" nightjar "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp "$root/tools/wheelbird/Inter-OFL.txt" "$out/LICENSES/Inter-OFL.txt"
