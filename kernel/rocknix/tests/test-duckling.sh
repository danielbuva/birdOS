#!/bin/sh
# The Duckling theme: the package builds, the tour runs locked, and every button
# a small child can press, A aside, neither leaves the menu nor changes anything
# (apps/duckling/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-duckling.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/duckling/build.sh" "$TMP/theme"
grep -q duckling "$TMP/theme/early/menu"
[ "$(cat "$TMP"/theme/sounds/*.wav | wc -c)" -le 131072 ]
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" duckling "$TMP/out" >"$TMP/log"
grep -q 'launch_request' "$TMP/log"
{
	echo "1800 ."
	for round in 1 2 3; do
		for button in y s m b L R Z C x u d l r y m s b b b b; do echo "90 $button"; done
	done
	echo "1500 p 01-after"
} >"$TMP/mash.txt"
python3 -B "$ROOT/tools/look/demo.py" duckling "$TMP/mash" "$TMP/mash.txt" >"$TMP/log-mash"
grep -q 'frame .* 01-after' "$TMP/log-mash"
if grep -E 'launch_request|menu_lock|collection_|favorite_toggle|favorites_save|setting |exit reason' "$TMP/log-mash"; then
	echo "a child's button did something" >&2
	exit 1
fi
echo "duckling: ok"
