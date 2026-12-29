#!/bin/sh
# The Treecreeper theme: both programs build, in each way of growing, its
# in-game look is one the screens accept, the real menu runs a tour on a
# computer, and a card with play history has more leaves than a new one
# (apps/treecreeper/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-treecreeper.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/treecreeper/build.sh" "$TMP/theme"
grep -q treecreeper "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" treecreeper "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" treecreeper "$TMP/still" -DTC_GROW_MS=0U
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
# A menu that wakes without end would never finish the film: give it a limit.
timeout 300 python3 -B "$ROOT/tools/look/demo.py" treecreeper "$TMP/out" >"$TMP/log"
grep -q 'frame .* 11-quit' "$TMP/log"
[ -s "$TMP/out/06-add-to.png" ]
TREECREEPER_NEW=1 timeout 300 python3 -B "$ROOT/tools/look/demo.py" treecreeper "$TMP/new" >/dev/null
# Leaf-green pixels on the front page, as the video decodes them.
green() {
	ffmpeg -loglevel error -i "$1" -f rawvideo -pix_fmt rgb24 - |
		python3 -c 'import sys; d = sys.stdin.buffer.read(); print(sum(g > r + 25 and g > b + 25 for r, g, b in zip(d[0::3], d[1::3], d[2::3])))'
}
played=$(green "$TMP/out/01-front.png")
new=$(green "$TMP/new/01-front.png")
[ "$new" -gt 500 ] || { echo "a new card's tree has no leaves: $new"; exit 1; }
[ "$played" -gt $((new * 5 / 4)) ] || { echo "play history added no leaves: $new then $played"; exit 1; }
echo "treecreeper: ok"
