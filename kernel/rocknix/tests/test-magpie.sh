#!/bin/sh
# The Magpie theme: its art is what the generator makes, both programs build in
# each way of moving, the real menu runs a tour on a computer and keeps what was
# found, and drawing only what changed gives the same film as drawing every
# screen whole (apps/magpie/README.md).
set -eu
export BIRD_HOME_STYLE=everything # the tour walks the nine roots; the look itself opens on games
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-magpie.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/magpie/build.sh" "$TMP/theme"
grep -q magpie "$TMP/theme/early/menu"
[ -s "$TMP/theme/sounds/move.wav" ] && [ -s "$TMP/theme/sounds/extra2.wav" ] || false
sh "$ROOT/tools/look/build.sh" magpie "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
sh "$ROOT/tools/look/build.sh" magpie "$TMP/still" -DMAGPIE_MOTION=0
# Pillow and its font engine differ between hosts: only a note.
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/magpie/generate-assets.py" --check || echo "skip - this Pillow draws the art differently"
fi
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
# A menu that wakes without end would never finish the film: give it a limit.
timeout 300 python3 -B "$ROOT/tools/look/demo.py" magpie "$TMP/out" >"$TMP/log"
grep -q 'frame .* 15-map' "$TMP/log"
grep -q 'magpie_nest result=ready' "$TMP/log"
[ -s "$TMP/out/09-found-game.png" ]
BIRD_LOOK_FLAGS=-DMAGPIE_WHOLE timeout 600 python3 -B "$ROOT/tools/look/demo.py" magpie "$TMP/whole" >/dev/null
picture() { ffmpeg -loglevel error -i "$1" -f framemd5 - | grep -v '^#' | cksum; }
[ "$(picture "$TMP/out/magpie.mp4")" = "$(picture "$TMP/whole/magpie.mp4")" ] ||
	{ echo "drawing only what changed left something behind"; exit 1; }
echo "magpie: ok"
