#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# build.sh OUT [FOLDER]   apitrace 12.0 with apitrace.patch and swaps.so for the handheld, into OUT. FOLDER is where play.sh will lie on the unit.
# Needs cmake, ninja and aarch64-linux-gnu-gcc-14 and g++-14, the EGL and GLES headers, and the network for the source.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd) out=$(realpath -m "$1") lab=${2:-/run/bird-lab/games23} work=$(mktemp -d); trap 'rm -rf "$work"' EXIT; mkdir -p "$out"; cross=aarch64-linux-gnu
git clone -q --depth 1 --branch 12.0 --recurse-submodules --shallow-submodules https://github.com/apitrace/apitrace.git "$work/a"
patch -d "$work/a" -p1 -s <"$here/apitrace.patch"
# egltrace.so lies over the real libGLESv2 on the unit, so it has to bring that along under a path of its own.
echo 'int real_gles_is_here;' >"$work/real.c"; $cross-gcc-14 -shared -fPIC "$work/real.c" -Wl,-soname,"$lab/real-gles.so" -o "$work/real.so"
cat >"$work/cross.cmake" <<C
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR aarch64)
set(CMAKE_C_COMPILER $cross-gcc-14)
set(CMAKE_CXX_COMPILER $cross-g++-14)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE NEVER)
C
# The host's own libraries are of another processor: let none be found.
PKG_CONFIG_LIBDIR=/nonexistent PKG_CONFIG_PATH= cmake -G Ninja -S "$work/a" -B "$work/b" -DCMAKE_TOOLCHAIN_FILE="$work/cross.cmake" -DCMAKE_BUILD_TYPE=Release -DENABLE_GUI=OFF -DENABLE_WAFFLE=OFF -DENABLE_TESTS=OFF -DBUILD_TESTING=OFF \
    -DENABLE_STATIC_SNAPPY=ON -DREAL_GLES="$work/real.so" "-DCMAKE_CXX_FLAGS_RELEASE=-O2 -DTRACE_TO='\"$lab/trace-to\"'" >/dev/null
ninja -C "$work/b" apitrace eglretrace egltrace >"$work/log" || { grep -E -A5 "FAILED|error" "$work/log" | head -20; exit 1; }
for f in apitrace eglretrace wrappers/egltrace.so; do $cross-strip -o "$out/${f##*/}" "$work/b/$f"; done
$cross-gcc-14 -O2 -shared -fPIC -Wl,-soname,libEGL.so.1 "$here/swaps.c" -ldl -o "$out/swaps.so"; ls -l "$out"
