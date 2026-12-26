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
# The one an update carries: nobody's theme in it.
sh "$ROOT/apps/plumage/build.sh" "$TMP/plain"
[ "$(cd "$TMP/plain" && find . -type f | sort | tr '\n' ' ')" = "./LICENSES/GPL-2.0.txt ./app.tsv ./bin/menu ./early/menu " ]
cmp "$TMP/plain/early/menu" "$TMP/theme/early/menu"
python3 -c 'import PIL' 2>/dev/null || { echo "skip - no Pillow, nothing was drawn"; exit 0; }
python3 -B "$ROOT/tools/plumage/hostile.py" "$TMP/packs"
# Many more damaged start files, given to the reader itself.
clang -std=gnu11 -O1 -g -w -fsanitize=address,undefined -fno-sanitize=function,shift,alignment,pointer-overflow \
	-fno-sanitize-recover=all '-DBIRD_LOOK="plumage/look.h"' -DPL_PROGRAMS=1 -o "$TMP/reader" "$ROOT/tools/plumage/reader.c"
"$TMP/reader" "$TMP/packs/good/start.bird" 5000 "$(date +%s)"
# A theme made in the maker is a program. Random ones, for its machine (script.h).
"$TMP/reader" "$TMP/packs/good/start.bird" 3000 "$(date +%s)" programs
# What one may not do to the menu: leave it blank, stop at one slow moment.
mkdir -p "$TMP/root/run/bird"
cp "$TMP/packs/good/start.bird" "$TMP/root/run/bird/theme-start-plumage.bird"
"$TMP/reader" "$TMP/packs/good/start.bird" 0 0 rules "$TMP/root"
# The signed program's own trial of a file nobody signed.
QEMU=$(command -v qemu-aarch64-static || command -v qemu-aarch64 || true)
[ "$(uname -m)" != aarch64 ] || QEMU=env
if [ -n "$QEMU" ]; then
	try() {
		got=0
		"$QEMU" "$TMP/theme/bin/menu" --try "$1" || got=$?
		[ "$got" = "$2" ] || { echo "--try $1: $got, not $2"; exit 1; }
	}
	try "$TMP/packs/good/start.bird" 0
	try "$TMP/credits" 1
	try "$TMP/nothing" 1
	for name in grids rows lists; do try "$TMP/packs/heavy-$name/start.bird" 2; done
else
	echo "skip - no qemu-aarch64, --try was not run"
fi
# All of it in one go, where a browser is there to paint.
if NODE_PATH=${NODE_PATH:-$(npm root -g 2>/dev/null)} node -e 'require("playwright")' 2>/dev/null; then
	# A Playwright module does not guarantee its separately installed browser.
	# Check the real launch; only an absent executable is a facility skip.
	if NODE_PATH=${NODE_PATH:-$(npm root -g 2>/dev/null)} node -e '
const { chromium } = require("playwright");
(async () => {
    let browser;
    try { browser = await chromium.launch(); }
    catch (error) {
        if (String(error.message).includes("Executable doesn\x27t exist at")) {
            process.exitCode = 77;
            return;
        }
        throw error;
    }
    await browser.close();
})().catch(error => { console.error(error); process.exitCode = 1; });
'; then
		mkdir "$TMP/whole"
		node "$ROOT/tools/es-theme/convert.mjs" "$TMP/packs/theme" "$TMP/whole/good" only=SNES,GB >"$TMP/log"
		grep -q 'on the card' "$TMP/log"
		python3 -B "$ROOT/tools/plumage/hostile.py" "$TMP/whole"
	else
		status=$?
		[ "$status" -eq 77 ] || exit "$status"
		echo "skip - Playwright Chromium executable missing, no theme was converted"
	fi
else
	echo "skip - no Playwright, no theme was converted"
fi
# The maker's themes, written from their parts and compiled, where Node can read them.
for theme in blank row grid list halcyon cube bonsai; do
	node --input-type=module -e "
import { write } from '$ROOT/site/create/model.js';
import { TEMPLATES } from '$ROOT/site/create/templates.js';
import { compile, assemble } from '$ROOT/tools/theme-script/compile.js';
assemble(compile(write(TEMPLATES['$theme'].make()).source, { font: () => 0 }));"
done
echo "plumage: ok"
