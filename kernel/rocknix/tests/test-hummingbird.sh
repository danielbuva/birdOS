#!/bin/sh
# The Hummingbird theme: both programs build, the real menu runs a tour on a
# computer, and drawing only the rectangle that changed gives the same film as
# drawing every frame whole (apps/hummingbird/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-hummingbird.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/hummingbird/build.sh" "$TMP/theme"
grep -q hummingbird "$TMP/theme/early/menu"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" hummingbird "$TMP/out" >"$TMP/log"
[ -s "$TMP/out/17-rows.png" ]
BIRD_LOOK_FLAGS=-DHB_WHOLE python3 -B "$ROOT/tools/look/demo.py" hummingbird "$TMP/whole" >"$TMP/log-whole"
[ -s "$TMP/out/hummingbird.frames" ]
cmp "$TMP/out/hummingbird.frames" "$TMP/whole/hummingbird.frames" || { echo "a rectangle left something behind"; exit 1; }
echo "hummingbird: ok"
