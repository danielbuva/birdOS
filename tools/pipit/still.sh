#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Stills of Pipit's shop on a computer: tools/pipit/still.sh OUT
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:?where the pictures go}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$out"
sed -n "/^static const struct glyph font\['x'/,/^};/p" "$root/launcher/bird-launcher.c" > "$work/font.inc"
${CC:-clang} -O2 -Wall -Wextra -Werror -fno-math-errno -I "$work" -o "$work/still" "$root/tools/pipit/still.c"
"$work/still" "$out"
