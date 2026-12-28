#!/bin/sh
# The Dipper theme: both programs build, the real menu runs a tour on a
# computer, and drawing only the rectangle that changed gives the same film as
# drawing every frame whole (apps/dipper/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-dipper.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/dipper/build.sh" "$TMP/theme"
grep -q dipper "$TMP/theme/early/menu"
command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
python3 -B "$ROOT/tools/look/demo.py" dipper "$TMP/out" >"$TMP/log"
[ -s "$TMP/out/19-rows.png" ]
BIRD_LOOK_FLAGS=-DDIPPER_WHOLE python3 -B "$ROOT/tools/look/demo.py" dipper "$TMP/whole" >"$TMP/log-whole"
for film in out whole; do
	ffmpeg -loglevel error -i "$TMP/$film/dipper.mp4" -f framemd5 - >"$TMP/$film.md5"
done
cmp "$TMP/out.md5" "$TMP/whole.md5" || { echo "a rectangle left something behind"; exit 1; }
# Left and Right walk the tiles as one list, round its ends, and the left stick
# chooses the tile it points at. This card has seven tiles, as one without
# PortMaster and without an app under Tools or Create; Quit is the last.
{
	echo "2000 ."
	for press in "r r" "r l" "p play" "r l" "p quit" "r r" "p play-again" "r r" "r r" "r r" "r r" \
		"r r" "r r" "p quit-again" "r j 0,1700" "p stick-down" "r j 0,0" "p stick-gone" "r r" "r l" \
		"p down-again" "r j 1700,0" "p stick-right"; do
		# shellcheck disable=SC2086
		set -- $press
		case $1 in p) echo "900 p $2" ;; *) echo "600 $2 ${3:-}" ;; esac
	done
	echo "400 ."
} >"$TMP/walk.txt"
cat >"$TMP/card.py" <<'END'
import pathlib, sys
(pathlib.Path(sys.argv[1]) / "bird-data/Bird/choices.txt").write_text("bird-choices 1\n-portmaster-runtime\n")
END
BIRD_CARD="$TMP/card.py" BIRD_FILM_CRF=0 python3 -B "$ROOT/tools/look/demo.py" dipper "$TMP/walk" "$TMP/walk.txt" >"$TMP/log-walk"
same() { cmp -s "$TMP/walk/$1.png" "$TMP/walk/$2.png" || { echo "$3"; exit 1; }; }
same quit quit-again "Right six times from Play did not reach the tile Left goes to"
same play play-again "Right from Quit did not come round to Play"
same stick-down stick-gone "letting the stick go lost the choice"
same stick-down down-again "the stick choice is not a tile of its own"
same stick-right quit "the stick to the right did not choose Quit"
! cmp -s "$TMP/walk/stick-down.png" "$TMP/walk/quit.png" || { echo "the stick chose nothing"; exit 1; }
echo "dipper: ok"
