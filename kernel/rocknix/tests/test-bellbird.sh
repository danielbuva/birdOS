#!/bin/sh
# The Bellbird look: its generated letters are current, the package's programs
# and sounds are made, both variants build, and the real menu runs a tour on a
# computer (apps/bellbird/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-bellbird.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/bellbird/generate-assets.py" --check
else
	echo "skip - no Pillow, the letters were not checked"
fi
sh "$ROOT/apps/bellbird/build.sh" "$TMP/theme"
grep -q bellbird "$TMP/theme/early/menu"
[ -s "$TMP/theme/sounds/move.wav" ]
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" bellbird "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" bellbird "$TMP/still" -DBB_STILL
command -v ffmpeg >/dev/null && python3 -c 'import PIL' 2>/dev/null ||
	{ echo "skip - no ffmpeg or Pillow, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" bellbird "$TMP/out" >"$TMP/log"
grep -q 'frame .* 15-quit' "$TMP/log"
[ -s "$TMP/out/06-no-art.png" ]
echo "bellbird: ok"
