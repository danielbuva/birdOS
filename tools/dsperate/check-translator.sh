#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Tests of DSperate's translator with asserts and bounds checks inside it, under qemu
# (Ubuntu 24.04: g++-aarch64-linux-gnu cmake ninja-build qemu-user, or natively on arm64).
#
#   tools/dsperate/check-translator.sh SOURCE [COUNT]
#
# SOURCE is a DSperate checkout with our patches. Random programs run translated and in
# the exact interpreter; registers, flags, memory and time must agree. A plain build
# misses a write past a fixed list, which is what crashed on a handheld on 2026-12-25.
set -euo pipefail
src=$(cd "${1:?SOURCE}" && pwd); count=${2:-300}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cmake -S "$src" -B "$work/b" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_TOOLCHAIN_FILE="$src/cmake/aarch64-linux-gnu.cmake" \
    -DDSPERATE_TUNE=-mcpu=cortex-a53 -DDSPERATE_TESTS=ON -DDSPERATE_HEADLESS=OFF -DDSPERATE_SDL=OFF >"$work/log"
ninja -C "$work/b" tests/test_jit >>"$work/log" || { tail -20 "$work/log" >&2; exit 1; }
# The translator again, with the build's own settings but the checks on.
defs=$(ninja -C "$work/b" -t commands src/core/CMakeFiles/dsperate_core.dir/cpu/jit/runtime.cpp.o | tail -1 | grep -o ' -D[A-Z_]*=[0-9]' | grep -v FORTIFY)
for f in a64/translate a64/stubs runtime; do
    aarch64-linux-gnu-g++ -std=c++20 -O1 -g -mcpu=cortex-a53 -D_GLIBCXX_ASSERTIONS -fsanitize=undefined \
        -fno-sanitize=vptr,alignment -fno-sanitize-recover=all $defs -I"$src/src" -I"$src/src/core/cpu/jit/a64" \
        -c "$src/src/core/cpu/jit/$f.cpp" -o "$work/$(basename $f).o" &
done
wait
aarch64-linux-gnu-g++ -O1 "$work/b/tests/CMakeFiles/test_jit.dir/jit_test.cpp.o" "$work"/*.o \
    "$work/b/src/core/libdsperate_core.a" -flto=2 -fsanitize=undefined -lpthread -ldl -o "$work/test" 2>>"$work/log"
run=(); [[ $(uname -m) == aarch64 ]] || run=(qemu-aarch64 -L /usr/aarch64-linux-gnu)
# 1 Thumb, 2 ARM7, 4 wide memory forms, 8 call trees, 16 long programs.
fail=0; pids=()
for set in 0 1 2 3 4 6 8 10 16 17 20 22; do
    ("${run[@]}" "$work/test" "$count" $((set * 1000 + 1)) $set >"$work/$set" 2>&1 || { echo "set $set FAILED"; tail -5 "$work/$set"; exit 1; }) & pids+=($!)
    [ $((${#pids[@]} % $(nproc))) != 0 ] || for p in "${pids[@]}"; do wait "$p" || fail=1; done
done
for p in "${pids[@]}"; do wait "$p" || fail=1; done
[ $fail = 0 ] && echo "translator: ok, 12 sets of $count programs"
exit $fail
