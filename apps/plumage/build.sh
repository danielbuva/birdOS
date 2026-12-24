#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fills the theme's folder. CC is clang (it links with lld).
# sh build.sh OUT                without a theme, the one that is given out: it draws
#                                the person's own files on the card, and the plain menu
#                                while there are none (docs/ES_THEMES.md).
# sh build.sh OUT PACK CREDITS   with one theme in it. PACK is what
#   tools/es-theme/convert.mjs wrote, CREDITS a text file with the theme's author, source
#   and licence. The art is the theme's, under its own terms, and is never in this
#   repository. OUT/card is to be copied over BIRD-DATA.
set -eu
out=$1
pack=${2:-}
credits=${3:-}
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
if [ -n "$pack" ]; then
	[ -f "$pack/start.bird" ] && [ -f "$pack/theme.bird" ] || { echo "$pack is not a pack of convert.mjs" >&2; exit 2; }
	[ -s "$credits" ] || { echo "no credits: whose theme is it, and under what licence?" >&2; exit 2; }
fi
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build"
cp "$here/app.tsv" "$out/app.tsv"
CC=${CC:-clang} sh "$root/tools/look/build.sh" plumage "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
if [ -n "$pack" ]; then
	mkdir -p "$out/card/Bird/app-files/plumage"
	cp "$pack/start.bird" "$out/early/start.bird"
	cp "$pack/theme.bird" "$out/card/Bird/app-files/plumage/theme.bird"
	cp "$credits" "$out/LICENSES/THEME-CREDITS.txt"
fi
