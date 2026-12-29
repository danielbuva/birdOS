#!/bin/sh
# The Lorikeet theme: both programs build, its letters are what their generator
# makes, every colour can be read, its in-game look is one the screens accept, and
# the real menu runs a tour on a computer (apps/lorikeet/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-lorikeet.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/lorikeet/build.sh" "$TMP/theme"
grep -q lorikeet "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" lorikeet "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" lorikeet "$TMP/cuts" -DLO_WIPE_MS=0U -DLO_PILL_MS=0U
# Every colour against the ink the program picks for it (lo_ink_on).
python3 -B - "$ROOT/launcher/lorikeet" <<'END'
import pathlib, re, sys
here = pathlib.Path(sys.argv[1])
code = (here / "lorikeet.h").read_text()
limit = int(re.search(r"lo_luminance\(colour\) > (\d+)U \? LO_DARK", code)[1])
def luminance(c):
    def linear(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return sum(k * linear(c >> s & 255) for k, s in ((.2126, 16), (.7152, 8), (.0722, 0)))
def contrast(a, b):
    low, high = sorted((luminance(a), luminance(b)))
    return (high + .05) / (low + .05)
text = (here / "colours.h").read_text() + code[code.index("static u32 lo_system_colour"):code.index("static int lo_game_view")]
colours = [int(x, 16) for x in re.findall(r"0x([0-9a-f]{6})U", text)]
titles = re.findall(r'\{"([^"]+)",', (here / "colours.h").read_text())
assert len(colours) >= len(titles) + 15 and len(set(titles)) == len(titles), (len(colours), len(titles))
bad = []
for c in colours:
    r, g, b = c >> 16 & 255, c >> 8 & 255, c & 255
    ink = 0x0c0c10 if r * r * 54 + g * g * 183 + b * b * 19 > limit else 0xffffff
    if contrast(c, ink) < 4.5:
        bad.append(f"{c:06x} {contrast(c, ink):.2f}")
assert not bad, "hard to read: " + ", ".join(bad)
END
# Every console the catalogue knows has a colour and a short name of its own.
python3 -B - "$ROOT" <<'END'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
known = re.findall(r'\{"([^"]+)",', (root / "launcher/lorikeet/colours.h").read_text())
systems = re.findall(r'^    System\("[^"]+", "([^"]+)"', (root / "generate-launcher-catalog.py").read_text(), re.M)
missing = sorted(set(systems) - set(known))
assert systems and not missing, "no colour: " + ", ".join(missing)
END
if python3 -c "import PIL" 2>/dev/null; then
	python3 -B "$ROOT/tools/lorikeet/generate-assets.py" --check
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
python3 -B "$ROOT/tools/look/demo.py" lorikeet "$TMP/out" >"$TMP/log"
grep -q 'frame .* 22-recent-page' "$TMP/log"
[ -s "$TMP/out/11-add-to.png" ]
echo "lorikeet: ok"
