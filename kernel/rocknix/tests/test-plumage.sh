#!/bin/sh
# Converted ES-DE and Batocera themes: the converter's readers refuse what they
# should, and the real menu draws a small made-up theme and stands damaged and
# hostile packs (docs/ES_THEMES.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v node >/dev/null || { echo "SKIP: needs node"; exit 77; }
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-plumage.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
export PLUMAGE_ART="$TMP/art"
node "$ROOT/tools/es-theme/test.mjs" "$TMP/packs" 60
echo "made up for the test" >"$TMP/credits"
sh "$ROOT/apps/plumage/build.sh" "$TMP/theme" "$TMP/packs/good" "$TMP/credits"
grep -q plumage "$TMP/theme/early/menu"
python3 -c 'import PIL' 2>/dev/null || { echo "skip - no Pillow, nothing was drawn"; exit 0; }
python3 -B "$ROOT/tools/plumage/hostile.py" "$TMP/packs"
# Many more damaged start files, given to the reader itself.
clang -std=gnu11 -O1 -g -w -fsanitize=address,undefined -fno-sanitize=function,shift,alignment,pointer-overflow \
	-fno-sanitize-recover=all '-DBIRD_LOOK="plumage/look.h"' -o "$TMP/reader" "$ROOT/tools/plumage/reader.c"
"$TMP/reader" "$TMP/packs/good/start.bird" 5000 "$(date +%s)"
# All of it in one go, where a browser is there to paint.
if NODE_PATH=${NODE_PATH:-$(npm root -g 2>/dev/null)} node -e 'require("playwright")' 2>/dev/null; then
	mkdir "$TMP/whole"
	node "$ROOT/tools/es-theme/convert.mjs" "$TMP/packs/theme" "$TMP/whole/good" only=SNES,GB >"$TMP/log"
	grep -q 'on the card' "$TMP/log"
	python3 -B "$ROOT/tools/plumage/hostile.py" "$TMP/whole"
else
	echo "skip - no Playwright, no theme was converted"
fi
echo "plumage: ok"
