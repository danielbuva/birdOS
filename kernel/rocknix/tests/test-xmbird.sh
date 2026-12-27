#!/bin/sh
# The xmbird theme: its generated letters and icons are current, both programs
# build, and the real menu runs a tour on a computer (apps/xmbird/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-xmbird.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/xmbird/build.sh" "$TMP/theme"
grep -q xmbird "$TMP/theme/early/menu"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" xmbird "$TMP/out" >"$TMP/log"
grep -q 'menu left\|frame .* 12-recent' "$TMP/log"
[ -s "$TMP/out/06-add-to.png" ]
# The PS3's order of columns: right of Play stands Recent, so A there opens a game.
printf '1500 r\n900 a\n1500 p after\n' >"$TMP/script"
python3 -B "$ROOT/tools/look/demo.py" xmbird "$TMP/order" "$TMP/script" >"$TMP/order.log" 2>&1 ||
	{ tail -5 "$TMP/order.log"; exit 1; }
grep -q 'menu left with 10' "$TMP/order.log" || { tail -5 "$TMP/order.log"; echo "xmbird: Recent is not right of Play"; exit 1; }
echo "xmbird: ok"
