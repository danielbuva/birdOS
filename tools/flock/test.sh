#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# A flock look: its package builds, both programs build in both variants, the
# letters are as generated, and the real menu runs the tour on a computer, on the
# screen 720 wide and on one 640 wide. usage: test.sh NAME
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
name=${1:?usage: test.sh NAME}
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-$name.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/$name/build.sh" "$TMP/theme"
grep -q "$name" "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" "$name" "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/flock/fonts.py" --check "$name"
	[ ! -f "$ROOT/tools/$name/parts.py" ] || python3 -B "$ROOT/tools/$name/parts.py" --check
	[ ! -f "$ROOT/tools/$name/shapes.py" ] || python3 -B "$ROOT/tools/$name/shapes.py" --check
else
	echo "skip - no Pillow, the letters were not checked and the tour did not run"
	exit 0
fi
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
# A look with a Home of its own: the tour walks the nine roots, so for it the
# card says Home is Everything, and its own Home is filmed apart.
own=
if grep -q LOOK_HOME_DEFAULT "$ROOT/launcher/$name/look.h"; then
	own=1
	export BIRD_HOME_STYLE=everything
fi
python3 -B "$ROOT/tools/look/demo.py" "$name" "$TMP/out" >"$TMP/log" 2>&1
grep -q 'frame .* 14-typed' "$TMP/log" || { tail -20 "$TMP/log"; echo "$name: the tour did not finish"; exit 1; }
BIRD_LOOK_FLAGS="-DINK_SW=640 -DINK_SX=40" python3 -B "$ROOT/tools/look/demo.py" "$name" "$TMP/narrow" >"$TMP/log2" 2>&1
grep -q 'frame .* 14-typed' "$TMP/log2"
if [ -n "$own" ]; then
	unset BIRD_HOME_STYLE
	printf '1500 p 01-home\n500 d\n500 d\n500 u\n900 p 02-home\n.\n' >"$TMP/home.txt"
	python3 -B "$ROOT/tools/look/demo.py" "$name" "$TMP/made" "$TMP/home.txt" >"$TMP/log3" 2>&1
	grep -q 'frame .* 02-home' "$TMP/log3" || { tail -20 "$TMP/log3"; echo "$name: its own Home did not draw"; exit 1; }
fi
echo "$name: ok"
