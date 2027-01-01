#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname "$0")/../../.." && pwd)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-dpad-menu.XXXXXX")
trap 'rm -rf "$tmp"' EXIT INT TERM HUP
python3 -B "$root/kernel/rocknix/tests/made-up-library.py" "$tmp/made-up.h" "$tmp/same.catalog"
"${CC:-clang}" -std=c11 -O0 -Wall -Wextra -Werror -Wno-unused-function -Wno-unused-variable \
    -DBIRD_CONTRACT_HEADER="\"$root/devices/rg35xxsp/bird-device-contract.h\"" \
    -DBIRD_CATALOG_HEADER="\"$tmp/made-up.h\"" -DBIRD_DPAD_DIR="\"$tmp\"" \
    "$root/kernel/rocknix/tests/dpad-launcher-host.c" -o "$tmp/check"
"$tmp/check"
