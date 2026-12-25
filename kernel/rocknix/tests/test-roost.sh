#!/bin/sh
# Roost: its generated shapes and letters are current, both programs
# build, and the real menu runs a tour on a computer (apps/roost/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-roost.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
python3 -c "import PIL" 2>/dev/null && python3 -B "$ROOT/tools/roost/generate.py" --check
sh "$ROOT/apps/roost/build.sh" "$TMP/theme"
grep -q roost "$TMP/theme/early/menu"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" roost "$TMP/out" >"$TMP/log"
grep -q 'menu left\|frame .* 14-wake' "$TMP/log"
[ -s "$TMP/out/07-add-to.png" ]
echo "roost: ok"
