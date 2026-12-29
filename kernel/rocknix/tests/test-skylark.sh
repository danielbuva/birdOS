#!/bin/sh
# The skylark theme: both programs build, in both variants, the real menu runs a
# tour on a computer, and what it draws piece by piece is the same, picture for
# picture, as drawing everything anew (apps/skylark/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-skylark.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/skylark/generate-assets.py" --check
else
	echo "skip - no Pillow, the generated letters were not checked"
fi
sh "$ROOT/apps/skylark/build.sh" "$TMP/theme"
grep -q skylark "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" skylark "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" skylark "$TMP/out" >"$TMP/log" 2>&1
BIRD_LOOK_FLAGS=-DSKYLARK_ALWAYS_WHOLE python3 -B "$ROOT/tools/look/demo.py" skylark "$TMP/whole" >"$TMP/log2" 2>&1
grep -q 'frame .* 11-back' "$TMP/log"
[ -s "$TMP/out/skylark.frames" ]
cmp "$TMP/out/skylark.frames" "$TMP/whole/skylark.frames" || { echo "skylark: a partial redraw left something behind"; exit 1; }
echo "skylark: ok"
