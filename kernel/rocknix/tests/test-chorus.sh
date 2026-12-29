#!/bin/sh
# The Dawn Chorus look: its generated letters are current, its sounds are made,
# both programs build in every variant, and the real menu runs a tour on a
# computer (apps/chorus/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-chorus.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/chorus/generate-assets.py" --check
else
	echo "skip - no Pillow, the letters were not checked"
fi
python3 -B "$ROOT/tools/chorus/sounds.py" "$TMP/sounds"
[ -s "$TMP/sounds/click.wav" ] && [ -s "$TMP/sounds/nightingale.wav" ] || false
sh "$ROOT/apps/chorus/build.sh" "$TMP/theme"
grep -q chorus "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" chorus "$TMP/still" -DCHORUS_MOTION=0
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" chorus "$TMP/later" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" chorus "$TMP/out" >"$TMP/log"
grep -q 'menu left\|frame .* 12-value' "$TMP/log"
[ -s "$TMP/out/09-add.png" ]
echo "chorus: ok"
