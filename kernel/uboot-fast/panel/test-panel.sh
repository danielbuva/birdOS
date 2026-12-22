#!/bin/sh
# Build and run the panel's host test: the sequence and the U-Boot hook against a model of the panel's bus.
set -eu
HERE=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
command -v dtc >/dev/null || { echo 'SKIP: dtc is not installed'; exit 77; }
echo '#include <libfdt.h>' | ${CC:-cc} -E - >/dev/null 2>&1 || { echo 'SKIP: libfdt headers are not installed'; exit 77; }
BIRD_PANEL_TMP=$(mktemp -d "${TMPDIR:-/tmp}/bird-panel.XXXXXX")
export BIRD_PANEL_TMP
trap 'rm -rf "$BIRD_PANEL_TMP"' EXIT
# The hook's U-Boot headers are the model's.
sed '/^#include/d' "$HERE/bird-panel-hook.c" >"$BIRD_PANEL_TMP/hook-under-test.h"
${CC:-cc} -std=gnu11 -g -O1 -fsanitize=address,undefined -Wall -Wextra -Werror -Wno-unused-parameter -Wno-unused-variable -DBIRD_PANEL_FDT \
    -I "$HERE" -I "$BIRD_PANEL_TMP" "$HERE/bird-panel.c" "$HERE/test-panel.c" -lfdt -o "$BIRD_PANEL_TMP/test"
"$BIRD_PANEL_TMP/test"
