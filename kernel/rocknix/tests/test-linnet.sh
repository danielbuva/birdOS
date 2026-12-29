#!/bin/sh
# The Linnet theme: its generated plants and letters are current, both programs
# build in each variant, and the real menu runs a tour on a computer
# (apps/linnet/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-linnet.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/linnet/build.sh" "$TMP/theme"
grep -q linnet "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" linnet "$TMP/still" -DLN_TURN_MS=0U
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" linnet "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
# The pictures are compared where this Pillow draws them as it did: another
# version may round a pixel differently.
if python3 -c 'import PIL, sys; sys.exit(PIL.__version__ != "13.0.0")' 2>/dev/null &&
	python3 -c 'import numpy' 2>/dev/null; then
	python3 -B "$ROOT/tools/linnet/generate-assets.py" --check
else
	echo "skip - another Pillow, the generated plants were not compared"
fi
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" linnet "$TMP/out" >"$TMP/log"
grep -q 'frame .* 17-start' "$TMP/log"
[ -s "$TMP/out/09-add.png" ]
echo "linnet: ok"
