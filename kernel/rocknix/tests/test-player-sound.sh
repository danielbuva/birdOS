#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
set -eu
[ "$(uname -s)" = Linux ] || { echo "SKIP: needs Linux sound headers"; exit 77; }
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT INT TERM HUP
"${CC:-cc}" -std=gnu11 -O2 -Wall -Werror -Wno-unused-function -Wno-unused-variable \
    "$root/tools/system/check-player-sound.c" -lm -pthread -o "$tmp/sound"
"$tmp/sound"
