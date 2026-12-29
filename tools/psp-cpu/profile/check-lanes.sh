#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
if (( $# != 4 )); then
    echo "usage: check-lanes.sh SOURCE OFF_BUILD ON_BUILD NEW_OUTPUT_DIR" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
out=$4
qemu=${QEMU:-qemu-aarch64}
object=ext/CMakeFiles/xxhash.dir/xxhash.c.o
if cmp -s "$2/$object" "$3/$object"; then
    echo "The two xxhash objects are identical" >&2
    exit 1
fi
mkdir "$out"
for mode in off on; do
    build=$2
    if [[ $mode == on ]]; then build=$3; fi
    "${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -DNDEBUG -std=gnu++17 \
        -fno-strict-aliasing -ffunction-sections -Wl,--gc-sections -I"$1" \
        "$here/lanes.cpp" "$build/$object" -o "$out/$mode"
    "$qemu" -cpu cortex-a53 "$out/$mode" >"$out/$mode.values"
    test "$(wc -c <"$out/$mode.values")" = $((16 * (4098 + 16) * 48))
    "$qemu" -cpu cortex-a53 -plugin "$PWD/count.so,out=$out/$mode.csv" \
        "$out/$mode" counts >"$out/$mode.batches"
    test "$(wc -c <"$out/$mode.batches")" = $((13 * 512 * 8))
    awk -F, -v name="$mode" '
        NR == 1 { split("8 32 128 240 241 256 512 1024 1025 2048 4096 16384 65536", sizes, " "); next }
        $1 != NR-1 || $4 != 1 || $5 != "other" || $6 <= 0 || $7 <= 0 { exit 1 }
        { print name, sizes[$1], $6, $7 }
        END { if (NR != 14) exit 1 }
    ' "$out/$mode.csv"
done
cmp "$out/off.values" "$out/on.values"
cmp "$out/off.batches" "$out/on.batches"
"$qemu" -cpu cortex-a53 "$out/on" fault >"$out/fault.values"
test "$(cmp -l "$out/off.values" "$out/fault.values" | awk '{print $1}' || :)" = 49153
echo "65,824 inputs matched. One altered bit detected."
