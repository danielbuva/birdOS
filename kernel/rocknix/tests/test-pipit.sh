#!/bin/sh
# The Pipit theme: both programs build in each variant, the real menu runs a
# tour on a computer (in, along the shelves, a box in the hand, read, Manage),
# the shop holds still while nothing is pressed, and walking
# changes what is seen (apps/pipit/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-pipit.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/pipit/build.sh" "$TMP/theme"
grep -q pipit "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" pipit "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
# The view it opens on is kept in the program: it must be what is drawn today.
if command -v qemu-aarch64 >/dev/null; then
	"$ROOT/tools/pipit/door.sh" "$TMP/door.h" 2>"$TMP/door.log" || { cat "$TMP/door.log"; echo "pipit: door.sh failed"; exit 1; }
	cmp -s "$TMP/door.h" "$ROOT/launcher/pipit/door.generated.h" ||
		{ echo "pipit: the kept first view is old, run tools/pipit/door.sh"; exit 1; }
else
	echo "skip - no qemu-aarch64, the kept first view was not checked"
fi
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
timeout 300 python3 -B "$ROOT/tools/look/demo.py" pipit "$TMP/out" >"$TMP/log" 2>&1
grep -q 'frame .* 14-manage-page' "$TMP/log" || { tail -20 "$TMP/log"; echo "pipit: the tour did not finish"; exit 1; }
# Still, two pictures apart; then a walk forward.
printf '2000 p a\n3000 p b\n100 j 0,-1800\n600 j 0,0\n600 p c\n' >"$TMP/walk.txt"
# The two still pictures are compared, so the film is kept without loss.
BIRD_FILM_CRF=0 timeout 300 python3 -B "$ROOT/tools/look/demo.py" pipit "$TMP/walk" "$TMP/walk.txt" >/dev/null 2>&1
differ() { # pixels that differ clearly (the video's noise does not)
	for f in "$1" "$2"; do ffmpeg -loglevel error -i "$f" -f rawvideo -pix_fmt rgb24 "$f.raw" -y; done
	python3 -c 'import sys; a, b = (open(p, "rb").read() for p in sys.argv[1:]); print(sum(abs(x - y) > 16 for x, y in zip(a, b)))' "$1.raw" "$2.raw"
}
still=$(differ "$TMP/walk/a.png" "$TMP/walk/b.png")
walked=$(differ "$TMP/walk/b.png" "$TMP/walk/c.png")
[ "$still" -eq 0 ] || { echo "the shop moved by itself: $still"; exit 1; }
[ "$walked" -gt 20000 ] || { echo "walking did not move the view: $walked"; exit 1; }
echo "pipit: ok"
