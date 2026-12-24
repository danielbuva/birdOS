#!/bin/sh
# The Jotter theme: its generated letters and icons are current, both programs
# build, and the real menu runs a tour on a computer (apps/jotter/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-jotter.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/jotter/build.sh" "$TMP/theme"
grep -q jotter "$TMP/theme/early/menu"
if python3 -c "import PIL" 2>/dev/null; then python3 -B "$ROOT/tools/jotter/generate-assets.py" --check; fi
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" jotter "$TMP/out" >"$TMP/log"
grep -q 'menu left\|frame .* 12-search' "$TMP/log"
[ -s "$TMP/out/06-add-to.png" ]
echo "jotter: ok"
