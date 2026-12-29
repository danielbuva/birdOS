#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
if (( $# != 2 )); then
    echo "usage: check-clut.sh SOURCE NEW_OUTPUT_DIR" >&2
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
out=$2
qemu=${QEMU:-qemu-aarch64}
mkdir "$out"
python3 - "$1/GPU/Common/TextureCacheCommon.cpp" "$out/transfer.inc" <<'PY'
from pathlib import Path
import sys

source = Path(sys.argv[1]).read_text().split("void TextureCacheCommon::LoadClut(", 1)[1]
neon = source.split("#elif PPSSPP_ARCH(ARM_NEON)", 1)[1].split("\n\t\t} else {", 1)[0]
body = neon[neon.index("int numBlocks = bytes / 32;"):]
if body.count("vld1q_u32(") != 2 or body.count("vst1q_u32(") != 2 or not body.endswith(("}", "#endif")):
    raise ValueError("unexpected NEON copy")
Path(sys.argv[2]).write_text(body + "\n")
PY
"${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -DNDEBUG -std=gnu++17 \
    -fno-strict-aliasing -I"$out" "$here/clut.cpp" -o "$out/transfer"
"$qemu" -cpu cortex-a53 "$out/transfer" >"$out/result"
grep -x '1040 guarded copies matched' "$out/result"
status=0
"$qemu" -cpu cortex-a53 "$out/transfer" fault 2>"$out/fault" || status=$?
test "$status" = 1
grep -x 'mismatch at 1024 bytes, offset 0' "$out/fault"
"$qemu" -cpu cortex-a53 -plugin "$PWD/count.so,out=$out/counts.csv" "$out/transfer" counts
awk -F, '
    NR == 1 { split("32 64 96 128 160 256 480 512 992 1024 1056 2016 2048", sizes, " "); next }
    $1 != NR-1 || $4 != 1 || $5 != "other" || $6 <= 0 || $7 <= 0 { exit 1 }
    { print sizes[$1], $6, $7 }
    END { if (NR != 14) exit 1 }
' "$out/counts.csv"
