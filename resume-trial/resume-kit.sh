#!/bin/sh
# On A, over SSH, at the menu.   resume-kit.sh keep GB/NAME.gb | resume | press | back
# keep: copies the game's saves and positions, Recent and the note aside (on the card, so a restart keeps them).
# resume / press: puts the copies back, makes the game the only Recent entry, and sets or removes the note. Then start.
# back: everything as before "keep". Run it after the last start, at the menu.
set -eu
data=/storage/bird-data kit=/storage/bird-data/Bird/resume-kit
for f in /run/bird/content-runner-*.state; do [ ! -e "$f" ] || { echo "a game is open: leave it first" >&2; exit 1; }; done
dirs() { for d in "$data"/Saves/*/"$rel" "$data"/States/*/"$rel"; do if [ -d "$d" ]; then echo "${d#$data/}"; fi; done; }
restore() {
    for d in $(cat "$kit/dirs"); do rm -rf "$data/$d"; cp -a "$kit/copy/$d" "$data/$d"; done
    for d in $(dirs); do grep -qx "$d" "$kit/dirs" || rm -rf "$data/$d"; done   # made by a trial start
}
case ${1:-} in
keep)
    rel=$2
    [ -f "/storage/roms/$rel" ] || { echo "no such game" >&2; exit 1; }
    case $rel in *' '*) echo "pick a name without spaces" >&2; exit 1 ;; esac
    [ ! -e "$kit" ] || { echo "already kept: run back first" >&2; exit 1; }
    mkdir -p "$kit/copy"; echo "$rel" >"$kit/rel"; dirs >"$kit/dirs"
    for d in $(cat "$kit/dirs"); do mkdir -p "$kit/copy/${d%/*}"; cp -a "$data/$d" "$kit/copy/$d"; done
    for f in recent.txt resume; do [ ! -e "$data/Bird/state/$f" ] || cp -a "$data/Bird/state/$f" "$kit/$f"; done
    sync; echo "kept: $(cat "$kit/dirs" | tr '\n' ' ')" ;;
resume|press)
    rel=$(cat "$kit/rel"); restore
    printf '\n/storage/roms/%s\n' "$rel" >"$data/Bird/state/recent.txt"
    rm -f "$data/Bird/state/resume"
    [ "$1" = press ] || printf '/storage/roms/%s\n' "$rel" >"$data/Bird/state/resume"
    sync; echo "ready: $1" ;;
back)
    rel=$(cat "$kit/rel"); restore
    for f in recent.txt resume; do rm -f "$data/Bird/state/$f"; [ ! -e "$kit/$f" ] || cp -a "$kit/$f" "$data/Bird/state/$f"; done
    sync; rm -rf "$kit"; sync; echo "back as before" ;;
*) sed -n '2,6p' "$0"; exit 2 ;;
esac
