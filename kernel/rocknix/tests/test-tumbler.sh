#!/bin/sh
# The tumbler theme: both programs build, in both variants, the real menu runs a
# tour on a computer, and what it draws piece by piece is the same, picture for
# picture, as drawing everything anew (apps/tumbler/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-tumbler.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/tumbler/build.sh" "$TMP/theme"
grep -q tumbler "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" tumbler "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" tumbler "$TMP/out" >"$TMP/log" 2>&1
BIRD_LOOK_FLAGS=-DTUMBLER_ALWAYS_WHOLE python3 -B "$ROOT/tools/look/demo.py" tumbler "$TMP/whole" >"$TMP/log2" 2>&1
grep -q 'frame .* 16-typed' "$TMP/log"
[ -s "$TMP/out/tumbler.frames" ]
cmp "$TMP/out/tumbler.frames" "$TMP/whole/tumbler.frames" || { echo "tumbler: a partial redraw left something behind"; exit 1; }
echo "tumbler: ok"
