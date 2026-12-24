#!/bin/bash
# Fills the package folder $1. CC is an AArch64 compiler for glibc 2.41 or older.
set -euo pipefail
out=$1
here=$(cd "$(dirname "$0")" && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
mkdir -p "$out/bin" "$out/LICENSES"
flags=(-mcpu=cortex-a53 -Os -std=gnu11 -Wall -Wextra -Werror -s -ffunction-sections -fdata-sections -Wl,--gc-sections)
"$CC" "${flags[@]}" -o "$out/bin/screen" "$here/screen.c" "$here"/../kit/{bird-kit,qrcodegen}.c
"$CC" "${flags[@]}" -static -o "$out/bin/screen-apply" "$here/apply.c"
cp "$here/../../LICENSE" "$out/LICENSES/birdOS-GPL-2.0.txt"
# The kit carries Project Nayuki's QR code generator.
sed -n '1,/\*\//p' "$here/../kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT.txt"
