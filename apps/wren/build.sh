#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Draws the themes made with the theme maker (docs/THEME_EDITOR.md): Plumage's program
# built with the machine that runs a theme's own program. It is a package of its own,
# so a card without a made theme pays nothing for that machine. CC is clang.
# usage: sh build.sh OUT
set -eu
out=$1
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build"
cp "$here/app.tsv" "$out/app.tsv"
CC=${CC:-clang} BIRD_LOOK_FLAGS="${BIRD_LOOK_FLAGS:-} -DPL_PROGRAMS=1 -DPL_APP=\"wren\"" \
	sh "$root/tools/look/build.sh" plumage "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
