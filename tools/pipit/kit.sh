#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Builds Pipit's handheld kit (kit.c): tools/pipit/kit.sh OUT. Needs clang, lld
# and a C library for AArch64 Linux (on Ubuntu: libc6-dev-arm64-cross).
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:?where the kit goes}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$out"
sed -n "/^static const struct glyph font\['x'/,/^};/p" "$root/launcher/bird-launcher.c" > "$work/font.inc"
${CC:-clang} --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -fno-builtin -static -s -fuse-ld=lld \
	-Wall -Wextra -Werror -Wno-unused-function -I "$work" -o "$out/pipit-kit" "$root/tools/pipit/kit.c"
