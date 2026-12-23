#!/bin/bash
# birdOS start of Kerf (docs/APPS.md). The package is read-only: settings and the log go to HOME,
# samples and projects to CREATE/Kerf, exported songs to LISTEN/Kerf.
set -u
samples=$BIRD_MEDIA/CREATE/Kerf
config=$HOME/kerf.cfg

# First run: settings for this handheld. Autosave, so leaving with the exit chord loses nothing.
# The library comes first (KERF_START), since the handheld has no microphone of its own.
if [ ! -s "$config" ]; then
    printf '%s\n' 'autosave = 1' 'fullscreen = 1' 'audio_rate = 48000' 'audio_buffer = 256' >"$config.new" &&
        mv "$config.new" "$config"
fi

# A demo beat to try, once. A person who deletes it doesn't get it back.
if [ ! -e "$HOME/demo" ] && [ -z "$(ls -A "$samples" 2>/dev/null)" ]; then
    cp "$BIRD_APP/samples/demo_beat.wav" "$samples/demo_beat.part" &&
        mv "$samples/demo_beat.part" "$samples/demo_beat.wav" && : >"$HOME/demo"
fi

export KERF_DATA=$HOME KERF_SAMPLES=$samples KERF_EXPORT=$BIRD_MEDIA/LISTEN/Kerf KERF_START=load
before=$(ls "$KERF_EXPORT" 2>/dev/null)
# The exit chord signals this script too. It stays to say whether a song was exported.
trap : TERM
"$BIRD_APP/bin/kerf" --fullscreen
status=$?
[ "$(ls "$KERF_EXPORT" 2>/dev/null)" = "$before" ] || : >"${BIRD_CHANGED:-/dev/null}"
exit $status
