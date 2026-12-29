#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Use a provider-patched tree with --project. Run beside count.so.
set -euo pipefail
if (( $# != 2 )); then
    echo "usage: check-project.sh SOURCE_WITH_PROJECT NEW_OUTPUT_DIR" >&2
    exit 2
fi
root=$1
out=$2
here=$(cd -- "$(dirname -- "$0")" && pwd)
qemu=${QEMU:-qemu-aarch64}
mkdir "$out"
src=$root/GPU/Common/SoftwareTransformCommon.cpp
# Leave both functions out of line so the test includes both loops and
# the old final memcpy without optimizing across the comparison.
for name in "static void ProjectVertices" "void ProjectToOutput"; do
    echo '__attribute__((noinline, noclone))'
    sed -n "/^$name(/,/^}/p" "$src"
done >"$out/project.inc"
grep -q '^void ProjectToOutput(' "$out/project.inc"
"${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -DNDEBUG -std=gnu++17 \
    -Wall -Wextra -Werror -fno-strict-aliasing -fno-math-errno -Wno-multichar \
    -ffunction-sections -Wl,--gc-sections -DUSING_GLES2 -DPPSSPP_NO_X11 \
    -I"$out" -isystem "$root" -isystem "$root/ext/ffmpeg" "$here/project.cpp" -o "$out/check"
"$qemu" -cpu cortex-a53 -plugin "$PWD/count.so,out=$out/count.csv" "$out/check" >"$out/matches"
grep -x '5880 trials, 3434304 vertices, 137372160 bytes, failures 0' "$out/matches"
awk -F, '
    $5 == "project" || $5 == "vertex" {
        if ($1 < 1 || $1 > 3 || $4 != 1 || seen[$1,$5]++ || $6 <= $7 || $7 <= 0) exit 1
        if ($9 != ($1 == 1 ? 312 : $1 == 2 ? 144 : 34)) exit 1
        print $1, $5, $6, $7, $9
        n++
    }
    END { if (n != 6) exit 1 }
' "$out/count.csv"
status=0
"$qemu" -cpu cortex-a53 "$out/check" fault >"$out/fault" || status=$?
test "$status" = 1
grep -x '5880 trials, 3434304 vertices, 137372160 bytes, failures 1' "$out/fault"
