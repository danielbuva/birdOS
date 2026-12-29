#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
if (( $# != 3 )); then
    echo "usage: check-keys.sh PATCHED_SOURCE BUILD NEW_OUTPUT_DIR" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
src=$1
build=$2
out=$3
qemu=${QEMU:-qemu-aarch64}
mkdir "$out"
for mode in reference inline; do
    flags=()
    if [[ $mode == inline ]]; then flags+=(-DBIRD_INLINE); fi
    "${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -DNDEBUG -std=gnu++17 \
        -fno-strict-aliasing -ffunction-sections -Wl,--gc-sections \
        -I"$src" -I"$src/ext" -I"$src/Common" -I"$build/include" "${flags[@]}" \
        "$here/keys.cpp" "$build/ext/CMakeFiles/xxhash.dir/xxhash.c.o" -o "$out/$mode"
    "$qemu" -cpu cortex-a53 -plugin "$PWD/count.so,out=$out/$mode.csv" "$out/$mode" >"$out/$mode.keys"
    test "$(wc -c <"$out/$mode.keys")" = 1048576
    awk -F, -v name="$mode" '
        NR == 1 { next }
        $1 != NR-1 || $4 != 1 || $5 != "other" || $6 <= 0 || $7 <= 0 { exit 1 }
        { print name, ($1 == 1 ? "hash" : "lookup"), $6, $7 }
        END { if (NR != 3) exit 1 }
    ' "$out/$mode.csv"
done
cmp "$out/reference.keys" "$out/inline.keys"
"$qemu" -cpu cortex-a53 "$out/inline" fault >"$out/fault.keys"
test "$(cmp -l "$out/reference.keys" "$out/fault.keys" | awk '{ print $1 }' || :)" = 262230
echo "65,536 keys and lookups matched. One altered high bit detected."
