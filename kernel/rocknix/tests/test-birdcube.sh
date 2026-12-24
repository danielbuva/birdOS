#!/bin/sh
# The birdcube theme: both programs build, with and without the parts that are
# measured against each other, and the real menu runs a tour on a computer
# (apps/birdcube/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-birdcube.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/birdcube/build.sh" "$TMP/theme"
grep -q birdcube "$TMP/theme/early/menu"
sh "$ROOT/tools/look/build.sh" birdcube "$TMP/still" -DCUBE_SWAY_MS=0U -DCUBE_INTRO_MS=0U -DCUBE_BURST_MS=0U
sh "$ROOT/tools/look/build.sh" birdcube "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
sh "$ROOT/tools/look/build.sh" birdcube "$TMP/faithful" -DCUBE_DIVE_FAITHFUL=1
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" birdcube "$TMP/out" >"$TMP/log"
grep -q 'menu left' "$TMP/log"
[ -s "$TMP/out/11-add-to.png" ]
echo "birdcube: ok"
