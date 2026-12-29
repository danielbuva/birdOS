#!/bin/sh
# The Nightingale theme: its generated art is current, both programs build in
# each variant, the package's sounds and colours are ones the handheld accepts,
# the moon's phase is right on known nights, and the real menu runs a tour on a
# computer, draws a constellation and then holds still (apps/nightingale/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-nightingale.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
if python3 -c 'import PIL' 2>/dev/null; then
	python3 -B "$ROOT/tools/nightingale/generate-assets.py" --check
else
	echo "skip - no Pillow, the art was not checked"
fi
sh "$ROOT/apps/nightingale/build.sh" "$TMP/theme"
grep -q nightingale "$TMP/theme/early/menu"
[ -s "$TMP/theme/sounds/move.wav" ]
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" nightingale "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" nightingale "$TMP/still" -DNIGHTINGALE_MOTION=0

# The moon, against the published times of 2026 and 2027 (UTC). Its angle from
# the sun may be two degrees out, which is four hours.
{
	cat <<'EOC'
#include <stdio.h>
#include "launcher/nightingale/assets.generated.h"
typedef unsigned int u32;
#define NIGHTINGALE_MOON_DAYS 0
static int ng_sin(u32 turn) { return ng_sine[turn & 511U]; }
EOC
	sed -n '/^\/\* sin and cos of an angle in thousandths/,/^static const char \*ng_phase_name/p' \
		"$ROOT/launcher/nightingale/nightingale.h" | sed '$d'
	cat <<'EOC'
int main(void) {
    static const struct { long utc; long degrees; } known[] = {
        {1798075680, 180},  /* full,          2026-12-24 01:28 */
        {1798657200, 270},  /* last quarter,  2026-12-30 19:00 */
        {1799353440, 0},    /* new,           2027-01-07 20:24 */
        {1800045240, 90},   /* first quarter, 2027-01-15 20:34 */
        {1800620220, 180},  /* full,          2027-01-22 12:17 */
    };
    int bad = 0;
    for (int i = 0; i < 5; i++) {
        long off = ng_moon_angle(known[i].utc) - known[i].degrees * 1000;
        off = (off % 360000 + 540000) % 360000 - 180000;
        if (off < -2000 || off > 2000) printf("night %d: %ld thousandths out\n", i, off), bad = 1;
    }
    return bad;
}
EOC
} >"$TMP/moon.c"
clang -w -I"$ROOT" -o "$TMP/moon" "$TMP/moon.c"
"$TMP/moon"

command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
timeout 300 python3 -B "$ROOT/tools/look/demo.py" nightingale "$TMP/out" >"$TMP/log"
grep -q 'frame .* 20-home-again' "$TMP/log"
# A press: the figure is partly drawn at once, whole a second later, and then
# nothing changes.
printf '1500 .\n100 d\n60 p drawing\n1500 p drawn\n5000 p still\n' >"$TMP/draw.txt"
timeout 300 python3 -B "$ROOT/tools/look/demo.py" nightingale "$TMP/draw" "$TMP/draw.txt" >/dev/null
# How many pixels differ clearly between two pictures (the video's noise is not).
differ() {
	for f in "$1" "$2"; do ffmpeg -loglevel error -i "$f" -f rawvideo -pix_fmt rgb24 "$f.raw" -y; done
	python3 -c 'import sys; a, b = (open(p, "rb").read() for p in sys.argv[1:]); print(sum(abs(x - y) > 40 for x, y in zip(a, b)))' "$1.raw" "$2.raw"
}
traced=$(differ "$TMP/draw/drawing.png" "$TMP/draw/drawn.png")
moved=$(differ "$TMP/draw/drawn.png" "$TMP/draw/still.png")
[ "$traced" -gt 300 ] || { echo "the constellation did not draw itself: $traced"; exit 1; }
[ "$moved" -eq 0 ] || { echo "something moved at rest: $moved"; exit 1; }
echo "nightingale: ok"
