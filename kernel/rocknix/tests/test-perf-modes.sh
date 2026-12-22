#!/bin/bash
# Host test for the performance modes in tools/system/bird-perf.h: bin
# detection from the offered CPU steps, the balanced default writing
# nothing, the GPU hold, saver's deferred CPU cap, and restore from the
# record after a game, a dead owner or a damaged record. Fake sysfs only.
set -euo pipefail
here=$(cd "$(dirname "$0")/../../.." && pwd)
CC=${CC:-cc}
command -v "$CC" >/dev/null || { echo "SKIP: no $CC"; exit 77; }
tmp=$(mktemp -d "${TMPDIR:-/tmp}/bird-perf.XXXXXX")
trap 'chmod -R u+w "$tmp" 2>/dev/null; rm -rf "$tmp"' EXIT
root=$tmp/root
mkdir -p "$root/sys/devices/system/cpu/cpufreq/policy0" \
    "$root/sys/devices/platform/soc/1800000.gpu/devfreq/1800000.gpu" \
    "$root/storage/bird-data/Bird/state" "$root/run/bird"
"$CC" -std=gnu11 -O1 -Wall -Wextra -Werror -DBIRD_PERF_ROOT="\"$root\"" \
    -DBIRD_RUN="\"$root/run/bird\"" -I "$here/tools/system" \
    -o "$tmp/perf" "$here/kernel/rocknix/tests/perf-modes-host.c"
"$tmp/perf"
