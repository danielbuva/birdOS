#!/bin/sh
# The Robin theme: both programs build, in each variant, its in-game look is one
# the screens accept, the real menu runs a tour on a computer, drawing piece by
# piece gives the same pictures as drawing everything anew, each season and the
# southern half look different, and the garden holds still after the rest time
# and moves again on a press (apps/robin/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-robin.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/robin/build.sh" "$TMP/theme"
grep -q robin "$TMP/theme/early/menu"
sh "$ROOT/tools/look/build.sh" robin "$TMP/held" -DLOOK_ANIMATE_AFTER_APPS
sh "$ROOT/tools/look/build.sh" robin "$TMP/still" -DROBIN_REST_MS=0U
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
timeout 300 python3 -B "$ROOT/tools/look/demo.py" robin "$TMP/out" >"$TMP/log" 2>&1
BIRD_LOOK_FLAGS=-DROBIN_ALWAYS_WHOLE timeout 300 python3 -B "$ROOT/tools/look/demo.py" robin "$TMP/whole" >"$TMP/log2" 2>&1
grep -q 'frame .* 12-back' "$TMP/log"
frames() { ffmpeg -loglevel error -i "$1" -f framemd5 - | grep -v '^#'; }
frames "$TMP/out/robin.mp4" >"$TMP/a"
frames "$TMP/whole/robin.mp4" >"$TMP/b"
[ -s "$TMP/a" ]
cmp "$TMP/a" "$TMP/b" || { echo "robin: a partial redraw left something behind"; exit 1; }
# A press, 61 s of nothing, then two pictures 5 s apart, a press and two more.
printf '2000 .\n100 d\n62000 p rest1\n5000 p rest2\n100 u\n500 p woke1\n500 p woke2\n' >"$TMP/rest.txt"
BIRD_FILM_CRF=0 timeout 300 python3 -B "$ROOT/tools/look/demo.py" robin "$TMP/rest" "$TMP/rest.txt" >/dev/null 2>&1
# How many pixels differ clearly between two pictures (filmed without loss: the
# compression noise around a changed text otherwise reads as movement).
differ() {
	for f in "$1" "$2"; do ffmpeg -loglevel error -i "$f" -f rawvideo -pix_fmt rgb24 "$f.raw" -y; done
	python3 -c 'import sys; a, b = (open(p, "rb").read() for p in sys.argv[1:]); print(sum(abs(x - y) > 40 for x, y in zip(a, b)))' "$1.raw" "$2.raw"
}
still=$(differ "$TMP/rest/rest1.png" "$TMP/rest/rest2.png")
moving=$(differ "$TMP/rest/woke1.png" "$TMP/rest/woke2.png")
[ "$still" -eq 0 ] || { echo "robin: the garden moved after the rest time: $still"; exit 1; }
[ "$moving" -gt 50 ] || { echo "robin: the garden did not move again: $moving"; exit 1; }
for pair in "07-spring 08-summer" "08-summer 09-autumn" "09-autumn 06-seasons-card" \
	"10-follows-again 11-south-midsummer-holidays"; do
	set -- $pair
	apart=$(differ "$TMP/out/$1.png" "$TMP/out/$2.png")
	[ "$apart" -gt 20000 ] || { echo "robin: $1 looks like $2: $apart"; exit 1; }
done
echo "robin: ok"
