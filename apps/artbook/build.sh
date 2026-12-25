#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fills the theme's folder: sh build.sh OUT PACK [card]. CC is clang (it links
# with lld). PACK is what tools/artbook/make-pack.py wrote: the art is the
# theme's, under its own terms, and is never in this repository.
# With "card", the systems' art is left out of the start and put in OUT/card,
# to be copied over BIRD-DATA.
set -eu
out=$1
pack=$2
where=${3:-start}
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
[ -f "$pack/first.abn" ] && [ -f "$pack/systems.abn" ] && [ -f "$pack/CREDITS.txt" ] ||
	{ echo "$pack is not a pack of make-pack.py" >&2; exit 2; }
mkdir -p "$out/bin" "$out/early" "$out/LICENSES" "$out/.build"
cp "$here/app.tsv" "$out/app.tsv"
python3 -B "$root/tools/look/sounds.py" artbook "$out/sounds"
CC=${CC:-clang} sh "$root/tools/look/build.sh" artbook "$out/.build"
mv "$out/.build/bird-launcher" "$out/bin/menu"
mv "$out/.build/bird-launcher-early" "$out/early/menu"
rmdir "$out/.build"
cp "$pack/first.abn" "$out/early/first.abn"
if [ "$where" = card ]; then
	mkdir -p "$out/card/Bird/app-files/artbook"
	cp "$pack/systems.abn" "$out/card/Bird/app-files/artbook/"
else
	cp "$pack/systems.abn" "$out/early/systems.abn"
fi
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
cp "$pack/CREDITS.txt" "$out/LICENSES/ART-BOOK-NEXT-CC-BY-NC-SA.txt"
