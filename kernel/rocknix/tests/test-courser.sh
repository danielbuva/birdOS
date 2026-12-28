#!/bin/sh
# The courser theme: both programs build, in both variants, the real menu runs a
# tour on a computer, and what it draws piece by piece is the same, picture for
# picture, as drawing everything anew (apps/courser/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-courser.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/courser/build.sh" "$TMP/theme"
grep -q courser "$TMP/theme/early/menu"
sh "$ROOT/tools/look/build.sh" courser "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
# The tour walks the nine roots, so the card says Home is Everything.
export BIRD_HOME_STYLE=everything
python3 -B "$ROOT/tools/look/demo.py" courser "$TMP/out" >"$TMP/log" 2>&1
BIRD_LOOK_FLAGS=-DCOURSER_ALWAYS_WHOLE python3 -B "$ROOT/tools/look/demo.py" courser "$TMP/whole" >"$TMP/log2" 2>&1
grep -q 'frame .* 22-typed' "$TMP/log"
frames() { ffmpeg -loglevel error -i "$1" -f framemd5 - | grep -v '^#'; }
frames "$TMP/out/courser.mp4" >"$TMP/a"
frames "$TMP/whole/courser.mp4" >"$TMP/b"
[ -s "$TMP/a" ]
cmp "$TMP/a" "$TMP/b" || { echo "courser: a partial redraw left something behind"; exit 1; }
# And the Home it has until the card says otherwise, drawn both ways.
unset BIRD_HOME_STYLE
printf '1500 p 01-home\n500 r\n500 d\n500 r\n500 r\n500 a\n900 r\n900 b\n900 d\n900 p 02-home\n.\n' >"$TMP/home.txt"
python3 -B "$ROOT/tools/look/demo.py" courser "$TMP/made" "$TMP/home.txt" >"$TMP/log3" 2>&1
BIRD_LOOK_FLAGS=-DCOURSER_ALWAYS_WHOLE python3 -B "$ROOT/tools/look/demo.py" courser "$TMP/made-whole" "$TMP/home.txt" >"$TMP/log4" 2>&1
frames "$TMP/made/courser.mp4" >"$TMP/c"
frames "$TMP/made-whole/courser.mp4" >"$TMP/d"
[ -s "$TMP/c" ]
cmp "$TMP/c" "$TMP/d" || { echo "courser: a partial redraw of Home left something behind"; exit 1; }
if python3 -c 'import PIL' 2>/dev/null; then
    python3 -B "$ROOT/tools/courser/note-test.py"
else
    echo "skip - no Pillow, note ink was not checked"
fi
echo "courser: ok"
