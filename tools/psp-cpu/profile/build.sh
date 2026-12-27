#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
include=${1:?usage: profile/build.sh QEMU_INCLUDE_DIR}
qemu=${QEMU:-qemu-aarch64}
# Compile the counting plugin for the host, its smoke test for the target.
cc -std=c11 -O2 -Wall -Werror -shared -fPIC -I"$include" $(pkg-config --cflags glib-2.0) \
    "$here/count.c" -o count.so
"${CXX:-aarch64-linux-gnu-g++}" -mcpu=cortex-a53 -O2 "$here/smoke.cpp" -o smoke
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
