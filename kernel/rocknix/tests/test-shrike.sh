#!/bin/sh
# The Shrike theme: both programs build, its letters are what their generator
# makes, its in-game look is one the screens accept, and the real menu runs a
# tour on a computer, and the hero and letters are current (apps/shrike/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-shrike.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/shrike/build.sh" "$TMP/theme"
grep -q shrike "$TMP/theme/early/menu"
if python3 -c "import PIL" 2>/dev/null; then
	python3 -B "$ROOT/tools/shrike/generate-assets.py" --check
else
	echo "skip - no Pillow, the letters were not checked"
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
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" shrike "$TMP/out" >"$TMP/log"
grep -q 'frame .* 18-quit' "$TMP/log"
[ -s "$TMP/out/08-add-to.png" ]
echo "shrike: ok"
