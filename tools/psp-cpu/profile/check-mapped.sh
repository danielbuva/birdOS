#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")"/.. && pwd)
path=Common/GPU/OpenGL
src=${1:?usage: check-mapped.sh PREPARED_SOURCE NEW_OUTPUT}
out=${2:?}
mkdir "$out"
mkdir -p "$out/$path"
cp "$src/$path"/{GLMemory.h,GLMemory.cpp,GLRenderManager.h} "$out/$path/"
mkdir -p "$out/GPU/GLES"
cp "$src/GPU/GLES/DrawEngineGLES.cpp" "$out/GPU/GLES/"
flags=()
for variant in off on; do
    if [[ $variant == on ]]; then
        flags=(-DBIRD_MAPPED)
        GIT_CEILING_DIRECTORIES="$(cd "$out"/.. && pwd)" git -C "$out" apply "$root/patches/mapped.patch"
    fi
    sed '/^#include/d' "$out/$path/GLMemory.h" > "$out/stream.h"
    sed '/^#include/d' "$out/$path/GLMemory.cpp" > "$out/stream.inc"
    c++ "${flags[@]}" -O2 -std=c++17 -Wall -Wextra -Werror -Wno-sign-compare -I"$out" "$root/profile/mapped.cpp" -o "$out/$variant"
    "$out/$variant" > "$out/$variant.log"
    status=0
    "$out/$variant" fault 2>"$out/$variant.fault" || status=$?
    test "$status" = 1
    grep -qx 'stream mismatch' "$out/$variant.fault"
done
grep -x '904 local and 0 mapped bytes' "$out/off.log"
grep -x '440 local and 464 mapped bytes' "$out/on.log"
echo "Caught both one-bit faults"
