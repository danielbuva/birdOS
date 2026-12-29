#!/bin/sh
# The Lovebird theme: both programs build, in every variant, and the real menu
# runs a tour on a computer to its end (apps/lovebird/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-lovebird.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/lovebird/build.sh" "$TMP/theme"
grep -q lovebird "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" lovebird "$TMP/later" -DLOOK_ANIMATE_AFTER_APPS
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" lovebird "$TMP/still" -DLV_HOP_MS=0U -DLV_PAGE_MS=0U
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" lovebird "$TMP/out" >"$TMP/log" 2>&1
grep -q 'frame .* 01c-typed' "$TMP/log"
grep -q 'frame .* 12-value' "$TMP/log"
grep -q 'frame .* 13-home' "$TMP/log"
echo "lovebird: ok"
