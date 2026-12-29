#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Compile the test against the actual release objects, with matching headers.
set -euo pipefail
if (( $# != 3 )); then
    echo "usage: check-ranges.sh SOURCE BUILD NEW_OUTPUT_DIR" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
src=$1
build=$2
out=$3
qemu=${QEMU:-qemu-aarch64}
mkdir "$out"
obj="$build/GPU/CMakeFiles/GPU.dir/Common"
"${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -DNDEBUG -std=gnu++17 \
    -fno-strict-aliasing -ffunction-sections -Wl,--gc-sections \
    -I"$src" -I"$src/ext" -I"$src/Common" -I"$build/include" \
    "$here/ranges.cpp" "$obj/TextureCacheCommon.cpp.o" "$obj/TextureDecoder.cpp.o" \
    -o "$out/ranges"
"$qemu" -cpu cortex-a53 "$out/ranges" >"$out/ordered"
grep -x '4419 queries, 373427 ordered matches' "$out/ordered"
status=0
"$qemu" -cpu cortex-a53 "$out/ranges" fault 2>"$out/fault" || status=$?
test "$status" = 1
grep -qx 'Range check failed' "$out/fault"
"$qemu" -cpu cortex-a53 -plugin "$PWD/count.so,out=$out/counts.csv" "$out/ranges" counts >"$out/result"
printf '%s\n' 'case 0 checksum 24956608' 'case 1 checksum 786624' 'case 2 checksum 49728' | cmp - "$out/result"
awk -F, '
    NR == 1 { next }
    $1 != NR-1 || $4 != 1 || $5 != "other" || $6 <= 0 || $7 <= 0 { exit 1 }
    { print $1, $6, $7 }
    END { if (NR != 10) exit 1 }
' "$out/counts.csv"
