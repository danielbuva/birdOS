#!/bin/sh
# The nightjar theme: both programs build, every model draws,
# and the real menu runs a tour on a computer (apps/nightjar/README.md).
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
command -v clang >/dev/null && command -v ld.lld >/dev/null || { echo "SKIP: needs clang and lld"; exit 77; }
[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || [ "$(uname -s)-$(uname -m)" = Linux-aarch64 ] ||
	{ echo "SKIP: the film runner needs Linux"; exit 77; }
python3 -B -c 'import PIL, numpy' 2>/dev/null || { echo "SKIP: needs Pillow and numpy"; exit 77; }
TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-nightjar.XXXXXX")
trap 'rm -rf "$TMP"' EXIT INT TERM HUP
sh "$ROOT/apps/nightjar/build.sh" "$TMP/theme"
grep -q nightjar "$TMP/theme/early/menu"
python3 -B "$ROOT/tools/apps/app.py" check "$TMP/theme"
[ "$(ls "$TMP/theme/early")" = menu ]
models=Bird/app-files/nightjar/models.nj
[ -s "$TMP/theme/card/$models" ]

# A mounted theme, then the same files on a card before the mount exists.
root=$TMP/root
data=$root/storage/bird-data
mkdir -p "$data/Bird/apps" "$root/run/bird/apps"
printf 'bird-apps 1\napp\tnightjar\t47\t0.1\t1\tNIGHTJAR\nrow\tnightjar\tmanage.appearance.themes\tNIGHTJAR\nend\t2\n' >"$data/Bird/apps/installed.tsv"
clang -std=gnu11 -O2 -w "$ROOT/tools/nightjar/test-models.c" -o "$TMP/models"
ln -s "$TMP/theme" "$root/run/bird/apps/nightjar-47"
"$TMP/models" "$root" mounted
rm "$root/run/bird/apps/nightjar-47"
cp -R "$TMP/theme/card/." "$data/"
"$TMP/models" "$root" card
head -c 4096 "$TMP/theme/card/$models" >"$data/$models"
"$TMP/models" "$root" short
printf 'NJM3' >"$data/$models"
"$TMP/models" "$root" broken

command -v ffmpeg >/dev/null || { echo "skip - no ffmpeg, the tour did not run"; exit 0; }
# Reuse this build for the menu tour.
cat >"$TMP/card.py" <<'PYTHON'
import pathlib, shutil, sys
shutil.copytree(pathlib.Path(__file__).parent / "theme/card", pathlib.Path(sys.argv[1]) / "bird-data", dirs_exist_ok=True)
PYTHON
FILM_OPENS=1 BIRD_CARD="$TMP/card.py" python3 -B "$ROOT/tools/look/demo.py" nightjar "$TMP/out" >"$TMP/log"
awk '
/open application-contract-ready [0-9]/ {ready = 1}
/open .*nightjar\/models.nj [0-9]/ {models++}
/open .*nightjar\/models.nj|open .*clock\/clock.tsv/ {if (!ready) bad = 1}
END {exit bad || models != 1}' "$TMP/log"
grep -q 'menu left\|frame .* 14-recent' "$TMP/log"
[ -s "$TMP/out/08-add-to.png" ]
echo "nightjar: ok"
