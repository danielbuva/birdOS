#!/bin/sh
# Two follow-ups on a game's states. Writes only into OUT and /tmp; never opens a save.
#   sh follow.sh OUT MGBA_CORE.so GAME.gba STATE_NUMBER...        (numbers as in states.txt, e.g. 000291)
# sound: loudness of the two seconds after each state, in mGBA, in arqGBA from the state, and in arqGBA
#        played there from the start without any state. Tells a voice lost in the load from arqGBA's own level.
# near:  for a state whose first differing picture is late, whether arqGBA's picture there is one of mGBA's
#        three before or after it (timing) or none (drawing).
here=$(cd "$(dirname "$0")" && pwd)
out=$1 mgba=$2 rom=$3; shift 3
work=/tmp/arq-follow; rm -rf "$work"; mkdir -p "$out" "$work" /tmp/arq-states-empty
"$here/states" "$mgba" "$rom" make 7200 97 "$work" >/dev/null 2>&1
a="$here/arq-states.so"
for at in "$@"; do
    s="$work/$at.state"
    m=$("$here/states" "$mgba" "$rom" load 10 120 "$s" "$work/m" 2>/dev/null | sed -n 's/^LOUD //p')
    l=$("$here/states" "$a" "$rom" load 10 120 "$s" "$work/a" 2>/dev/null | sed -n 's/^LOUD //p')
    first=$(awk 'NR==FNR{m[FNR]=$0;next} m[FNR]!=$0{print FNR-1; exit}' "$work/m" "$work/a")
    f=$(NOLOAD=1 "$here/states" "$a" "$rom" load "$(expr "$at" + 0)" 120 "$s" "$work/f" 2>/dev/null | sed -n 's/^LOUD //p')
    near=-
    if [ -n "$first" ] && [ "$first" -gt 1 ]; then
        near=none
        line=$(sed -n "$((first + 1))p" "$work/a")
        for d in -3 -2 -1 1 2 3; do
            [ $((first + 1 + d)) -ge 1 ] && [ "$(sed -n "$((first + 1 + d))p" "$work/m")" = "$line" ] && near=$d && break
        done
    fi
    echo "$at loud=$m/$l/$f first=${first:--} near=$near" | tee -a "$out/follow.txt"
done
rm -rf "$work"
