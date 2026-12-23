#!/bin/bash
# birdOS start of LittleGPTracker (docs/APPS.md). Songs and samples live in CREATE/LittleGPTracker:
# the tracker works from the folder it is started in. Settings and buttons come with the package.
set -u
export_to=$BIRD_MEDIA/LISTEN/LittleGPTracker
cd "$BIRD_MEDIA/CREATE/LittleGPTracker" || exit 1
mkdir -p samplelib

# A rendered song moves to Listen under a new name, so the next render replaces nothing.
collect() {
    local wav song name n
    for wav in lgpt*/mixdown.wav; do
        [ -s "$wav" ] || continue
        song=${wav%/*}
        song=${song#lgpt_}
        name=$song
        n=1
        while [ -e "$export_to/$name.wav" ]; do
            n=$((n + 1))
            name="$song $n"
        done
        mv -n "$wav" "$export_to/$name.wav" && : >"${BIRD_CHANGED:-/dev/null}"
    done
}

# The exit chord signals this script too. It stays to collect the render after the tracker is gone.
trap : TERM
collect
"$BIRD_APP/bin/lgpt"
status=$?
collect
exit $status
