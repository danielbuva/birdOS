#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Two builds of DSperate have to make the same pictures, sound and positions.
#
#   tools/dsperate/check-same.sh OLD NEW [SEED [COUNT]]
#
# OLD and NEW are build folders for AArch64 with the tests and the headless program, such as
# OUT/build of lab/build.sh. Run it with another SEED each time. It compares:
#   COUNT random 3D scenes and COUNT/4 that are sent again with small changes; random 2D
#   layers and long and short polygons when both builds have the lab's programs;
#   six test programs: when each processor ran, pictures, sound and a position; and that
#   position opened by the other build, played on.
# No game is needed. Times mean nothing here.
set -uo pipefail
old=$(cd "${1:?OLD}" && pwd) || exit 2; new=$(cd "${2:?NEW}" && pwd) || exit 2
seed=${3:-1}; count=${4:-160}
here=$(cd "$(dirname "$0")" && pwd)
run=(timeout 600); [[ $(uname -m) == aarch64 ]] || run+=(qemu-aarch64 -L /usr/aarch64-linux-gnu)
headless=src/frontend/headless/dsperate-headless
for b in "$old" "$new"; do
    for p in tests/render3d_scenes tests/again_scenes $headless; do
        [[ -x $b/$p ]] || { echo "not built: $b/$p" >&2; exit 2; }
    done
done
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
fail=0
verdict() { # NAME FILE: the same in both, and not empty
    if [[ -s $work/old.$2 ]] && cmp -s "$work/old.$2" "$work/new.$2"; then echo "same: $1"
    else echo "DIFFERENT: $1"; fail=1; fi
}
both() { # NAME PROGRAM ARGS...: the same lines from both
    local name=$1 program=$2; shift 2
    "${run[@]}" "$old/tests/$program" "$@" >"$work/old.lines" 2>/dev/null & local a=$!
    "${run[@]}" "$new/tests/$program" "$@" >"$work/new.lines" 2>/dev/null & local b=$!
    wait $a || { echo "FAILED in OLD: $name"; fail=1; }
    wait $b || { echo "FAILED in NEW: $name"; fail=1; }
    verdict "$name, $(wc -l <"$work/new.lines") lines" lines
}
both "3D scenes" render3d_scenes "$seed" "$count"
both "3D scenes sent again" again_scenes "$seed" $((count / 4))
for p in "layers_cost 200 0 $seed" "varied_cost 12 short" "varied_cost 12 long"; do
    set -- $p
    if [[ -x $old/tests/$1 && -x $new/tests/$1 ]]; then both "$p" "$@"; else echo "skip - $1 is not in both builds"; fi
done
# Slices, compared as pictures are. When a game reads memory that a worker still draws into, a slice
# ends one block sooner or later depending on when the worker is done, in every build of upstream's
# too. So where they differ, both run again with that kind of late drawing off, which has to agree.
slices() { # NAME OPTIONS-OLD OPTIONS-NEW
    if ! cmp -s "$work/old.slices" "$work/new.slices"; then
        DS_DEBUG_NOLAG=1 machine again-old "$old" "$rom" $2 &
        DS_DEBUG_NOLAG=1 machine again-new "$new" "$rom" $3 & wait
        mv "$work/again-old.slices" "$work/old.slices"; mv "$work/again-new.slices" "$work/new.slices"
    fi
    verdict "$1" slices
}
machine() { # WHO BUILD ROM OPTIONS...
    local who=$1 build=$2 rom=$3; shift 3
    DS_DEBUG_SLICES=1 "${run[@]}" "$build/$headless" --direct "$rom" --hash-frames "$work/$who.pictures" \
        --dump-audio "$work/$who.sound" "$@" 2>&1 | grep '^\[\(slice\|fire\)' | md5sum >"$work/$who.slices"
}
for rom in "$here"/programs/*.nds; do
    name=$(basename "$rom" .nds)
    machine old "$old" "$rom" --frames 40 --save-state-at "21:$work/old.position" &
    machine new "$new" "$rom" --frames 40 --save-state-at "21:$work/new.position" & wait
    slices "$name, slices" "--frames 40" "--frames 40"
    for what in pictures sound position; do verdict "$name, $what" $what; done
    rm -f "$work"/*.pictures "$work"/*.sound
    machine old "$old" "$rom" --frames 25 --load-state "$work/new.position" &
    machine new "$new" "$rom" --frames 25 --load-state "$work/old.position" & wait
    slices "$name, slices after the other build's position" "--frames 25 --load-state $work/new.position" "--frames 25 --load-state $work/old.position"
    for what in pictures sound; do verdict "$name, $what after the other build's position" $what; done
    rm -f "$work"/old.* "$work"/new.* "$work"/again-*
done
[[ $fail == 0 ]] && echo "check-same: ok, seed $seed"
exit $fail
