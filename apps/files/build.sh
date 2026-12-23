#!/bin/bash
# Fill the package folder $1. CC is an AArch64 compiler for musl or glibc,
# CPU the way it names the A53.
set -eu
out=$1
repo=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$out/bin" "$out/lib" "$out/LICENSES"
python3 -B "$repo/apps/file-transfer/make-page.py" --tables "$out/lib/tables.json"
cp "$repo/apps/files/place.py" "$out/lib/place.py"
# shellcheck disable=SC2086
${CC:-aarch64-linux-musl-gcc} ${CPU:--mcpu=cortex-a53} -Os -std=gnu17 -static -s \
	-ffunction-sections -fdata-sections -Wl,--gc-sections -I"$repo/tools/phone" -I"$repo/apps/kit" \
	-o "$out/bin/files" "$repo/apps/files/files.c" \
	"$repo/apps/kit/bird-kit.c" "$repo/apps/kit/qrcodegen.c"
cp "$repo/LICENSE" "$out/LICENSES/GPL-2.0"
# The app kit carries Project Nayuki's QR code generator.
sed -n '1,/\*\//p' "$repo/apps/kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT"
