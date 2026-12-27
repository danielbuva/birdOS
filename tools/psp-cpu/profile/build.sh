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
awk -F, '$5=="draw" {draw+=$6} $5=="state" {state+=$6}
    END {print "outer:", draw, "inner:", state; exit !(draw==4 && state==3)}' "$dir/counts.csv"
