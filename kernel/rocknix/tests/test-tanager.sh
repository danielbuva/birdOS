#!/bin/sh
# The Tanager look: its generated letters and icons are current, both programs
# build in every variant, and the real menu runs a tour on a computer
# (apps/tanager/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-tanager.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/tanager/generate-assets.py" --check
else
	echo "skip - no Pillow, the letters were not checked"
fi
sh "$ROOT/apps/tanager/build.sh" "$TMP/theme"
grep -q tanager "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" tanager "$TMP/still" -DTANAGER_MOTION=0
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" tanager "$TMP/later" -DLOOK_ANIMATE_AFTER_APPS
clang -std=gnu11 -O0 -w -o "$TMP/date" "$ROOT/launcher/tanager/date-test.c"
"$TMP/date"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -c 'import PIL' 2>/dev/null || { echo "skip - no Pillow, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" tanager "$TMP/out" >"$TMP/log"
grep -q 'frame .* 16-home' "$TMP/log"
[ -s "$TMP/out/05-page2.png" ]
[ -s "$TMP/out/11-value.png" ]
echo "tanager: ok"
