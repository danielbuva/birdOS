#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run from the directory containing count.so. Build PPSSPP with --probe --work.
set -euo pipefail
if (( $# < 3 || $# > 4 )); then
    echo "usage: check-depth.sh SOURCE BUILD NEW_OUTPUT_DIR [CONTROL_OUTPUT_DIR]" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
src=$1
build=$2
out=$3
qemu=${QEMU:-qemu-aarch64}
mkdir "$out"
"${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -DNDEBUG -std=gnu++17 \
    -fno-strict-aliasing -ffunction-sections -Wl,--gc-sections \
    -I"$src" -I"$src/ext" -I"$src/Common" -I"$build/include" \
    "$here/depth.cpp" "$build/GPU/CMakeFiles/GPU.dir/Common/DepthRaster.cpp.o" \
    -o "$out/run"
"$qemu" -cpu cortex-a53 -plugin "$PWD/count.so,out=$out/counts.csv" "$out/run" "$out/depth.bin"
awk -F, '
    $5 == "depth" {
        if ($1 != ++seen || $4 != 1 || $6 <= 0 || $7 <= 0 || $9 != 192) exit 1
        print $1, $6, $7
    }
    END { if (seen != 6) exit 1 }
' "$out/counts.csv"
test "$(wc -c < "$out/depth.bin")" -eq $((6 * 192 * (512 * 274 * 2 + 12)))
sha256sum "$out/depth.bin"
if (( $# == 4 )); then
    cmp "$4/depth.bin" "$out/depth.bin"
    # Mutate one bit of a private first record, including the full depth plane.
    python3 - "$out/depth.bin" "$out/fault" <<'PY'
import sys
from pathlib import Path
with open(sys.argv[1], "rb") as source:
    record = bytearray(source.read(512 * 274 * 2 + 12))
record[12 + 2 * (512 * 136 + 240)] ^= 1
Path(sys.argv[2]).write_bytes(record)
PY
    status=0
    cmp -n $((512 * 274 * 2 + 12)) "$4/depth.bin" "$out/fault" || status=$?
    test "$status" = 1
fi
