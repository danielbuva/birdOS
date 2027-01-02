#!/bin/bash
# Fill the package folder $1. CC is an AArch64 compiler for musl or glibc,
# CPU the way it names the A53.
set -eu
out=$1
repo=$(cd "$(dirname "$0")/../.." && pwd)
mkdir -p "$out/bin" "$out/LICENSES"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 -B "$repo/apps/file-transfer/make-page.py" "$work/page.generated.h"
# shellcheck disable=SC2086
${CC:-aarch64-linux-musl-gcc} ${CPU:--mcpu=cortex-a53} -Os -std=gnu17 -static -s \
	-ffile-prefix-map="$repo"=. \
	-ffunction-sections -fdata-sections -Wl,--gc-sections -I"$work" -I"$repo/tools/phone" -I"$repo/apps/kit" \
	-o "$out/bin/transfer" "$repo/apps/file-transfer/transfer.c" \
	"$repo/apps/kit/bird-kit.c" "$repo/apps/kit/qrcodegen.c"
cp "$repo/LICENSE" "$out/LICENSES/GPL-2.0"
# The app kit carries Project Nayuki's QR code generator.
sed -n '1,/\*\//p' "$repo/apps/kit/qrcodegen.c" >"$out/LICENSES/qrcodegen-MIT"
