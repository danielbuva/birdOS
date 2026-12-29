#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")"/.. && pwd)
src=${1:?usage: check-decode.sh PREPARED_SOURCE NEW_OUTPUT}
out=${2:?}
mkdir "$out"
mkdir -p "$out/GPU/GLES"
cp "$src"/GPU/GPUCommonHW.cpp "$out/GPU/"
cp "$src"/GPU/GLES/DrawEngineGLES.cpp "$out/GPU/GLES/"
sed -n '/^void GPUCommon::Execute_WorldMtxNum(/,/^}/p' "$src/GPU/GPUCommon.cpp" >"$out/matrix.inc"
flags=()
for variant in off on; do
    if [[ $variant == on ]]; then
        flags=(-DBIRD_DECODE)
        GIT_CEILING_DIRECTORIES="$(cd "$out"/.. && pwd)" git -C "$out" apply "$root/patches/decode.patch"
    fi
    sed -n '/^void GPUCommonHW::Execute_Prim(/,/^}/p' "$out/GPU/GPUCommonHW.cpp" |
        sed -n '/^bail:$/,/if (cmdCount > 0)/{ /^bail:$/d; /if (cmdCount > 0)/d; p; }' >"$out/finish.inc"
    c++ "${flags[@]}" -O2 -std=c++17 -Wall -Wextra -Werror -Wno-unused-parameter -fno-strict-aliasing \
        -I"$out" "$root/profile/defer.cpp" -o "$out/$variant"
    "$out/$variant" > "$out/$variant.log"
    status=0
    "$out/$variant" fault 2>"$out/$variant.fault" || status=$?
    test "$status" = 1
    grep -qx 'incorrect skinning boundary' "$out/$variant.fault"
done
grep -x '0 of 2928 deferred' "$out/off.log"
grep -x '736 of 2928 deferred' "$out/on.log"
echo "Caught both unsafe deferrals"
