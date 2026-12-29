#!/bin/sh
# The Finch theme: both programs build, in each variant, the generated drawings
# are current, its in-game look is one the screens accept, the real menu runs a
# tour on a computer, everything holds still after the rest time and moves again
# on a press, and day differs from night (apps/finch/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-finch.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c "import PIL" 2>/dev/null; then
	python3 -B "$ROOT/tools/finch/generate-assets.py" --check
fi
sh "$ROOT/apps/finch/build.sh" "$TMP/theme"
grep -q finch "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" finch "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" finch "$TMP/still" -DFINCH_REST_MS=0U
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
timeout 300 python3 -B "$ROOT/tools/look/demo.py" finch "$TMP/out" >"$TMP/log"
grep -q 'frame .* 14-back' "$TMP/log"
# A press, 12 s of nothing, then two pictures 5 s apart, a press and two more.
printf '2000 .\n100 d\n12000 p rest1\n5000 p rest2\n100 u\n500 p woke1\n300 p woke2\n' >"$TMP/rest.txt"
timeout 300 python3 -B "$ROOT/tools/look/demo.py" finch "$TMP/rest" "$TMP/rest.txt" >/dev/null
printf '2000 p night\n' >"$TMP/one.txt"
BIRD_LOOK_FLAGS=-DFINCH_HOUR=13 timeout 300 python3 -B "$ROOT/tools/look/demo.py" finch "$TMP/day" "$TMP/one.txt" >/dev/null
# How many pixels differ clearly between two pictures (the video's noise is not).
differ() {
	for f in "$1" "$2"; do ffmpeg -loglevel error -i "$f" -f rawvideo -pix_fmt rgb24 "$f.raw" -y; done
	python3 -c 'import sys; a, b = (open(p, "rb").read() for p in sys.argv[1:]); print(sum(abs(x - y) > 40 for x, y in zip(a, b)))' "$1.raw" "$2.raw"
}
still=$(differ "$TMP/rest/rest1.png" "$TMP/rest/rest2.png")
moving=$(differ "$TMP/rest/woke1.png" "$TMP/rest/woke2.png")
[ "$still" -eq 0 ] || { echo "something moved after the rest time: $still"; exit 1; }
[ "$moving" -gt 40 ] || { echo "nothing moved again: $moving"; exit 1; }
day=$(differ "$TMP/day/night.png" "$TMP/out/01-home.png")
[ "$day" -gt 20000 ] || { echo "day looks like night: $day"; exit 1; }
echo "finch: ok"
