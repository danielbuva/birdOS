#!/bin/sh
# Build and run the panel's host test: the sequence and the U-Boot hook against a model of the panel's bus.
set -eu
HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
command -v dtc >/dev/null || { echo 'SKIP: dtc is not installed'; exit 77; }
cflags=$(pkg-config --cflags libfdt 2>/dev/null || :)
libs=$(pkg-config --libs libfdt 2>/dev/null || echo -lfdt)
echo '#include <libfdt.h>' | ${CC:-cc} $cflags -E - >/dev/null 2>&1 || { echo 'SKIP: libfdt headers are not installed'; exit 77; }
BIRD_PANEL_TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-panel.XXXXXX")
export BIRD_PANEL_TMP
trap 'rm -rf "$BIRD_PANEL_TMP"' EXIT
# The hook's U-Boot headers are the model's.
sed '/^#include/d' "$HERE/bird-panel-hook.c" >"$BIRD_PANEL_TMP/hook-under-test.h"
for device in '' -DRG35XXSP; do
    ${CC:-cc} -std=gnu11 -g -O1 -fsanitize=address,undefined -Wall -Wextra -Werror -Wno-unused-parameter -Wno-unused-variable -DBIRD_PANEL_FDT \
        $device $cflags -I "$HERE" -I "$BIRD_PANEL_TMP" "$HERE/bird-panel.c" "$HERE/test-panel.c" $libs -o "$BIRD_PANEL_TMP/test"
    "$BIRD_PANEL_TMP/test"
done
