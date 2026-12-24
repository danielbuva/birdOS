#!/bin/bash
# birdOS start of SunVox (docs/APPS.md). The program is the unchanged official one; pad.so, loaded
# in front of SDL2, gives it the buttons. Songs live in CREATE/SunVox, its settings in the private folder.
set -u
songs=$BIRD_MEDIA/CREATE/SunVox
export_to=$BIRD_MEDIA/LISTEN/SunVox
own=$HOME
settings=$own/SunVox
session=$songs/.sunvox_prev_session.sunvox
backup=$HOME/session.bak.sunvox
cd "$songs" || exit 1

[ -e "$settings/sunvox_config.ini" ] || { mkdir -p "$settings" && cp "$BIRD_APP/bin/sunvox_config.ini" "$settings/"; }
# The button list opens by itself the first time.
[ -e "$HOME/seen" ] || { : >"$HOME/seen"; export BIRD_PAD_HELP=1; }

# SunVox writes its session in place, so a power cut can leave half a file. The last one that
# opened is kept, and put back when the session no longer starts like a SunVox file.
whole() { [ "$(head -c 4 "$1" 2>/dev/null)" = SVOX ]; }
if [ -e "$session" ]; then
    if whole "$session"; then
        cp "$session" "$backup.part" && sync "$backup.part" && mv "$backup.part" "$backup"
    elif whole "$backup"; then
        cp "$backup" "$session.part" && sync "$session.part" && mv "$session.part" "$session"
    fi
fi

# The instruments and effects are copied out once, where SunVox's file browser starts.
for folder in instruments effects curves; do
    [ -d "$songs/$folder" ] && continue
    ( rm -rf "$songs/.$folder.part"
      cp -r "$BIRD_APP/sunvox/$folder" "$songs/.$folder.part" && mv "$songs/.$folder.part" "$songs/$folder" ) &
done

: >"$HOME/started"
# A sound file exported into the song folder also appears in Listen, under a free name.
collect() {
    local wav name n to
    for wav in *.wav *.WAV; do
        [ -s "$wav" ] && [ "$wav" -nt "$HOME/started" ] || continue
        name=${wav%.*}
        to=$export_to/$name.wav
        n=1
        while [ -e "$to" ]; do
            n=$((n + 1))
            to="$export_to/$name $n.wav"
        done
        cp "$wav" "$to.part" && sync "$to.part" && mv -n "$to.part" "$to" && : >"${BIRD_CHANGED:-/dev/null}"
    done
}

# The exit chord signals this script too. It stays to collect exports after SunVox is gone.
trap : TERM
HOME=$songs XDG_CONFIG_HOME=$own XDG_CACHE_HOME=$own/.cache LD_PRELOAD=$BIRD_APP/lib/pad.so "$BIRD_APP/sunvox/linux_arm64/sunvox"
status=$?
sync "$session" 2>/dev/null
collect
exit $status
