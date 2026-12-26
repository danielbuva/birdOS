#!/bin/sh
# The Lyrebird theme: both programs build in each variant, the real menu runs a
# tour on a computer, drawing only what changed gives the same film as drawing
# every frame whole, the panel's choices are written and read again, and a
# favorite opens from the top screen (apps/lyrebird/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-lyrebird.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/lyrebird/build.sh" "$TMP/theme"
grep -q lyrebird "$TMP/theme/early/menu"
sh "$ROOT/tools/look/build.sh" lyrebird "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
command -v ffmpeg >/dev/null && python3 -c 'import PIL' 2>/dev/null ||
	{ echo "skip - no ffmpeg or Pillow, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/lyrebird/generate-assets.py" --check
python3 -B "$ROOT/tools/look/demo.py" lyrebird "$TMP/out" >"$TMP/log"
[ -s "$TMP/out/19-home.png" ]
grep -q "lyrebird_save result=failed" "$TMP/log" && { echo "the choices were not written"; exit 1; }
BIRD_LOOK_FLAGS=-DLYREBIRD_WHOLE python3 -B "$ROOT/tools/look/demo.py" lyrebird "$TMP/whole" >"$TMP/log-whole"
for film in out whole; do
	ffmpeg -loglevel error -i "$TMP/$film/lyrebird.mp4" -f framemd5 - >"$TMP/$film.md5"
done
cmp "$TMP/out.md5" "$TMP/whole.md5" || { echo "a rectangle left something behind"; exit 1; }
# Right from the top screen is the first favorite; A opens it.
printf '2200 .\n700 r\n300 r\n700 a\n1500 .\n' >"$TMP/open.txt"
python3 -B "$ROOT/tools/look/demo.py" lyrebird "$TMP/open" "$TMP/open.txt" >"$TMP/log-open"
grep -q "launch_request .*Super Mario Land 2" "$TMP/log-open" || { echo "a favorite did not open"; exit 1; }
# A cold start takes the choices in the theme's start archive for the very first
# picture, and leaves out values that are no choice.
printf '2200 .\n' >"$TMP/first.txt"
for choice in none:'' built:2201 odd:9x; do
	LYREBIRD_BUILT_CHOICE=${choice#*:} python3 -B "$ROOT/tools/look/demo.py" lyrebird "$TMP/${choice%:*}" "$TMP/first.txt" >/dev/null
	ffmpeg -loglevel error -i "$TMP/${choice%:*}/lyrebird.mp4" -frames:v 1 "$TMP/${choice%:*}.png"
done
cmp -s "$TMP/none.png" "$TMP/built.png" && { echo "the archive's choices were not in the first picture"; exit 1; }
cmp "$TMP/none.png" "$TMP/odd.png" || { echo "an odd value changed the look"; exit 1; }
# After a change the panel has one more row, and A on it leaves for the theme
# updater's question. Unchanged, the same presses wrap round to the first row.
printf '2200 .\n700 s\n900 r\n900 d\n700 d\n700 d\n700 d\n900 a\n1500 .\n' >"$TMP/from-start.txt"
python3 -B "$ROOT/tools/look/demo.py" lyrebird "$TMP/from" "$TMP/from-start.txt" >"$TMP/log-from"
grep -q "exit reason=app" "$TMP/log-from" || { echo "the row did not leave for the updater"; exit 1; }
printf '2200 .\n700 s\n900 d\n700 d\n700 d\n700 d\n900 a\n1500 .\n' >"$TMP/no-row.txt"
python3 -B "$ROOT/tools/look/demo.py" lyrebird "$TMP/same" "$TMP/no-row.txt" >"$TMP/log-same"
grep -q "exit reason=app" "$TMP/log-same" && { echo "a row for nothing was there"; exit 1; }
echo "lyrebird: ok"
