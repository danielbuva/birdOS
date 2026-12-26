#!/bin/sh
# Do mGBA's saved states open in arqGBA? Plays each game in the unit's mGBA, saving a state every
# 97 frames (menus, loading and play), then opens each in both and runs both on for two seconds.
# Writes only into OUT and /tmp. Never opens or writes a save. About 3 minutes a game.
#   sh run.sh OUT MGBA_CORE.so GAME.gba ...        (unzipped games; BIOSDIR=dir for a gba_bios.bin)
here=$(cd "$(dirname "$0")" && pwd)
loud() { sed -n "s/^LOUD //p" "$1"; }
out=$1 mgba=$2
shift 2
mkdir -p "$out" /tmp/arq-states-empty
for rom in "$@"; do
    name=$(basename "$rom" .gba)
    work=/tmp/arq-states/$name
    rm -rf "$work"; mkdir -p "$work" "$out/$name"
    "$here/states" "$mgba" "$rom" make 7200 97 "$work" >"$out/$name/make.log" 2>&1
    total=0 refused=0 failed=0
    for state in "$work"/*.state; do
        at=$(basename "$state" .state)
        total=$((total + 1))
        "$here/states" "$mgba" "$rom" load 10 120 "$state" "$work/$at.m" >"$work/$at.mlog" 2>/dev/null
        "$here/states" "$here/arq-states.so" "$rom" load 10 120 "$state" "$work/$at.a" >"$work/$at.log" 2>&1
        code=$?
        if [ $code = 1 ]; then
            refused=$((refused + 1))
            echo "$at refused: $(grep -m1 MESSAGE "$work/$at.log")" >>"$out/$name/states.txt"
        elif [ $code != 0 ]; then
            failed=$((failed + 1))
            echo "$at failed rc=$code" >>"$out/$name/states.txt"
            cp "$state" "$out/$name/"
        else
            differ=$(awk 'NR==FNR{m[FNR]=$0;next} m[FNR]!=$0{n++} END{print n+0}' "$work/$at.m" "$work/$at.a")
            pictures=$(sort -u "$work/$at.a" | wc -l)
            saved=
            grep -q "SAVE CHANGED" "$work/$at.log" && saved=" SAVE-CHANGED"
            first=$(awk 'NR==FNR{m[FNR]=$0;next} m[FNR]!=$0{print FNR-1; exit}' "$work/$at.m" "$work/$at.a")
            echo "$at differ=$differ/120 first=${first:--} pictures=$pictures loud=$(loud "$work/$at.mlog")/$(loud "$work/$at.log")$saved" >>"$out/$name/states.txt"
            # The first picture that differs tells a fault of the load (0 or 1) from the two drifting apart later.
            if [ "$differ" -gt 0 ]; then
                DUMP=$first DUMPTO="$out/$name/$at.m.ppm" "$here/states" "$mgba" "$rom" load 10 120 "$state" "$work/$at.m2" >/dev/null 2>&1
                DUMP=$first DUMPTO="$out/$name/$at.a.ppm" "$here/states" "$here/arq-states.so" "$rom" load 10 120 "$state" "$work/$at.a2" >/dev/null 2>&1
            fi
        fi
    done
    echo "$name states=$total refused=$refused failed=$failed" | tee -a "$out/summary.txt"
    rm -rf "$work"
done
