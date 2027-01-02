#!/bin/sh
# Fills an app folder: sh build.sh OUT (docs/APPS.md). CC is a compiler for the
# handheld; app.py refuses one that needs a newer C library than it has.
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$(CDPATH= cd -- "$here/../.." && pwd)
out=$1
mkdir -p "$out/bin" "$out/LICENSES"
"${CC:-aarch64-birdos-linux-gnu-gcc}" -mcpu=cortex-a53 -Os -std=gnu11 -s -Wall -Wextra -Werror \
	-ffile-prefix-map="$root"=/usr/src/birdOS \
	-I"$here" -I"$root/apps/kit" -I"$root/launcher" -o "$out/bin/radio" \
	"$here/app.c" "$here/radio-data.c" "$here/radio-player.c" \
	"$root/apps/kit/bird-kit.c" "$root/apps/kit/qrcodegen.c"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
sed -n '1,/\*\//p' "$root/apps/kit/qrcodegen.h" >"$out/LICENSES/qrcodegen-MIT.txt"
