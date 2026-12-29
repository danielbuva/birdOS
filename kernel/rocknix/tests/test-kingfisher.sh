#!/bin/sh
# The Kingfisher look: its generated letters and icons are current, both programs
# build in every variant, and the real menu runs a tour on a computer
# (apps/kingfisher/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-kingfisher.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/kingfisher/generate-assets.py" --check
else
	echo "skip - no Pillow, the letters and icons were not checked"
fi
sh "$ROOT/apps/kingfisher/build.sh" "$TMP/theme"
grep -q kingfisher "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" kingfisher "$TMP/still" -DKINGFISHER_MOTION=0
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" kingfisher "$TMP/later" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" kingfisher "$TMP/out" >"$TMP/log"
grep -q 'frame .* 13-value' "$TMP/log"
[ -s "$TMP/out/08-add.png" ]
echo "kingfisher: ok"
