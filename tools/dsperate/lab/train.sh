#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Finish one instrumented build created by profile.sh.
set -euo pipefail
out=$(realpath "${1:?Need the instrumented lab folder}")
cd "$out"
mkdir -p profile
[[ -z $(find profile -type f -print -quit) ]] || { echo "Need an empty profile directory" >&2; exit 1; }
grep -qx 'DSPERATE_PGO:STRING=generate' build/CMakeCache.txt
grep -Fxq "DSPERATE_PGO_DIR:PATH=$out/profile" build/CMakeCache.txt
runner=()
if [[ ${CROSS:-1} == 1 ]]; then runner=("${QEMU:-qemu-aarch64}" -R 256G); fi
# A different seed from measurements. Include both worker preparation
# paths while keeping assignment of work deterministic across runs.
scene() {
    echo "Training $*" >&3
    "${runner[@]}" build/tests/drawing "$@"
}
(
    trap 'cat training.err >&3' EXIT
    export LC_ALL=C
    for name in ${!DS_@}; do unset "$name"; done
    export DS_GX_THREAD=0 DS_HOST_CORES=1 DS_LAB_SEED=8675309
    for kind in short long; do scene raster 8 "$kind"; done
    export DS_DEBUG_R3D_BINS=fwd DS_LAB_SEED=481516
    for kind in short long; do scene raster 8 "$kind"; done
    export DS_DEBUG_R3D_BINS=each DS_LAB_SEED=43027
    for kind in short long town race flat; do scene raster 3 "$kind"; done
    unset DS_DEBUG_R3D_BINS
    export DS_LAB_SEED=96529
    for kind in short long; do scene geometry 4 "$kind"; done
    for kind in strip wide; do scene geometry 1 "$kind"; done
    scene layers 6 100
    scene layers 12 101 7319
    scene display 4
    if [[ ${TRAIN_TEXELS:-0} == 1 ]]; then
        for kind in short long; do
            for fmt in 2 3 4 5; do
                "${runner[@]}" build/tests/texture_cost 5 "$kind" "$fmt" 98033
            done
        done
    fi
    if [[ ${TRAIN_POOL:-0} == 1 ]]; then
        export DS_HOST_CORES=3 DS_R3D_BANDS=3 DS_LAB_SEED=24971
        for kind in short long; do "${runner[@]}" build/tests/dispatch 8 "$kind"; done
    fi
) 3>&2 2>training.err >training.out
# Several programs contribute counts to each core unit. A later
# successful write can hide an earlier loss from the use build.
if grep -Eq 'libgcov|^profiling:' training.err; then
    echo "GCC reported a problem while accumulating training counts" >&2
    exit 1
fi
expected=94
if [[ ${TRAIN_TEXELS:-0} == 1 ]]; then ((expected += 40)); fi
if [[ ${TRAIN_POOL:-0} == 1 ]]; then ((expected += 16)); fi
if [[ $(wc -l <training.out) != "$expected" ]]; then
    echo "Incomplete training output (expected $expected rows)" >&2
    exit 1
fi
# GCC identifies private functions by path. Keep source and build in
# place and use the fingerprint produced by the generate configuration.
for unit in render3d gpu3d kernels_neon engine2d; do
    [[ ${CROSS:-1} == 1 || $unit != kernels_neon ]] || continue
    find profile -name "*$unit.cpp.gcda" -size +0c -print -quit | grep -q . || {
        echo "No training counts for $unit" >&2; exit 1
    }
done
(
    cd profile
    echo "fingerprint $(cat ../build/pgo-fingerprint)"
    find . -name '*.gcda' -type f -print0 | sort -z | xargs -0 sha256sum
) > profile/MANIFEST
cmake -S src -B build -DDSPERATE_PGO=use -DDSPERATE_PGO_STRICT=ON
targets=(drawing)
maps=(build/drawing.map)
if [[ ${TRAIN_TEXELS:-0} == 1 ]]; then
    targets+=(texture_cost)
    maps+=(build/texture.map)
fi
if [[ ${TRAIN_POOL:-0} == 1 ]]; then
    targets+=(dispatch)
    maps+=(build/dispatch.map)
fi
LC_ALL=C ninja -C build -j"${JOBS:-3}" "${targets[@]}" 2>&1 | tee use.log
# A valid .gcda filename alone does not imply GCC recognized the
# functions in it. File-local function IDs can change with the path.
if grep -E 'coverage-mismatch|control flow of function|profile for function .*not found in profile data' use.log; then
    echo "Rejected profile data" >&2
    exit 1
fi
# Generating counts only visits archive members linked into the lab.
# GCC also compiles the unused ones during the use build (e.g. pc_sampler).
# Fail if *any* linked object lacks a profile. The map keeps the names of
# the original archive members even when the compiler uses LTO.
for map in "${maps[@]}"; do grep -Fq 'libdsperate_core.a(render3d.cpp.o)' "$map"; done
while IFS= read -r warning; do
    member=$(sed -n 's@.*[#/]\([^#/]*\)\.gcda.*profile count data file not found.*@\1.o@p' <<< "$warning")
    if [[ -z $member || $member == *cost.cpp.o || $member == drawing.cpp.o || $member == dispatch.cpp.o ]] ||
       grep -Fq "libdsperate_core.a($member)" "${maps[@]}"; then
        echo "Missing counts for a linked file: $warning" >&2
        exit 1
    fi
done < <(grep 'profile count data file not found' use.log)
