#!/bin/sh
# The Warbler look: its packed skin is current, both programs build, and the real
# menu runs a tour on a computer (apps/warbler/README.md).
set -eu
export BIRD_HOME_STYLE=everything # the tour walks the nine roots; the look itself opens on games
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
python3 -B "$ROOT/tools/warbler/generate.py" --check
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-warbler.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/warbler/build.sh" "$TMP/theme"
grep -q warbler "$TMP/theme/early/menu"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" warbler "$TMP/out" >"$TMP/log"
[ -s "$TMP/out/04-add-to.png" ]
echo "warbler: ok"
