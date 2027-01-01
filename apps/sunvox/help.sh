#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
recipe=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
out=$1
pad_flag=${2:-}
mkdir -p "$out/LICENSES"
# Render the localized sheets on the host. The adapter needs only the pictures.
render=$(mktemp -d)
trap 'rm -rf "$render"' EXIT
"${HOSTCC:-cc}" -O2 -std=c11 ${pad_flag:+"$pad_flag"} "$recipe/help-art.c" -o "$render/paint"
python3 -B "$recipe/../../generate-launcher-menu.py" --languages "$render/words"
mkdir -p "$out/bin/help"
for file in "$render"/words/*.birdlang; do
    lang=$(basename "$file" .birdlang)
    "$render/paint" "$file" "$out/bin/help/$lang.ink"
done
cp "$recipe/../../LICENSES/OFL-1.1.txt" "$out/LICENSES/SunVox-help-OFL-1.1.txt"
