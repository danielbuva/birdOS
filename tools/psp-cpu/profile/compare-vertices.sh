#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Both test binaries must include --vertices. No timing or probe is required.
set -euo pipefail
count=0
if [[ ${1:-} == --count ]]; then
    count=1
    shift
fi
if (( $# != 2 )); then
    echo "usage: compare-vertices.sh [--count] CONTROL_BUILD CANDIDATE_BUILD" >&2
    exit 2
fi
qemu=${QEMU:-qemu-aarch64}
out=$(mktemp -d "$PWD/vertices.XXXXXXXX")
for label in control candidate; do
    flags=()
    if (( count )); then
        flags=(-plugin "$PWD/count.so,out=$out/$label.csv")
    fi
    (cd "$1" && "$qemu" -cpu cortex-a53 "${flags[@]}" ./PPSSPPUnitTest --bird-vertices "$out/$label.bin") \
        >"$out/$label.log" 2>&1
    grep -x '6144 draws, 216154 vertices, 6701 clipped triangles' "$out/$label.log"
    test "$(wc -c < "$out/$label.bin")" -eq 9060538
    sha256sum "$out/$label.bin"
    if (( count )); then
        # Use binaries without --probe or --work. Report the whole call.
        awk -F, '
            NR == 1 { next }
            $1 != NR-1 || $4 != 1 || $5 != "other" || $6 <= 0 || $7 <= 0 { exit 1 }
            { print $1, $6, $7 }
            END { if (NR != 13) exit 1 }
        ' "$out/$label.csv"
    fi
    shift
done
cmp "$out/control.bin" "$out/candidate.bin"
# Flip one bit of the first vertex's U coordinate in a private copy.
python3 - "$out/candidate.bin" "$out/fault" <<'PY'
from pathlib import Path
import sys
data = bytearray(Path(sys.argv[1]).read_bytes())
data[5 * 4 + 4 * 4] ^= 1
Path(sys.argv[2]).write_bytes(data)
PY
status=0
cmp "$out/control.bin" "$out/fault" || status=$?
test "$status" = 1
