#!/bin/sh
# To find a position in play, where START pauses: a state every 5 seconds of the automatic play, each with its picture.
#   sh pick.sh OUT MGBA_CORE.so GAME.gba      then copy one state to the trial's fixture-GBAGAME file
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1" /tmp/arq-states-empty
"$here/states" "$2" "$3" make 9000 300 "$1"
for state in "$1"/*.state; do
    DUMP=1 DUMPTO="${state%.state}.ppm" "$here/states" "$2" "$3" load 10 2 "$state" /tmp/arq-states-pick >/dev/null 2>&1
done
rm -f /tmp/arq-states-pick /tmp/arq-states-pick.pcm
