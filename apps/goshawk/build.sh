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
python3 -B "$root/tools/look/sounds.py" goshawk "$out/sounds"
CC=${CC:-clang} sh "$root/tools/look/build.sh" goshawk "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
# The CC BY-SA 4.0 art is compiled into the program, which is then shared under GPL 3.
cp "$root/LICENSES/GPL-3.0.txt" "$out/LICENSES/GPL-3.0.txt"
cp "$root/tools/goshawk/chakrapetch-OFL.txt" "$out/LICENSES/ChakraPetch-OFL.txt"
# The machines are drawn from other people's models: who, and on what terms.
cp "$here/CREDITS.txt" "$out/LICENSES/Machines-CC-BY-SA-4.0.txt"
# Our own screens, the in-game menu among them, in the same colours.
cp "$here/look" "$out/look"
