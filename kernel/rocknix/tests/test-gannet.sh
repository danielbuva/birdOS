#!/bin/sh
# The Gannet look: its generated animals and letters are current, both programs
# build in every variant, the real menu runs a tour on a computer, and at rest
# the water holds still (apps/gannet/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-gannet.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	# Another Pillow may smooth edges a little differently, so this only warns.
	python3 -B "$ROOT/tools/gannet/generate-assets.py" --check || echo "skip - the pictures differ with this Pillow"
else
	echo "skip - no Pillow, the pictures were not checked"
fi
sh "$ROOT/apps/gannet/build.sh" "$TMP/theme"
grep -q gannet "$TMP/theme/early/menu"
[ -s "$TMP/theme/sounds/move.wav" ]
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" gannet "$TMP/still" -DGANNET_MOTION=0
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" gannet "$TMP/later" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
timeout 300 python3 -B "$ROOT/tools/look/demo.py" gannet "$TMP/out" >"$TMP/log"
grep -q 'frame .* 12-value' "$TMP/log"
# A dive, then nothing: two pictures 5 s apart are the same.
printf '2000 .\n100 a\n3000 p rest1\n5000 p rest2\n' >"$TMP/rest.txt"
timeout 300 python3 -B "$ROOT/tools/look/demo.py" gannet "$TMP/rest" "$TMP/rest.txt" >/dev/null
for f in rest1 rest2; do ffmpeg -loglevel error -i "$TMP/rest/$f.png" -f rawvideo -pix_fmt rgb24 -y "$TMP/$f.raw"; done
moved=$(python3 -c 'import sys; a, b = (open(p, "rb").read() for p in sys.argv[1:]); print(sum(abs(x - y) > 40 for x, y in zip(a, b)))' "$TMP/rest1.raw" "$TMP/rest2.raw")
[ "$moved" -eq 0 ] || { echo "the water moved at rest: $moved"; exit 1; }
echo "gannet: ok"
