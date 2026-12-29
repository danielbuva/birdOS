#!/bin/sh
# The Lifelist theme: its generated plates and letters are current, both
# programs build in each variant, and the real menu runs a tour on a computer
# (apps/lifelist/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-lifelist.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/lifelist/generate-assets.py" --check
else
	echo "skip - no Pillow, the generated plates were not compared"
fi
sh "$ROOT/apps/lifelist/build.sh" "$TMP/theme"
grep -q lifelist "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" lifelist "$TMP/still" -DLL_TURN_MS=0U
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" lifelist "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
clang -O0 -std=gnu11 -w -I"$ROOT/launcher" "$ROOT/kernel/rocknix/tests/lifelist-note-host.c" -o "$TMP/note"
"$TMP/note"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" lifelist "$TMP/out" >"$TMP/log"
grep -q 'frame .* 13-recent' "$TMP/log"
[ -s "$TMP/out/09-add.png" ]
echo "lifelist: ok"
