#!/bin/bash
# On the unit. quiet.sh COMMAND...   Runs a test with the output muted in the sound server: the stream and what our counters read stay as they are.
# (The loudspeaker's own switch, Speaker, is no way: with it off the codec stops taking samples and the game stands still.)
# It looks every QUIET_EVERY seconds (2), so that a wait at the menu can stay quiet. Afterwards, also when the test is stopped, mute, volume, the processor's governor and its limit are what they were before, and quiet.log says so.
export XDG_RUNTIME_DIR=/var/run/0-runtime-dir PIPEWIRE_RUNTIME_DIR=/var/run/0-runtime-dir; c=/sys/devices/system/cpu/cpufreq/policy0; k=@DEFAULT_SINK@
mu() { pactl get-sink-mute $k | sed 's/.*: //'; }; vo() { pactl get-sink-volume $k | grep -o '[0-9]* / *[0-9]*%' | head -1 | cut -d' ' -f1; }
s=$(mu); w=$(vo); g=$(cat $c/scaling_governor); m=$(cat $c/scaling_max_freq); on=0; [ -n "$w" ] || { echo "no sound output" >> /run/bird-lab/quiet.log; exit 1; }
# Every game start restores the volume and unmutes, so looking alone lets up to two seconds of the game be heard: the sound server's own events mute it again at once, the slow look is only the net.
f=
back() { trap - EXIT TERM INT HUP; [ -z "$j" ] || { kill -TERM $j 2>/dev/null; wait $j; }; n=0; while [ "$(cat $c/scaling_governor)" != "$g" ] && [ $n -lt 20 ]; do sleep .25; n=$((n+1)); done
    [ -z "$f" ] || { kill $h $f 2>/dev/null; wait $h $f 2>/dev/null; }
    [ "$(cat $c/scaling_governor)" = "$g" ] || echo "$g" > $c/scaling_governor; [ "$(cat $c/scaling_max_freq)" = "$m" ] || echo "$m" > $c/scaling_max_freq
    [ "$(vo)" = "$w" ] || pactl set-sink-volume $k $w; pactl set-sink-mute $k $([ "$s" = yes ] && echo 1 || echo 0)
    # A player that was stopped by force leaves an empty claim, and birdOS then refuses to switch off. rmdir takes only empty ones, never a waiting save.
    left=; if ! pidof retroarch bird-play ppsspp PPSSPPSDL drastic dsperate >/dev/null; then for d in /run/bird/unsaved-*; do [ -d "$d" ] && rmdir "$d" 2>/dev/null && left="$left claim"; done; ls -d /run/bird/unsaved-* >/dev/null 2>&1 && left="$left SAVE-WAITING"; fi
    echo "$(date -u +%T) mute $(mu) (was $s) volume $(vo) (was $w) governor $(cat $c/scaling_governor) limit $(cat $c/scaling_max_freq), unmuted meanwhile $on times$left" >> /run/bird-lab/quiet.log; exit ${r:-1}; }
trap back EXIT TERM INT HUP
pactl set-sink-mute $k 1
exec 3< <(exec pactl subscribe); f=$!; ( while read -r l <&3; do case $l in *"'change' on sink #"*) pactl set-sink-mute $k 1;; esac; done ) & h=$!
"$@" 3<&- & j=$!
while kill -0 $j 2>/dev/null; do [ "$(mu)" = yes ] || { pactl set-sink-mute $k 1; on=$((on+1)); }; sleep ${QUIET_EVERY:-2}; done; wait $j; r=$?; j=
