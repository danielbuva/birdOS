#!/bin/sh
# On the unit, over SSH, at the menu.   resume-kit.sh keep GB/NAME.gb | resume [FILE...] | press [FILE...] | back
# keep: copies the game's saves and positions, Recent and the note aside (on the card, so a restart keeps them).
# resume / press: puts the copies back, makes the game the only Recent entry, and sets or removes the note.
# FILE: first-game or sound-late, put into Bird/dev for this start; without a name neither is there. Then start.
# back: everything as before "keep". Run it after the last start, at the menu.
set -eu
data=/storage/bird-data kit=/storage/bird-data/Bird/resume-kit
for f in /run/bird/content-runner-*.state; do [ ! -e "$f" ] || { echo "a game is open: leave it first" >&2; exit 1; }; done
dirs() { for d in "$data"/Saves/*/"$rel" "$data"/States/*/"$rel"; do if [ -d "$d" ]; then echo "${d#$data/}"; fi; done; }
restore() {
    for d in $(cat "$kit/dirs"); do rm -rf "$data/$d"; cp -a "$kit/copy/$d" "$data/$d"; done
    for d in $(dirs); do grep -qx "$d" "$kit/dirs" || rm -rf "$data/$d"; done   # made by a trial start
}
undev() { rm -f "$data/Bird/dev/first-game" "$data/Bird/dev/sound-late"; }
case ${1:-} in
keep)
    rel=$2
    [ -f "/storage/roms/$rel" ] || { echo "no such game" >&2; exit 1; }
    case $rel in *' '*) echo "pick a name without spaces" >&2; exit 1 ;; esac
    [ ! -e "$kit" ] || { echo "already kept: run back first" >&2; exit 1; }
    for f in first-game sound-late; do [ ! -e "$data/Bird/dev/$f" ] || { echo "Bird/dev/$f is on this card already: ask first" >&2; exit 1; }; done
    mkdir -p "$kit/copy"; [ -d "$data/Bird/dev" ] || { mkdir "$data/Bird/dev"; : >"$kit/dev-ours"; }
    echo "$rel" >"$kit/rel"; dirs >"$kit/dirs"
    for d in $(cat "$kit/dirs"); do mkdir -p "$kit/copy/${d%/*}"; cp -a "$data/$d" "$kit/copy/$d"; done
    for f in recent.txt resume; do [ ! -e "$data/Bird/state/$f" ] || cp -a "$data/Bird/state/$f" "$kit/$f"; done
    sync; echo "kept: $(cat "$kit/dirs" | tr '\n' ' ')" ;;
resume|press)
    way=$1; shift
    rel=$(cat "$kit/rel"); restore; undev
    for f; do case $f in first-game|sound-late) : >"$data/Bird/dev/$f" ;; *) exit 2 ;; esac; done
    printf '\n/storage/roms/%s\n' "$rel" >"$data/Bird/state/recent.txt"
    rm -f "$data/Bird/state/resume"
    [ "$way" = press ] || printf '/storage/roms/%s\n' "$rel" >"$data/Bird/state/resume"
    sync; echo "ready: $way $*" ;;
back)
    rel=$(cat "$kit/rel"); restore; undev
    for f in recent.txt resume; do rm -f "$data/Bird/state/$f"; [ ! -e "$kit/$f" ] || cp -a "$kit/$f" "$data/Bird/state/$f"; done
    [ ! -e "$kit/dev-ours" ] || rmdir "$data/Bird/dev"
    sync; rm -rf "$kit"; sync; echo "back as before" ;;
*) sed -n '2,7p' "$0"; exit 2 ;;
esac
