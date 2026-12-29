#!/bin/sh
# The bladebird theme: both programs build, in both variants, and the real menu
# runs a tour on a computer (apps/bladebird/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-bladebird.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/bladebird/build.sh" "$TMP/theme"
grep -q bladebird "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" bladebird "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" bladebird "$TMP/out" >"$TMP/log"
grep -q 'menu left\|frame .* 15-recent' "$TMP/log"
[ -s "$TMP/out/08-add-to.png" ]
echo "bladebird: ok"
