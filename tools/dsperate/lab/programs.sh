#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# programs.sh BUILD NEW_OUTPUT [CONTROL_OUTPUT]  (AArch64)
# Same run as ../programs/README.md, saving every sound sample for A/B too.
set -euo pipefail
tests=$(cd "$(dirname "$0")"/../programs && pwd)
headless=$(realpath "${1:?supply build directory}/src/frontend/headless/dsperate-headless")
out=${2:?supply new output directory}
mkdir "$out"
runner=()
if [[ -n ${QEMU:-} ]]; then runner=("$QEMU"); fi
export DS_PROFILE=1 DS_HOST_CORES=4 DS_R3D_BANDS=3 DS_GX_THREAD=1 DS_2D_BWORKER=1
for program in cpu geometry graphics2d capture blend audio; do
    cp "$tests/$program.nds" "$out/"
    for mode in jit interp; do
        echo "$program $mode"
        flags=()
        if [[ $mode == interp ]]; then flags=(--interp); fi
        base=$out/$program.$mode
        "${runner[@]}" "$headless" --direct "$out/$program.nds" "${flags[@]}" --frames 1810 \
            --hash-frames "$base.hash" --sweep-log "$base.sweep" --dump-audio "$base.pcm" \
            --dump-frames "$base.frame" --dump-at 1809 >"$base.log" 2>&1
        test -s "$base.pcm"
        if [[ -n ${3:-} ]]; then
            for suffix in hash frame pcm; do cmp "$3/$program.$mode.$suffix" "$base.$suffix"; done
        fi
    done
    python3 -B "$tests/check-results.py" "$out" "$program"
done
