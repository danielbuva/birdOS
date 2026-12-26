#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Six cores only, on AArch64 Linux. Keep the pin, patch order, training and symbols.
# build.sh INPUTS RECIPE NEW_OUTPUT [CORE ...]
set -euo pipefail
[[ $# -ge 3 && $(uname -s) == Linux && $(uname -m) == aarch64 ]] || {
    echo 'Need INPUTS RECIPE NEW_OUTPUT on AArch64 Linux' >&2
    exit 2
}
inputs=$(realpath "$1")
recipe=$(realpath "$2")
here=$(cd "$(dirname "$0")" && pwd)
mkdir "$3"
work=$(realpath "$3")
shift 3
if ! (($#)); then set -- gambatte genesis_plus_gx beetle_pce_fast mgba snes9x nestopia; fi
for name in "$@"; do
    case "$name" in
        gambatte|genesis_plus_gx|beetle_pce_fast|mgba|snes9x|nestopia) ;;
        *) echo "Unknown core $name" >&2; exit 2 ;;
    esac
done
source "$recipe/cores.sh"
# Only this lab can override the recipe without editing it. Older recipes
# have no switches and still build with an empty selection.
available=$(awk '$1 == "light" {print $2}' "$recipe/cores.sh" | xargs)
light_changes=${LIGHT_CHANGES-${light_changes-}}
if [[ $light_changes == all ]]; then
    [[ -n $available ]] || { echo 'This recipe has no light switches' >&2; exit 2; }
    light_changes=$available
fi
[[ $light_changes != *[!a-z0-9\ -]* ]] || { echo 'Use spaces between switch names' >&2; exit 2; }
for change in $light_changes; do
    [[ " $available " == *" $change "* ]] || { echo "Unknown light change $change" >&2; exit 2; }
done
printf '%s\n' "$light_changes" >"$work/changes"
cd "$work"
unset MAKEFLAGS MFLAGS MAKEOVERRIDES LDFLAGS CPPFLAGS
export GIT_CEILING_DIRECTORIES="$work" SOURCE_DATE_EPOCH=1794939800 LC_ALL=C TZ=UTC
export CC=gcc CXX=g++ AR=ar RANLIB=ranlib
export CFLAGS="-mcpu=cortex-a53 -O2 -fstack-protector-strong" CXXFLAGS="-mcpu=cortex-a53 -O2 -fstack-protector-strong"
# As in test-core-training.sh, reuse the real training gate without running the system build.
sed -n '/^train() {$/,/^}$/p' "$recipe/cores.sh" >train.sh
source ./train.sh
loader=(env)
for name in patches.tgz source.tgz; do
    hash=$(awk -v name="$name" '$2 == name {print $1}' "$recipe/sources")
    echo "$hash  $inputs/$name" | sha256sum -c -
done
cores_vendor_inputs "$inputs"
tar -xf "$inputs/source.tgz" --strip-components=3 --wildcards '*/libretro-common/include/libretro.h'
"$CC" -O2 -I. "$here/../core-observe.c" -ldl -o observe
python3 -B "$here/../frame_roms.py" games
build() {
    make -j2 CC="$CC${1:+ $1}" CXX="$CXX${1:+ $1}" AR="$AR" RANLIB="$RANLIB" "${args[@]}"
    so=$(find . -name "$output.so" -type f)
    test -f "$so"
}
one() (
    core=$1
    mkdir "$work/src-$core"
    cd "$work/src-$core"
    cores_prepare_source "$inputs" "$recipe" "$work" "$core" aarch64
    cores_build_source_edits "$core"
    output=${core}_libretro
    if [[ $core == mgba || $core == genesis_plus_gx ]]; then
        export LDFLAGS="-Wl,-z,pack-relative-relocs -Wl,-Ttext-segment=0x1000000000"
    fi
    case "$core" in
        gambatte) args=(-f Makefile.libretro platform=unix "GIT_VERSION=\" ${sha:0:10}\""); train Frame.gb ;;
        genesis_plus_gx) args=(-f Makefile.libretro); train Frame.md Frame.sms ;;
        beetle_pce_fast)
            output=mednafen_pce_fast_libretro
            args=("GIT_VERSION=\" ${sha:0:7}\""); train Frame.pce ;;
        nestopia) args=(-C libretro); train Frame.nes ;;
        snes9x) args=(-C libretro); train Frame.sfc ;;
        mgba)
            fast="-Ofast -march=armv8-a+crc+fp+simd -mcpu=cortex-a53 -flto -frename-registers -ftree-vectorize -fomit-frame-pointer -fno-ident -ffast-math -fstack-protector-strong"
            cmake -S . -B build -DLIBMGBA_ONLY=ON -DBUILD_LIBRETRO=ON -DCMAKE_BUILD_TYPE=Release \
                -DCMAKE_C_FLAGS_RELEASE=-DNDEBUG -DCMAKE_CXX_FLAGS_RELEASE=-DNDEBUG \
                -DCMAKE_EXPORT_COMPILE_COMMANDS=ON "-DCMAKE_C_FLAGS=$fast" "-DCMAKE_SHARED_LINKER_FLAGS=$fast $LDFLAGS"
            python3 -B "$recipe/opt-check.py" build 3
            args=(-C build mgba_libretro)
            build ;;
        *) exit 2 ;;
    esac
    cp "$so" "$work/${core}_libretro.so"
)
for name in "$@"; do
    echo "Building $name (log in $work/$name.log)"
    one "$name" >"$name.log" 2>&1
    sha256sum "${name}_libretro.so"
done
