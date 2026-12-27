#!/bin/sh
# The Pigeonholes theme: its generated letters and icons are current, both programs
# build, and the real menu runs a tour on a computer (apps/pigeonholes/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-pigeonholes.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/pigeonholes/build.sh" "$TMP/theme"
grep -q pigeonholes "$TMP/theme/early/menu"
clang -O2 -std=gnu11 -w -I"$ROOT/launcher" "$ROOT/kernel/rocknix/tests/pigeonholes-date-host.c" -o "$TMP/date"
"$TMP/date"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" pigeonholes "$TMP/out" >"$TMP/log"
grep -q 'menu left\|frame .* 12-quit' "$TMP/log"
[ -s "$TMP/out/06-open.png" ]
echo "pigeonholes: ok"
