#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# A look that shows covers on a games-first Home (launcher/bird-covers.h): with
# pictures on the card its Home differs, on the usual Home it does not, and A
# still opens the first game. usage: home-covers.sh NAME...
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)" = Linux ] || { echo "SKIP: the film runner needs Linux"; exit 77; }
python3 -c 'import PIL' 2>/dev/null && command -v ffmpeg >/dev/null ||
	{ echo "SKIP: needs Pillow and ffmpeg"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-covers.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
printf '1500 r\n2000 p home\n500 a\n500 q\n' >"$TMP/script"
# The pictures are the sample library's (library.py), which fetches them once.
python3 -B "$ROOT/tools/look/library.py" --png "$TMP/covers" >"$TMP/covers.log" 2>&1 ||
	{ echo "SKIP: the sample library's covers could not be fetched"; exit 77; }
# Bunting's card installs the Scraper; its own art is for other names, so without
# the library there is none.
film() { # look style no-covers out
	BIRD_HOME_STYLE=$2 BIRD_CARD="$ROOT/tools/bunting/card.py" BIRD_NO_COVERS=$3 python3 -B "$ROOT/tools/look/demo.py" "$1" "$TMP/$4" \
		"$TMP/script" >"$TMP/$4.log" 2>&1 || true
	[ -s "$TMP/$4/home.png" ] || { tail -5 "$TMP/$4.log"; echo "$1: $4 did not finish"; exit 1; }
}
for name; do
	film "$name" games "" "$name-pictures"
	film "$name" games 1 "$name-none"
	! cmp -s "$TMP/$name-pictures/home.png" "$TMP/$name-none/home.png" ||
		{ echo "$name: no cover on a games-first Home"; exit 1; }
	grep -q 'menu left with 10' "$TMP/$name-pictures.log" ||
		{ tail -5 "$TMP/$name-pictures.log"; echo "$name: A did not open a game"; exit 1; }
	film "$name" "" "" "$name-usual"
	film "$name" "" 1 "$name-usual-none"
	cmp -s "$TMP/$name-usual/home.png" "$TMP/$name-usual-none/home.png" ||
		{ echo "$name: pictures changed the usual Home"; exit 1; }
	echo "$name: ok"
done
