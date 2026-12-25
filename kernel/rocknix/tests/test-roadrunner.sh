#!/bin/sh
# The roadrunner theme: both programs build, in both variants, the real menu runs a
# tour on a computer, and at rest nothing asks to be woken (apps/roadrunner/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-roadrunner.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/roadrunner/build.sh" "$TMP/theme"
grep -q roadrunner "$TMP/theme/early/menu"
[ -s "$TMP/theme/sounds/move.wav" ]
sh "$ROOT/tools/look/build.sh" roadrunner "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" roadrunner "$TMP/out" >"$TMP/log" 2>&1
grep -q 'frame .* 17-typed' "$TMP/log"
# The last second has no press: nothing moves in it. (The video is lossy, so
# pictures are compared within its noise.)
ffmpeg -loglevel info -sseof -1 -i "$TMP/out/roadrunner.mp4" -vf freezedetect=n=0.001:d=0.8 -f null - 2>&1 |
	grep -q freeze_start || { echo "roadrunner: still moving at rest"; exit 1; }
echo "roadrunner: ok"
