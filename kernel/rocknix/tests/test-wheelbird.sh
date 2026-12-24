#!/bin/sh
# The wheelbird theme: its generated letters and icons are current, both programs
# build, and the real menu runs two tours on a computer (apps/wheelbird/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-wheelbird.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/wheelbird/generate-assets.py" --check
else
	echo "skip - no Pillow, the generated letters were not checked"
fi
sh "$ROOT/apps/wheelbird/build.sh" "$TMP/theme"
grep -q wheelbird "$TMP/theme/early/menu"
# Long names and a card of 10,000 games, under the compiler's memory checks.
if echo 'int main(void){return 0;}' | clang -fsanitize=address,undefined -xc - -o "$TMP/checks" 2>/dev/null; then
	python3 -B "$ROOT/tools/cloud/theme-host-matrix.py" "$ROOT" "$TMP/checked" wheelbird --sanitizers --expect-head ""
else
	echo "skip - no sanitizer runtime, the memory checks did not run"
fi
command -v ffmpeg >/dev/null && python3 -c 'import PIL' 2>/dev/null ||
	{ echo "skip - no ffmpeg or Pillow, the tours did not run"; exit 0; }
# A menu that never sleeps again after a press would hang the film: hence timeout.
timeout 300 python3 -B "$ROOT/tools/wheelbird/demo.py" "$TMP/out" >"$TMP/log"
[ -s "$TMP/out/15-search-typed.png" ]
timeout 300 python3 -B "$ROOT/tools/wheelbird/demo.py" "$TMP/fast" "$ROOT/tools/wheelbird/check.txt" >"$TMP/log"
grep -q 'filmed\|menu left' "$TMP/log"
echo "wheelbird: ok"
