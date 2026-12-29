#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
if (( $# != 2 )); then
    echo "usage: check-transfer.sh SOURCE_WITH_TRANSFER NEW_OUTPUT_DIR" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
out=$2
qemu=${QEMU:-qemu-aarch64}
mkdir "$out"
sed -n '/^static bool TryLinearTransfer(/,/^}/p' "$1/GPU/GPUCommon.cpp" >"$out/transfer.inc"
test -s "$out/transfer.inc"
"${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -DNDEBUG -std=gnu++17 \
    -Wall -Wextra -Werror -fno-strict-aliasing -I"$out" "$here/transfer.cpp" -o "$out/check"
"$qemu" -cpu cortex-a53 "$out/check" >"$out/matches"
grep -x '143 copies, 81 fallbacks, 281168 in-range hints matched' "$out/matches"
status=0
"$qemu" -cpu cortex-a53 "$out/check" fault 2>"$out/fault" || status=$?
test "$status" = 1
grep -x 'mismatch at 107008 bytes' "$out/fault"
