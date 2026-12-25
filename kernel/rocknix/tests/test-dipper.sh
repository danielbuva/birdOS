#!/bin/sh
# The Dipper theme: both programs build, the real menu runs a tour on a
# computer, and drawing only the rectangle that changed gives the same film as
# drawing every frame whole (apps/dipper/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-dipper.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/dipper/build.sh" "$TMP/theme"
grep -q dipper "$TMP/theme/early/menu"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" dipper "$TMP/out" >"$TMP/log"
[ -s "$TMP/out/19-rows.png" ]
BIRD_LOOK_FLAGS=-DDIPPER_WHOLE python3 -B "$ROOT/tools/look/demo.py" dipper "$TMP/whole" >"$TMP/log-whole"
for film in out whole; do
	ffmpeg -loglevel error -i "$TMP/$film/dipper.mp4" -f framemd5 - >"$TMP/$film.md5"
done
cmp "$TMP/out.md5" "$TMP/whole.md5" || { echo "a rectangle left something behind"; exit 1; }
echo "dipper: ok"
