#!/bin/sh
# The turnstone theme: both programs build, in both variants, the real menu runs a
# tour on a computer, and what it draws piece by piece is the same, picture for
# picture, as drawing everything anew (apps/turnstone/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-turnstone.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/turnstone/build.sh" "$TMP/theme"
grep -q turnstone "$TMP/theme/early/menu"
sh "$ROOT/tools/look/build.sh" turnstone "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" turnstone "$TMP/out" >"$TMP/log" 2>&1
BIRD_LOOK_FLAGS=-DTURNSTONE_ALWAYS_WHOLE python3 -B "$ROOT/tools/look/demo.py" turnstone "$TMP/whole" >"$TMP/log2" 2>&1
grep -q 'frame .* 11-back' "$TMP/log"
frames() { ffmpeg -loglevel error -i "$1" -f framemd5 - | grep -v '^#'; }
frames "$TMP/out/turnstone.mp4" >"$TMP/a"
frames "$TMP/whole/turnstone.mp4" >"$TMP/b"
[ -s "$TMP/a" ]
cmp "$TMP/a" "$TMP/b" || { echo "turnstone: a partial redraw left something behind"; exit 1; }
echo "turnstone: ok"
