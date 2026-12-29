#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Run beside count.so. The two PPSSPPUnitTest builds must include --vertices.
set -euo pipefail
if (( $# != 2 )); then
    echo "usage: compare-decode.sh CONTROL_BUILD CANDIDATE_BUILD" >&2
    exit 2
fi
qemu=${QEMU:-qemu-aarch64}
plugin=$PWD/count.so
out=$(mktemp -d "$PWD/decode.XXXXXXXX")
printf '%s\n' "$out"
for label in control candidate; do
    (cd "$1" && "$qemu" -cpu cortex-a53 -plugin "$plugin,out=$out/$label.csv" \
        ./PPSSPPUnitTest --bird-decode "$out/$label.bin") >"$out/$label.log" 2>&1
    grep -x '72 generated decoders, 144 calls, 18576 vertices' "$out/$label.log"
    test "$(wc -c < "$out/$label.bin")" -eq 707904
    sha256sum "$out/$label.bin"
    awk -F, '
        $5 != "vertex" { next }
        $1 != ++seen || $4 != 1 || $6 <= 0 || $7 <= 0 || $9 != 9 { exit 1 }
        { print $1, $6, $7 }
        END { if (seen != 16) exit 1 }
    ' "$out/$label.csv" | tee "$out/$label.txt"
    shift
done
cmp "$out/control.bin" "$out/candidate.bin"
# Flip one bit in the first record after its 16-byte header.
python3 - "$out/candidate.bin" "$out/fault" <<'PY'
from pathlib import Path
import sys
data = bytearray(Path(sys.argv[1]).read_bytes())
data[16] ^= 1
Path(sys.argv[2]).write_bytes(data)
PY
status=0
cmp "$out/control.bin" "$out/fault" || status=$?
test "$status" = 1
