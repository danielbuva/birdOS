#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fills the theme's folder: sh build.sh OUT [DOWNLOADS]. CC is clang (it links
# with lld). The paintings are fetched from their author's site, checked and
# converted (tools/phoebe/make-art.py, needs Pillow and numpy); DOWNLOADS keeps
# them between builds. OUT/card is to be copied over BIRD-DATA: the start
# archive takes the first painting only.
set -eu
out=$1
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build" "$out/card/Bird/app-files/phoebe"
cp "$here/app.tsv" "$out/app.tsv"
python3 -B "$root/tools/look/sounds.py" phoebe "$out/sounds"
CC=${CC:-clang} sh "$root/tools/look/build.sh" phoebe "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
python3 -B "$root/tools/phoebe/make-art.py" "$out/.build" --cache "${2:-$out/.build/art-cache}"
mv "$out/.build/first.phb" "$out/early/first.phb"
mv "$out/.build/art.phb" "$out/card/Bird/app-files/phoebe/art.phb"
rm -rf "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp "$root/tools/xmbird/MPLUS1p-OFL.txt" "$out/LICENSES/MPLUS1p-OFL.txt"
cp "$here/CREDITS.md" "$out/LICENSES/ART-CC-BY-4.0.txt"
