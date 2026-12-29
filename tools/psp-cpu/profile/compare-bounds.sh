#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run from the directory containing scan.so. Keep both byte streams locally.
set -euo pipefail
if (( $# != 2 )); then
    echo "usage: compare-bounds.sh CONTROL_BUILD CANDIDATE_BUILD" >&2
    exit 2
fi
qemu=${QEMU:-qemu-aarch64}
plugin=$PWD/scan.so
dir=$(mktemp -d "$PWD/scans.XXXXXXXX")
printf '%s\n' "$dir"
for label in control candidate; do
    # QEMU user mode loads the symbol table with plugin logging enabled.
    (cd "$1" && "$qemu" -cpu cortex-a53 -d plugin -D /dev/null \
         -plugin "$plugin,out=$dir/$label.bin" ./PPSSPPUnitTest BoundingBoxFast) \
        >"$dir/$label.log" 2>&1
    grep '^Scans 50007,' "$dir/$label.log"
    grep '1 tests passed\.' "$dir/$label.log"
    test "$(wc -c < "$dir/$label.bin")" -eq 8001120
    sha256sum "$dir/$label.bin"
    shift
done
cmp "$dir/control.bin" "$dir/candidate.bin"
# Flip the low bit of the first lane, before reduction to a cull decision.
python3 - "$dir/candidate.bin" "$dir/fault" <<'PY'
from pathlib import Path
import sys
data = bytearray(Path(sys.argv[1]).read_bytes())
data[0] ^= 1
Path(sys.argv[2]).write_bytes(data)
PY
status=0
cmp "$dir/control.bin" "$dir/fault" || status=$?
test "$status" = 1
