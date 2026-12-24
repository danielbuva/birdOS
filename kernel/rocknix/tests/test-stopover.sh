#!/bin/sh
# The Stopover look: its generated letters and sounds are current, both programs
# and both variants build, and the real menu runs a tour on a computer
# (apps/stopover/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
python3 -c 'import PIL' 2>/dev/null && python3 -B "$ROOT/tools/stopover/generate-sound.py" --check
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-stopover.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/stopover/build.sh" "$TMP/theme"
grep -q stopover "$TMP/theme/early/menu"
sh "$ROOT/tools/look/build.sh" stopover "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
sh "$ROOT/tools/look/build.sh" stopover "$TMP/still" -DSP_FLIPS=0U
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" stopover "$TMP/out" >"$TMP/log"
grep -q 'frame .* 12-recent' "$TMP/log"
[ -s "$TMP/out/06-add-to.png" ]
echo "stopover: ok"
