#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# A classic frontend: its package and both programs build, Home is the consoles
# until the person says otherwise, and a game opens two presses from there.
# usage: test.sh NAME
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
name=${1:?usage: test.sh NAME}
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)" = Linux ] || { echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-$name.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/$name/build.sh" "$TMP/theme"
grep -q "$name" "$TMP/theme/early/menu"
python3 -c 'import PIL' 2>/dev/null && command -v ffmpeg >/dev/null ||
	{ echo "skip - no Pillow or ffmpeg, the menu did not run"; exit 0; }
film() { # film NAME SCRIPT
	printf '%b' "$2" >"$TMP/$1.txt"
	python3 -B "$ROOT/tools/look/demo.py" "$name" "$TMP/$1" "$TMP/$1.txt" >"$TMP/$1.log" 2>&1 || true
}
# A console, right to the next one's games, then a game.
film play '1500 a\n2500 r\n3500 a\n'
grep -q 'menu left with 10' "$TMP/play.log" || { tail -5 "$TMP/play.log"; echo "$name: A A did not open a game"; exit 1; }
# Home is the consoles with no word on the card, and A on Play opens a page
# where the person chose Everything.
film usual '2000 p home\n'
BIRD_HOME_STYLE=everything; export BIRD_HOME_STYLE
film all '1500 a\n2500 a\n3000 p page\n'
BIRD_HOME_STYLE=systems; export BIRD_HOME_STYLE
film systems '2000 p home\n'
unset BIRD_HOME_STYLE
cmp "$TMP/usual/home.png" "$TMP/systems/home.png" || { echo "$name: Home is not the consoles by default"; exit 1; }
! grep -q 'menu left with 10' "$TMP/all.log" || { echo "$name: Everything was not kept"; exit 1; }
echo "$name: ok"
