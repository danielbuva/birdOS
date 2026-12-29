#!/bin/sh
# The birdcube theme: both programs build, with and without the parts that are
# measured against each other, and the real menu runs a tour on a computer
# (apps/birdcube/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-birdcube.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/birdcube/build.sh" "$TMP/theme"
grep -q birdcube "$TMP/theme/early/menu"
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" birdcube "$TMP/still" -DCUBE_SWAY_MS=0U -DCUBE_INTRO_MS=0U -DCUBE_BURST_MS=0U
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" birdcube "$TMP/after" -DLOOK_ANIMATE_AFTER_APPS
BIRD_LOOK_CHECK=1 sh "$ROOT/tools/look/build.sh" birdcube "$TMP/faithful" -DCUBE_DIVE_FAITHFUL=1
clang -std=gnu11 -O2 -Wno-macro-redefined "$ROOT/tools/birdcube/test-menu.c" -o "$TMP/test-menu"
mkdir -p "$TMP/card/run/bird"
env -u FILM_SINCE_MS "$TMP/test-menu" "$TMP/card" "$TMP/card/run/bird/application-contract-ready"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" birdcube "$TMP/out" >"$TMP/log"
grep -q 'menu left' "$TMP/log"
[ -s "$TMP/out/11-add-to.png" ]
# Quit is alone in its row on a card with seven tiles, which is one without
# PortMaster and without an app under Tools or Create: Left and Right go on to
# Manage and Play, the tiles before and after it. Held still, so that frames of
# one tile are the same picture.
printf '%s\n' '2000 .' '900 p play' '900 d' '900 l' '900 p manage' '900 d' '900 p quit' \
	'900 r' '900 p right' '900 u' '900 l' '900 p left' '500 .' >"$TMP/quit.txt"
cat >"$TMP/card.py" <<'END'
import pathlib, sys
(pathlib.Path(sys.argv[1]) / "bird-data/Bird/choices.txt").write_text("bird-choices 1\n-portmaster-runtime\n")
END
BIRD_CARD="$TMP/card.py" BIRD_FILM_CRF=0 BIRD_LOOK_FLAGS=-DCUBE_SWAY_MS=0U \
	python3 -B "$ROOT/tools/look/demo.py" birdcube "$TMP/quit" "$TMP/quit.txt" >"$TMP/log-quit"
! cmp -s "$TMP/quit/quit.png" "$TMP/quit/right.png" || { echo "Right did nothing on Quit"; exit 1; }
cmp -s "$TMP/quit/right.png" "$TMP/quit/play.png" || { echo "Right from Quit is not Play"; exit 1; }
cmp -s "$TMP/quit/left.png" "$TMP/quit/manage.png" || { echo "Left from Quit is not Manage"; exit 1; }
echo "birdcube: ok"
