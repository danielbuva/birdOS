#!/bin/sh
# Fills an app folder: sh build.sh OUT (docs/APPS.md).
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
out=$1
mkdir -p "$out/bin" "$out/LICENSES"
"${CC:-aarch64-birdos-linux-gnu-gcc}" -mcpu=cortex-a53 -Os -std=gnu11 -s -Wall -Wextra -Werror \
	-I"$root/apps/kit" -I"$root/launcher" -o "$out/bin/games" \
	"$here/games.c" "$root/apps/kit/bird-kit.c" "$root/apps/kit/qrcodegen.c"
cp "$here/catalog.tsv" "$out/catalog.tsv"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
sed -n '1,/\*\//p' "$root/apps/kit/qrcodegen.h" >"$out/LICENSES/qrcodegen-MIT.txt"
