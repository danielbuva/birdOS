#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Only the Game Boy Advance core, on x86-64 or AArch64 Linux. build.sh needs AArch64 because five
# cores run their training. mGBA has none, so a cross compiler gives the same kind of library.
# gba-build.sh MGBA_TGZ RECIPE NEW_OUTPUT
# LIGHT_CHANGES names the switches, as in build.sh. CROSS=none builds for this computer.
set -euo pipefail
[[ $# -eq 3 ]] || { echo 'Need MGBA_TGZ RECIPE NEW_OUTPUT' >&2; exit 2; }
archive=$(realpath "$1")
recipe=$(realpath "$2")
mkdir "$3"
work=$(realpath "$3")
source "$recipe/cores.sh"
available=$(awk '$1 == "light" && $2 ~ /^mgba-/ {print $2}' "$recipe/cores.sh" | xargs)
light_changes=${LIGHT_CHANGES-}
if [[ $light_changes == all ]]; then light_changes=$available; fi
for change in $light_changes; do
    [[ " $available " == *" $change "* ]] || { echo "Unknown GBA change $change" >&2; exit 2; }
done
printf '%s\n' "$light_changes" >"$work/changes"
mkdir -p "$work/inputs/core" "$work/src-mgba"
ln -s "$archive" "$work/inputs/core/mgba.tgz"
unset MAKEFLAGS MFLAGS MAKEOVERRIDES LDFLAGS CPPFLAGS CFLAGS CXXFLAGS
export GIT_CEILING_DIRECTORIES="$work" SOURCE_DATE_EPOCH=1794939800 LC_ALL=C TZ=UTC
cd "$work/src-mgba"
cores_prepare_source "$work/inputs" "$recipe" "$work" mgba aarch64 >"$work/prepare.log"
cross=${CROSS-aarch64-linux-gnu-}
fast="-Ofast -flto=auto -frename-registers -ftree-vectorize -fomit-frame-pointer -fno-ident -ffast-math -fstack-protector-strong"
link=
args=()
if [[ $cross == none ]]; then
    args+=(-DCMAKE_C_COMPILER=gcc -DCMAKE_CXX_COMPILER=g++)
else
    fast="$fast -march=armv8-a+crc+fp+simd -mcpu=cortex-a53"
    link="-Wl,-z,pack-relative-relocs -Wl,-Ttext-segment=0x1000000000"
    args+=(-DCMAKE_C_COMPILER="${cross}gcc-14" -DCMAKE_CXX_COMPILER="${cross}g++-14"
           -DCMAKE_AR="$(command -v "${cross}gcc-ar-14")" -DCMAKE_RANLIB="$(command -v "${cross}gcc-ranlib-14")"
           -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64)
fi
cmake -S . -B build -DLIBMGBA_ONLY=ON -DBUILD_LIBRETRO=ON -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_FLAGS_RELEASE=-DNDEBUG -DCMAKE_CXX_FLAGS_RELEASE=-DNDEBUG -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
    "${args[@]}" "-DCMAKE_C_FLAGS=$fast ${GBA_FLAGS-}" "-DCMAKE_SHARED_LINKER_FLAGS=$fast $link ${GBA_FLAGS-}" >"$work/cmake.log" 2>&1
python3 -B "$recipe/opt-check.py" build 3
cmake --build build --target mgba_libretro -j "$(nproc)" >"$work/make.log" 2>&1 || { tail -30 "$work/make.log" >&2; exit 1; }
cp "$(find build -name mgba_libretro.so)" "$work/mgba_libretro.so"
sha256sum "$work/mgba_libretro.so"
