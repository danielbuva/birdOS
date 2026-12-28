#!/bin/sh
# Art Book Next's look: both programs build, and the real menu runs its tour on a
# computer without a pack, which must give the plain menu (apps/artbook/README.md).
# With ART_BOOK_NEXT set to a checkout of the theme, the pack is made and filmed too.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-artbook.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/tools/look/build.sh" artbook "$TMP/out"
grep -q artbook "$TMP/out/bird-launcher-early"
command -v ffmpeg >/dev/null && python3 -c 'import PIL' 2>/dev/null ||
	{ echo "skip - no ffmpeg or Pillow, the tour did not run"; exit 0; }
mkdir "$TMP/none"
python3 -B "$ROOT/tools/artbook/demo.py" "$TMP/none" "$TMP/plain" >"$TMP/log" 2>&1
[ -s "$TMP/plain/home.png" ]
if [ -n "${ART_BOOK_NEXT:-}" ]; then
	python3 -I "$ROOT/tools/artbook/make-pack.py" "$ART_BOOK_NEXT" "$TMP/pack"
	python3 -B "$ROOT/tools/artbook/demo.py" "$TMP/pack" "$TMP/themed" >"$TMP/log" 2>&1
	[ -s "$TMP/themed/games-art.png" ]
	! cmp -s "$TMP/plain/home.png" "$TMP/themed/home.png" || false
fi
echo "artbook: ok"
