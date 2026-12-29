#!/bin/sh
# The Raven theme: both programs build, in each variant, its in-game look is one
# the screens accept, the real menu runs a tour on a computer, the house holds
# still after the rest time and moves again on a press, and each room of Home
# lights up when the D-pad reaches it (apps/raven/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-raven.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/raven/build.sh" "$TMP/theme"
grep -q raven "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" raven "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" raven "$TMP/still" -DRAVEN_REST_MS=0U
cat >"$TMP/look.c" <<'EOF'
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
EOF
clang -I"$ROOT" -o "$TMP/look" "$TMP/look.c"
"$TMP/look" "$TMP/theme/look"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
timeout 300 python3 -B "$ROOT/tools/look/demo.py" raven "$TMP/out" >"$TMP/log"
grep -q 'frame .* 12-back' "$TMP/log"
# A press, 25 s of nothing, then two pictures 5 s apart, a press and two more.
printf '2000 .\n100 r\n25000 p rest1\n5000 p rest2\n100 l\n700 p woke1\n300 p woke2\n' >"$TMP/rest.txt"
timeout 300 python3 -B "$ROOT/tools/look/demo.py" raven "$TMP/rest" "$TMP/rest.txt" >/dev/null
# Home is three floors of three: right and back, down and back (this card has no
# Create or Tools, so their rooms are boarded up and passed over).
printf '2000 p a\n100 r\n2000 p next\n100 l\n2000 .\n100 d\n2000 .\n100 u\n2000 p b\n' >"$TMP/square.txt"
BIRD_LOOK_FLAGS=-DRAVEN_REST_MS=0U timeout 300 python3 -B "$ROOT/tools/look/demo.py" raven "$TMP/square" "$TMP/square.txt" >/dev/null
# How many pixels differ clearly between two pictures (the video's noise is not).
differ() {
	for f in "$1" "$2"; do ffmpeg -loglevel error -i "$f" -f rawvideo -pix_fmt rgb24 "$f.raw" -y; done
	python3 -c 'import sys; a, b = (open(p, "rb").read() for p in sys.argv[1:]); print(sum(abs(x - y) > 16 for x, y in zip(a, b)))' "$1.raw" "$2.raw"
}
still=$(differ "$TMP/rest/rest1.png" "$TMP/rest/rest2.png")
moving=$(differ "$TMP/rest/woke1.png" "$TMP/rest/woke2.png")
[ "$still" -eq 0 ] || { echo "the house moved after the rest time: $still"; exit 1; }
[ "$moving" -gt 200 ] || { echo "the house did not move again"; exit 1; }
square=$(differ "$TMP/square/a.png" "$TMP/square/b.png")
[ "$square" -lt 100 ] || { echo "there and back did not come back: $square"; exit 1; }
lit=$(differ "$TMP/square/a.png" "$TMP/square/next.png")
[ "$lit" -gt 5000 ] || { echo "the next room did not light: $lit"; exit 1; }
echo "raven: ok"
