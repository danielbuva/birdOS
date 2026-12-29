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
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" roadrunner "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" roadrunner "$TMP/out" >"$TMP/log" 2>&1
grep -q 'frame .* 17-typed' "$TMP/log"
# The last second has no press: nothing moves in it. (The video is lossy, so
# pictures are compared within its noise.)
# 25 frames are 0.8 s of the same picture.
[ "$(tail -n 25 "$TMP/out/roadrunner.frames" | sort | uniq -c | tr -s " " | cut -d" " -f2)" = 25 ] ||
	{ echo "roadrunner: still moving at rest"; exit 1; }
echo "roadrunner: ok"
