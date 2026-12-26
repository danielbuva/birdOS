#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# A basics look: its package builds, and the real menu runs on a computer with
# each Home style. A on the first tile then opens a game only where games come
# first. usage: test.sh NAME
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
name=${1:?usage: test.sh NAME}
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)" = Linux ] || { echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-$name.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/$name/build.sh" "$TMP/theme"
grep -q "$name" "$TMP/theme/early/menu"
python3 -c 'import PIL' 2>/dev/null && command -v ffmpeg >/dev/null ||
	{ echo "skip - no Pillow or ffmpeg, the menu did not run"; exit 0; }
printf '1500 a\n1500 p after\n' >"$TMP/script"
for style in everything games systems; do
	BIRD_HOME_STYLE=$style \
		python3 -B "$ROOT/tools/look/demo.py" "$name" "$TMP/$style" "$TMP/script" >"$TMP/$style.log" 2>&1 ||
	{ tail -5 "$TMP/$style.log"; exit 1; }
done
# With no word on the card, Home holds what the look says: games or consoles.
python3 -B "$ROOT/tools/look/demo.py" "$name" "$TMP/unset" "$TMP/script" >"$TMP/unset.log" 2>&1 ||
	{ tail -5 "$TMP/unset.log"; exit 1; }
if grep -q 'LOOK_HOME_DEFAULT HOME_STYLE_GAMES' "$ROOT/launcher/$name/look.h"; then
	grep -q 'menu left with 10' "$TMP/unset.log" || { tail -5 "$TMP/unset.log"; echo "$name: Home does not hold the games by default"; exit 1; }
else
	! grep -q 'menu left with 10' "$TMP/unset.log" && grep -q 'frame .* after' "$TMP/unset.log" ||
		{ tail -5 "$TMP/unset.log"; echo "$name: Home does not hold the consoles by default"; exit 1; }
fi
grep -q 'menu left with 10' "$TMP/games.log" || { tail -5 "$TMP/games.log"; echo "$name: A did not open the first game"; exit 1; }
for style in everything systems; do
	grep -q 'frame .* after' "$TMP/$style.log" || { tail -5 "$TMP/$style.log"; echo "$name: $style did not finish"; exit 1; }
done
# Before the card is read, the start's word gives empty frames. A on one is kept
# and opens that game once the card is there.
printf '200 r\n300 a\n300 H\n2000 p later\n' >"$TMP/held"
BIRD_HOME_BUILT=games BIRD_HOME_STYLE=games \
	BIRD_LOOK_FLAGS='-DSTORAGE_READY_SIGNAL="/run/none" -DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action"' \
	python3 -B "$ROOT/tools/look/demo.py" "$name" "$TMP/early" "$TMP/held" >"$TMP/early.log" 2>&1 ||
	{ tail -5 "$TMP/early.log"; exit 1; }
grep -q 'menu left with 10' "$TMP/early.log" || { tail -5 "$TMP/early.log"; echo "$name: the press on an empty frame was lost"; exit 1; }
# The start's word is older than the card's: what stands in that place is another
# thing by then, so the press is dropped. The same picture as without it.
printf '200 r\n600 H\n2000 p later\n' >"$TMP/quiet"
for script in held quiet; do
	BIRD_HOME_BUILT=games BIRD_HOME_STYLE=systems \
		BIRD_LOOK_FLAGS='-DSTORAGE_READY_SIGNAL="/run/none" -DHANDOFF_ACTION_PATH="/run/bird/bird-launch-action"' \
		python3 -B "$ROOT/tools/look/demo.py" "$name" "$TMP/stale-$script" "$TMP/$script" >"$TMP/stale-$script.log" 2>&1 ||
	{ tail -5 "$TMP/stale-$script.log"; exit 1; }
	grep -q 'frame .* later' "$TMP/stale-$script.log" || { echo "$name: the $script tour stopped early"; exit 1; }
done
! grep -q 'menu left with 10' "$TMP/stale-held.log" || { echo "$name: a press on the old picture started a game"; exit 1; }
for script in held quiet; do
	ffmpeg -xerror -loglevel error -threads 1 -i "$TMP/stale-$script/$name.mp4" -f framemd5 - >"$TMP/$script.hashes"
	awk '!/^#/ && NF { last=$NF } END { if (!last) exit 1; print last }' "$TMP/$script.hashes" >"$TMP/$script.last"
done
cmp "$TMP/held.last" "$TMP/quiet.last" || { echo "$name: a press on the old picture moved the menu"; exit 1; }
echo "$name: ok"
