#!/bin/sh
# The Kestrel theme: its letters are the generator's, both programs build in all
# variants, its in-game look is one the screens accept, the real menu runs a tour
# on a computer, and frames that have drawn themselves leave the same screen as
# frames drawn at once (apps/kestrel/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-kestrel.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/kestrel/generate-assets.py" --check
else
	echo "skip - no Pillow, the letters were not checked"
fi
sh "$ROOT/apps/kestrel/build.sh" "$TMP/theme"
grep -q kestrel "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" kestrel "$TMP/atonce" -DKES_DRAW_MS=0
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" kestrel "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
cat >"$TMP/look.c" <<'END'
#define BIRD_LOOK_READER 1
#include <stdio.h>
#include "apps/kit/bird-look.h"
int main(int argc, char **argv)
{
	static char text[4096];
	struct bird_look look = BIRD_LOOK_OURS;
	FILE *file = argc == 2 ? fopen(argv[1], "r") : NULL;
	if (!file || !fread(text, 1, sizeof(text) - 1, file))
		return 1;
	return bird_look_parse(&look, text) ? 0 : 1;
}
END
clang -I"$ROOT" -o "$TMP/look" "$TMP/look.c"
"$TMP/look" "$TMP/theme/look"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" kestrel "$TMP/out" >"$TMP/log"
grep -q 'frame .* 11-quit' "$TMP/log"
[ -s "$TMP/out/06-add-to.png" ]
BIRD_LOOK_FLAGS=-DKES_DRAW_MS=0 python3 -B "$ROOT/tools/look/demo.py" kestrel "$TMP/still" >"$TMP/log0"
# Video compression differs a little with what came before, so compare pixels
# loosely: a missing or doubled frame line is far more than this.
for png in "$TMP"/out/*.png; do
	other=$TMP/still/$(basename "$png")
	close=$(ffmpeg -hide_banner -i "$png" -i "$other" -lavfi psnr -f null - 2>&1 |
		sed -n 's/.*min:\([0-9a-z.]*\).*/\1/p' | tail -1)
	awk -v p="$close" 'BEGIN { exit !(p == "inf" || p + 0 > 40) }' ||
		{ echo "$(basename "$png"): the drawn frames differ ($close dB)"; exit 1; }
done
echo "kestrel: ok"
