#!/bin/sh
# The Cockatoo theme: both programs build in both variants, its pictures and
# letters are what their generator makes, its sounds pack, its in-game look is
# one the screens accept, and the real menu runs a tour on a computer
# (apps/cockatoo/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-cockatoo.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/cockatoo/build.sh" "$TMP/theme"
grep -q cockatoo "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" cockatoo "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
[ -s "$TMP/theme/sounds/extra4.wav" ]
if python3 -c "import PIL" 2>/dev/null; then
	python3 -B "$ROOT/tools/cockatoo/generate-assets.py" --check
else
	echo "skip - no Pillow, the pictures were not checked"
fi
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
# Long names and a card of 10,000 games, under the compiler's memory checks.
# The card's pictures are drawn with Pillow (tools/cockatoo/card.py).
if ! python3 -c "import PIL" 2>/dev/null; then
	echo "skip - no Pillow, the memory checks did not run"
elif echo 'int main(void){return 0;}' | clang -fsanitize=address,undefined -xc - -o "$TMP/checks" 2>/dev/null; then
	python3 -B "$ROOT/tools/cloud/theme-host-matrix.py" "$ROOT" "$TMP/checked" cockatoo --sanitizers --expect-head ""
else
	echo "skip - no sanitizer runtime, the memory checks did not run"
fi
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -c "import PIL" 2>/dev/null || { echo "skip - no Pillow, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" cockatoo "$TMP/out" >"$TMP/log"
grep -q 'frame .* 17-home-end' "$TMP/log"
[ -s "$TMP/out/10-add-to.png" ]
echo "cockatoo: ok"
