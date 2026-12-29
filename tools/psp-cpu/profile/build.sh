#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
include=${1:?usage: profile/build.sh QEMU_INCLUDE_DIR}
qemu=${QEMU:-qemu-aarch64}
# Compile the counting plugin for the host, its smoke test for the target.
for name in count scan copies window footprint scopes traffic flow access; do
    cc -std=c11 -O2 -Wall -Werror -shared -fPIC -I"$include" $(pkg-config --cflags glib-2.0) \
        "$here/$name.c" -o "$name.so"
done
cc -std=c11 -O2 -Wall -Werror -shared -fPIC -DBIRD_CALL_SITE -I"$include" $(pkg-config --cflags glib-2.0) \
    "$here/window.c" -o site.so
cc -std=c11 -O2 -Wall -Werror -shared -fPIC -DBIRD_INTERPRET -I"$include" $(pkg-config --cflags glib-2.0) \
    "$here/window.c" -o interpret.so
if [[ -n ${2:-} ]]; then
    # The independent state reader uses the release's own XXH3 implementation.
    test -f "$2/ext/xxhash.h"
    cc -std=c11 -O2 -Wall -Werror -shared -fPIC -I"$include" -I"$2" $(pkg-config --cflags glib-2.0) \
        "$here/state.c" -o state.so
fi
"${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 -fno-builtin-memcpy -fno-builtin-memmove \
    -fno-builtin-memset "$here/smoke.cpp" -ldl -o smoke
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
BIRD_TRAFFIC=1 "$qemu" -cpu cortex-a53 -plugin "$PWD/traffic.so,out=$dir/traffic.csv" ./smoke a b c d e
"$qemu" -cpu cortex-a53 -plugin "$PWD/flow.so,out=$dir/flow.csv" ./smoke a b c d e f
"$qemu" -cpu cortex-a53 -plugin "$PWD/access.so,out=$dir/access.csv" ./smoke a b c d e f g
diff -u - "$dir/access.csv" <<'EOF'
chunk,mapped,capacity,used,reads,stores,store_bytes,written,tail,scratch_reads,scratch_read_bytes,scratch_stores,scratch_store_bytes
1,0,64,32,0,3,36,32,0,1,4,1,16
2,1,64,17,1,2,20,16,5,0,0,0,0
EOF
echo "Overlapping stores, a read, a hole and five bytes of overhang detected"
entry=$(aarch64-linux-gnu-nm smoke | awk '$3 == "_start" {print $1}')
swap=$(aarch64-linux-gnu-nm smoke | awk '$3 == "testSwap" {print $1}')
for label in testPage testOffset; do
    address=$(aarch64-linux-gnu-nm smoke | awk -v label="$label" '$3 == label {print $1}')
    "$qemu" -cpu cortex-a53 -d plugin -D /dev/null \
        -plugin "$PWD/interpret.so,entry=$entry,swap=$swap,mode=count,interpret=$address,out=$dir/$label.csv" \
        ./smoke a b c d e f g h 2>"$dir/$label.log"
    awk -v page="$label" '$1 == "BIRD_INTERPRET" {
        aligned = page == "testPage"
        if ($2 != ++n || NF != 6 || $3 != aligned || $4 != aligned || $5 != !aligned || $6 != !aligned) exit 1
    } END { if (n != 16) exit 1 }' "$dir/$label.log"
done
echo "Direct, page-only, page-plus-add and other calls matched on 16 pictures"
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
outer=$(aarch64-linux-gnu-nm smoke | awk '$3 == "outerTarget" {print $1}')
inner=$(aarch64-linux-gnu-nm smoke | awk '$3 == "firstRange" {print $1}')
"$qemu" -cpu cortex-a53 -d plugin -D /dev/null \
    -plugin "$PWD/scopes.so,entry=$entry,limit=200000,swap=$swap,run=$outer,xxh3=$inner,out=$dir/scopes.csv" \
    ./smoke test nested call layers
awk -F, '
    NR == 1 { next }
    $1 != int(NR / 2) || $4 != 1 { exit 1 }
    NR % 2 == 0 && ($2 != "xxh3" || $3 != "run" || $5 != ($1 % 2 ? 256 : 384) || $6 != 2 || $7 != 1) { exit 1 }
    NR % 2 == 1 && ($2 != "run" || $3 != "other" || $5 != 0 || $6 != 6 || $7 != 3) { exit 1 }
    END { if (NR != 33) exit 1 }
' "$dir/scopes.csv"
echo "16 nested function counts and sizes matched"
"$qemu" -cpu cortex-a53 -plugin "$PWD/footprint.so,out=$dir/blocks.csv" ./smoke test block trace
"$qemu" -cpu cortex-a53 -plugin "$PWD/footprint.so,area=fixed,out=$dir/fixed.csv" ./smoke
# Avoid importing the QEMU plugin as a Python extension from the build directory.
cd "$dir"
PYTHONPATH="$here/.." python3 -B - "$dir/blocks.csv" <<'PY'
from footprint import counts
from flow import read as read_flow
from traffic import read
from pathlib import Path
import csv
import sys

for args in (False, True):
    for run, visits in zip(counts(Path(sys.argv[1]), args), (1, 15)):
        if run != (10 * visits, 40, 2, 2, visits, (2 if args else 1) * visits, visits, visits):
            raise SystemExit(f"unexpected branch or argument counts {run}")
print("Two code regions and eight instruction forms matched")
with Path(sys.argv[1]).with_name("fixed.csv").open() as f:
    helpers = list(csv.DictReader(f))
for region in ("0", "1"):
    hits = sorted((int(r["offset"]), int(r["count"]), int(r["first"]), int(r["later"]))
                  for r in helpers if r["fixed"] == region)
    if len(helpers) != 6 or len(hits) != 3 or hits != [(hits[0][0] + i * 8, 2, 1, 0) for i in range(3)]:
        raise SystemExit(f"unexpected fixed helper counts {hits}")
print("Both fixed regions included three helpers and excluded the adjacent block")
rows = read(Path(sys.argv[1]).with_name("traffic.csv"))
for i in range(1, 17):
    measured = [r for r in rows if r["picture"] == i]
    if len(measured) != 4 or not all(r["calls"] == 1 and r["site"] != "0" for r in measured):
        raise SystemExit("missing traffic site")
    for r in measured:
        size = r["bytes"] - i
        mask = {256: 1, 16383: 1, 64: 2, 128: 4}[size]
        if not r["mask"] & mask or r["large_calls"] != int(size == 16383):
            raise SystemExit("unexpected traffic")
    if sorted(r["bytes"] - i for r in measured) != [64, 128, 256, 16383]:
        raise SystemExit("incorrect transfer sizes")
print("64 in-frame libc transfers matched, including 16 indirect calls")
for row in read_flow(Path(sys.argv[1]).with_name("flow.csv")):
    expected = dict.fromkeys(row, 0)
    expected.update(picture=row["picture"], insns=24, b=3, checked=2, near=2,
                    t25=2, t25_jump=1, t25_next=1, c16=2, c16_jump=1, c16_next=1,
                    load6=1, load16=1, load17=1, store8=1, store10=2, store11=2)
    if row != expected:
        raise SystemExit(f"unexpected linked paths or GPR traffic {row}")
print("32 checked entries and 128 register words matched")
PY
