#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Fills an app folder: sh build.sh OUT (docs/APPS.md). CC is a compiler for the handheld.
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$here/../..
out=$1
mkdir -p "$out/bin" "$out/LICENSES"
"${CC:-aarch64-birdos-linux-gnu-gcc}" -mcpu=cortex-a53 -Os -std=gnu11 -s -Wall -Wextra -Werror \
	-ffile-prefix-map="$(cd "$root" && pwd)"=. \
	-I"$here" -I"$root/apps/kit" -I"$root/launcher" -o "$out/bin/warbler-deck" \
	"$here/deck.c" "$root/apps/kit/bird-kit.c" "$root/apps/kit/qrcodegen.c" -lm
cp "$here/app.tsv" "$here/skin.h" "$here/skin.py" "$here/own_skin.py" "$out/"
python3 -B "$here/skin.py" "$out/own.skin"
cp "$root/LICENSE" "$out/LICENSES/GPL-2.0.txt"
sed -n '1,/\*\//p' "$root/apps/kit/qrcodegen.h" >"$out/LICENSES/qrcodegen-MIT.txt"
