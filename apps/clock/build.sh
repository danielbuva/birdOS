#!/bin/bash
# Fills the package folder $1. CC is an AArch64 compiler for glibc 2.41 or older.
# bin/clock-wait is static, because it stays while a timer runs. CC_STATIC may name a
# musl compiler for it, which makes it smaller.
set -euo pipefail
out=$1
here=$(cd "$(dirname "$0")" && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
flags=(-mcpu=cortex-a53 -Os -std=gnu11 -Wall -Wextra -Werror -s -ffunction-sections -fdata-sections -Wl,--gc-sections)
mkdir -p "$out/bin" "$out/LICENSES"
"$CC" "${flags[@]}" -o "$out/bin/clock" "$here"/{clock,clock-data,ring}.c "$here"/../kit/{bird-kit,qrcodegen}.c -lm
"${CC_STATIC:-$CC}" "${flags[@]}" -static -o "$out/bin/clock-wait" "$here/clock-wait.c"
cp "$here/../../LICENSE" "$out/LICENSES/birdOS-GPL-2.0.txt"
# The kit carries Project Nayuki's QR code generator.
sed -n '1,/\*\//p' "$here/../kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT.txt"
