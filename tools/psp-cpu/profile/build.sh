#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
include=${1:?usage: profile/build.sh QEMU_INCLUDE_DIR}
qemu=${QEMU:-qemu-aarch64}
# Compile the counting plugin for the host, its smoke test for the target.
for name in count scan copies window footprint; do
    cc -std=c11 -O2 -Wall -Werror -shared -fPIC -I"$include" $(pkg-config --cflags glib-2.0) \
        "$here/$name.c" -o "$name.so"
done
cc -std=c11 -O2 -Wall -Werror -shared -fPIC -DBIRD_CALL_SITE -I"$include" $(pkg-config --cflags glib-2.0) \
    "$here/window.c" -o site.so
if [[ -n ${2:-} ]]; then
    # The independent state reader uses the release's own XXH3 implementation.
    test -f "$2/ext/xxhash.h"
    cc -std=c11 -O2 -Wall -Werror -shared -fPIC -I"$include" -I"$2" $(pkg-config --cflags glib-2.0) \
        "$here/state.c" -o state.so
fi
"${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -fno-builtin-memcpy -fno-builtin-memmove \
    "$here/smoke.cpp" -o smoke
dir=$(mktemp -d "$PWD/smoke.XXXXXXXX")
"$qemu" -cpu cortex-a53 -plugin "$PWD/count.so,out=$dir/counts.csv" ./smoke
# The no-op markers themselves are excluded. The three nested instructions
# and their parent are attributed once, even inside a single QEMU block.
awk -F, '{n[$5]+=$6; mem[$5]+=$7; entries[$5]+=$9}
    END {
        print "outer:", n["draw"], "inner:", n["state"]
        if (n["draw"] != 4 || n["state"] != 3) exit 1
        if (entries["empty"] != 1 || n["empty"] != 0) exit 1
        split("fixed dot multi block", parts, " ")
        for (i in parts) {
            p = parts[i]
            print p, n[p], "loads:", mem[p]
            if (n[p] != 4 || mem[p] != 2) exit 1
        }
    }' "$dir/counts.csv"
PYTHONPATH="$here/.." python3 -B - "$qemu" "$dir" <<'PY'
from pathlib import Path
import subprocess
import sys
from copy_report import locations, read_sites

qemu, out = sys.argv[1], Path(sys.argv[2]) / "copies.csv"
options = locations(Path("smoke"), "aarch64-linux-gnu-")
subprocess.run([qemu, "-cpu", "cortex-a53", "-d", "plugin", "-D", "/dev/null",
                "-plugin", f"{Path.cwd()}/copies.so,{options},out={out}", "./smoke", "copies"], check=True)
observed = [(r["picture"], r["function"], r["calls"], r["bytes"]) for r in read_sites(out)]
expected = [(i, kind, 1, base + i) for i in range(1, 17) for kind, base in (("memcpy", 64), ("memmove", 32))]
if sorted(observed) != expected:
    raise SystemExit("unexpected copy counts")
print("32 in-frame copies matched")
PY
entry=$(aarch64-linux-gnu-nm smoke | awk '$3 == "_start" {print $1}')
swap=$(aarch64-linux-gnu-nm smoke | awk '$3 == "testSwap" {print $1}')
for mode in count time; do
    "$qemu" -cpu cortex-a53 -d plugin -D /dev/null \
        -plugin "$PWD/window.so,entry=$entry,swap=$swap,mode=$mode,out=$dir/$mode.csv" ./smoke test swap
    awk -F, -v mode="$mode" '
        NR == 1 { next }
        $1 != NR - 1 { exit 1 }
        mode == "count" && ($2 != 4 || $3 != 1 || $4 || $5) { exit 1 }
        mode == "time" && ($2 || $3 || $4 <= 0 || $5 <= 0) { exit 1 }
        END { if (NR != 17) exit 1 }
    ' "$dir/$mode.csv"
done
echo "16 swap intervals matched"
site=$(aarch64-linux-gnu-nm smoke | awk '$3 == "testCall" {print $1}')
for mode in count time; do
    "$qemu" -cpu cortex-a53 -d plugin -D /dev/null \
        -plugin "$PWD/site.so,entry=$entry,swap=$swap,mode=$mode,site=$site:1,out=$dir/site-$mode.csv" \
        ./smoke test one call site
    awk -F, -v mode="$mode" '
        NR == 1 { next }
        $1 != NR - 1 { exit 1 }
        mode == "count" && ($2 != 6 || $3 != 3 || $4 || $5) { exit 1 }
        mode == "time" && ($2 || $3 || $4 <= 0 || $5 <= 0) { exit 1 }
        END { if (NR != 17) exit 1 }
    ' "$dir/site-$mode.csv"
done
echo "16 nested call intervals matched"
"$qemu" -cpu cortex-a53 -plugin "$PWD/footprint.so,out=$dir/blocks.csv" ./smoke test block trace
# Avoid importing the QEMU plugin as a Python extension from the build directory.
cd "$dir"
PYTHONPATH="$here/.." python3 -B - "$dir/blocks.csv" <<'PY'
from footprint import counts
from pathlib import Path
import sys

for run, visits in zip(counts(Path(sys.argv[1])), (1, 15)):
    if run != (4 * visits, 16, 2, 2, visits, visits, visits, visits):
        raise SystemExit(f"unexpected branch counts {run}")
print("Two code regions and four instruction forms matched")
PY
