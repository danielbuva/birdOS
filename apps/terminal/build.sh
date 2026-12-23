#!/bin/bash
# app.py runs this in a folder that holds libvterm/ and spleen/. $1 is the package folder.
# CC is a compiler for AArch64 and glibc 2.41 or older. FLAGS is for tests.
set -euo pipefail
out=$(realpath -m "$1")
here=$(cd "$(dirname "$0")" && pwd)
CC=${CC:-aarch64-linux-gnu-gcc}
read -ra flags <<<"${FLAGS:--mcpu=cortex-a53 -Os -s -ffunction-sections -fdata-sections -Wl,--gc-sections}"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$out/bin" "$out/LICENSES"
cp -R libvterm/src libvterm/include "$work/"
for table in "$work"/src/encoding/*.tbl; do
	perl -CSD libvterm/tbl2inc_c.pl "$table" >"${table%.tbl}.inc"
done
python3 -B "$here/font.py" spleen >"$work/font.h"
"$CC" "${flags[@]}" -std=c99 -w -c -I"$work/include" -I"$work/src" "$work"/src/*.c
mv ./*.o "$work/"
"$CC" "${flags[@]}" -std=gnu11 -Wall -Wextra -Werror -I"$work" -I"$work/include" -o "$out/bin/terminal" \
	"$here/terminal.c" "$here"/../kit/{bird-kit,qrcodegen}.c "$work"/*.o -lutil
cp "$here/../../LICENSE" "$out/LICENSES/birdOS-GPL-2.0.txt"
cp libvterm/LICENSE "$out/LICENSES/libvterm-MIT.txt"
cp spleen/LICENSE "$out/LICENSES/Spleen-BSD-2-Clause.txt"
sed -n '1,/\*\//p' "$here/../kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT.txt"
