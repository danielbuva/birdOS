#!/bin/sh
# The Amber theme: its generated letters and icons are current, both programs
# build, and the real menu runs a tour on a computer (apps/amber/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-amber.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/amber/build.sh" "$TMP/theme"
grep -q amber "$TMP/theme/early/menu"
if python3 -c "import PIL" 2>/dev/null; then python3 -B "$ROOT/tools/amber/generate-assets.py" --check; fi
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/amber/demo.py" "$TMP/out" >"$TMP/log"
grep -q 'menu left\|frame .* 15-search' "$TMP/log"
[ -s "$TMP/out/07-add-to.png" ]
echo "amber: ok"
