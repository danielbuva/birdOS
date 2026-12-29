#!/bin/sh
# The jay theme: both programs build, in both variants, the real menu runs a
# tour on a computer, and what it draws piece by piece is the same, picture for
# picture, as drawing everything anew (apps/jay/README.md).
set -eu
export BIRD_HOME_STYLE=everything # the tour walks the nine roots; the look itself opens on games
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-jay.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/jay/build.sh" "$TMP/theme"
grep -q jay "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" jay "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
python3 -c "import PIL" 2>/dev/null && python3 -B "$ROOT/tools/jay/generate-assets.py" --check
clang -O0 -std=gnu11 -w -I"$ROOT/launcher" "$ROOT/kernel/rocknix/tests/jay-note-host.c" -o "$TMP/note"
"$TMP/note"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" jay "$TMP/out" >"$TMP/log" 2>&1
BIRD_LOOK_FLAGS=-DJAY_ALWAYS_WHOLE python3 -B "$ROOT/tools/look/demo.py" jay "$TMP/whole" >"$TMP/log2" 2>&1
grep -q 'frame .* 16-typed' "$TMP/log"
[ -s "$TMP/out/jay.frames" ]
cmp "$TMP/out/jay.frames" "$TMP/whole/jay.frames" || { echo "jay: a partial redraw left something behind"; exit 1; }
echo "jay: ok"
