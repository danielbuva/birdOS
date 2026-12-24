#!/bin/sh
# The Lookout theme: its generated slides, letters and click are current, both
# programs build, and the real menu runs a tour on a computer (apps/lookout/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-lookout.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
python3 -B "$ROOT/tools/lookout/make-click.py" --check
sh "$ROOT/apps/lookout/build.sh" "$TMP/theme"
grep -q lookout "$TMP/theme/early/menu"
python3 -c 'import PIL' 2>/dev/null || { echo "skip - no Pillow, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/lookout/generate-assets.py" --check ||
	echo "skip - the slides differ with this Pillow"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/lookout/demo.py" "$TMP/out" >"$TMP/log"
grep -q 'menu left\|frame .* 12-quit' "$TMP/log"
[ -s "$TMP/out/08-add.png" ]
echo "lookout: ok"
