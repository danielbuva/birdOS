#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# The view Pipit opens on (door.c): tools/pipit/door.sh [OUT]. Run it after a
# change to the renderer or the shop. Needs clang, lld, qemu-aarch64 and a C
# library for AArch64 Linux (on Ubuntu: qemu-user libc6-dev-arm64-cross).
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd)
out=${1:-$root/launcher/pipit/door.generated.h}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sed -n "/^static const struct glyph font\['x'/,/^};/p" "$root/launcher/bird-launcher.c" > "$work/font.inc"
${CC:-clang} --target=aarch64-linux-gnu -mcpu=cortex-a53 -O2 -static -fuse-ld=lld -Wall -Wextra -Werror \
	-Wno-unused-function -I "$work" -o "$work/door" "$root/tools/pipit/door.c"
qemu-aarch64 "$work/door" > "$work/door.h"
cp "$work/door.h" "$out"
