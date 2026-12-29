#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Use two --vertices builds without --probe or --work. Run beside count.so.
set -euo pipefail
if (( $# != 2 )); then
    echo "usage: compare-rectangles.sh CONTROL_BUILD CANDIDATE_BUILD" >&2
    exit 2
fi
qemu=${QEMU:-qemu-aarch64}
out=$(mktemp -d "$PWD/rectangles.XXXXXXXX")
plugin=$PWD/count.so
printf '%s\n' "$out"
for label in control candidate; do
    (cd "$1" && "$qemu" -cpu cortex-a53 -plugin "$plugin,out=$out/$label.csv" \
        ./PPSSPPUnitTest --bird-rectangles "$out/$label.bin") >"$out/$label.log" 2>&1
    grep -x 'draws 12289 rejected 2 vertices 294912 indices 442368 snapped 128 pixel-mapped 128 locked 352' "$out/$label.log"
    test "$(wc -c < "$out/$label.bin")" -eq 13074528
    sha256sum "$out/$label.bin"
    awk -F, '
        NR == 1 { next }
        $1 != NR-1 || $4 != 1 || $5 != "other" || $6 <= 0 || $7 <= 0 { exit 1 }
        { print $1, $6, $7 }
        END { if (NR != 8) exit 1 }
    ' "$out/$label.csv"
    shift
done
cmp "$out/control.bin" "$out/candidate.bin"
# First draw has a 32-byte header, four 40-byte vertices and six indices.
# Corrupt the palette byte selection, a texture coordinate and the first index.
for offset in 28 48 192; do
    python3 - "$out/candidate.bin" "$out/fault" "$offset" <<'PY'
from pathlib import Path
import sys
data = bytearray(Path(sys.argv[1]).read_bytes())
data[int(sys.argv[3])] ^= 1
Path(sys.argv[2]).write_bytes(data)
PY
    status=0
    cmp "$out/control.bin" "$out/fault" || status=$?
    test "$status" = 1
done
