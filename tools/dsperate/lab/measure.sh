#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Run from a scratch directory on the target. Keep both orders and all hashes.
set -eu
if [ "$#" -ne 3 ]; then
    echo "usage: sh measure.sh BEFORE AFTER NEW_RESULTS_DIRECTORY" >&2
    exit 2
fi
before=$1 after=$2 dest=$3
test -x "$before" && test -x "$after" || { echo "Need both executables" >&2; exit 2; }
export LC_ALL=C
if env | grep -q '^DS_'; then
    echo "Unset DS_ overrides before measuring" >&2
    exit 2
fi
frames=${PICTURES:-3600}
warm=${WARMUP:-24}
case "$frames:$warm" in
    *[!0-9:]*|*:*:*|0*:*|*:0?*) echo "Use decimal picture counts" >&2; exit 2 ;;
esac
[ "$frames" -gt 0 ] && [ "$frames" -le 1000000 ] && [ "$warm" -le $((1000000 - frames)) ] || exit 2
total=$((frames + warm))
mkdir "$dest"
run() {
    log=$dest/$shape.$workers.$1
    echo "$log" >&2
    "$2" "$total" "$shape" "$workers" "$warm" >"$log" 2>"$log.time" || {
        cat "$log.time" >&2
        exit 1
    }
    test "$(wc -l <"$log")" -eq "$total"
    grep -Fxq "$shape  workers $workers  pictures $frames  warmup $warm" "$log.time"
    if [ "$log" != "$reference" ]; then cmp "$reference" "$log"; fi
}
for shape in short long mixed-short mixed-long; do
    reference=$dest/$shape.3.before1
    for workers in 3 0; do
        run before1 "$before"
        run after1 "$after"
        run after2 "$after"
        run before2 "$before"
        # Report each pair separately. A different elapsed tail can matter
        # even when the CPU time summed over the pool falls.
        for pair in 1 2; do
            awk -v key="$shape $workers $pair" '
            $1=="process" && $3=="mean" { cpu[++n]=$4 }
            $1=="elapsed" && $7=="p95" && $9=="p99" { p95[++m]=$8; p99[m]=$10 }
            END {
                if (n!=2 || m!=2 || cpu[1]<=0 || cpu[2]<=0) exit 1
                printf "%s  core ms/s %.2f -> %.2f (%+.2f%%)  elapsed us p95 %.2f -> %.2f  p99 %.2f -> %.2f\n",
                    key, cpu[1]*0.06, cpu[2]*0.06, 100*(cpu[2]/cpu[1]-1),
                    p95[1], p95[2], p99[1], p99[2]
            }' "$dest/$shape.$workers.before$pair.time" "$dest/$shape.$workers.after$pair.time"
        done
    done
done
