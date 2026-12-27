#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Select only spicyjpeg's original silent example 08 and its support library.
set -euo pipefail
export LC_ALL=C LANG=C TZ=UTC
here=$(cd -- "$(dirname -- "$0")" && pwd)
repo=$(cd -- "$here/../../../.." && pwd)
work=$(realpath -m -- "${1:?usage: bash ps1/build.sh OUTSIDE_REPO_DIR}")
case "$work" in "$repo"|"$repo"/*) echo "output must be outside checkout" >&2; exit 2;; esac
source_ref=8acb8d09e98b216e9a2e8d78d390f5c2da16b9a9
cache="$work/cache"
mkdir -p "$cache/source" "$cache/debs"
fetch() { python3 -B "$here/../fetch-verified.py" "$@"; }
while read -r sha part; do
    path=${part#./}
    fetch "https://raw.githubusercontent.com/spicyjpeg/ps1-bare-metal/$source_ref/$path" "$cache/source/$path" "$sha"
done < "$here/source.sha256"
while IFS=$'\t' read -r sha path; do
    fetch "https://deb.debian.org/debian/$path" "$cache/debs/${path##*/}" "$sha"
done < "$here/toolchain.tsv"
# Exact signed Trixie cross packages; no native install or root.
tool="$work/toolchain"
test ! -e "$tool" || { echo "toolchain output already exists; choose a clean work directory" >&2; exit 2; }
mkdir -p "$tool"
while IFS=$'\t' read -r _sha path; do
    dpkg-deb -x "$cache/debs/${path##*/}" "$tool"
done < "$here/toolchain.tsv"
export PATH="$tool/usr/bin:$PATH"
export LD_LIBRARY_PATH="$tool/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cc="$tool/usr/bin/mipsel-linux-gnu-gcc-14"
cxx="$tool/usr/bin/mipsel-linux-gnu-g++-14"
ar="$tool/usr/bin/mipsel-linux-gnu-ar"
"$cc" --version | head -1
# Keep the author's actual source files, linker script, static support library
# inventory and ELF-to-PS-EXE conversion. The command line expresses only
# example08's release configuration; no unrelated targets/assets are fetched.
flags=(-g -O3 -DNDEBUG -Wall -Wa,--strip-local-absolute -ffreestanding
       -fno-builtin -fno-pic -fno-pie -nostdlib -fdata-sections -ffunction-sections
       -fsigned-char -fno-strict-overflow -march=r3000 -mabi=32 -mfp32
       -mno-mt -mno-llsc -mno-abicalls -mgpopt -mno-extern-sdata -G8
       -mno-check-zero-division -Isrc -Isrc/libc)
lib=(src/libc/clz.s src/libc/crt0.c src/libc/cxxsupport.cpp src/libc/malloc.c
     src/libc/setjmp.s src/libc/stdio.c src/libc/string.c src/libc/string.s
     src/ps1/kernel.s src/vendor/arith64.c src/vendor/printf.c)
app=(src/common/gpu.c src/common/trig.c src/08_spinningCube/main.c)
build() (
    dir="$work/build-$1"
    test ! -e "$dir"
    mkdir -p "$dir"
    cp -a "$cache/source/." "$dir/"
    cd "$dir"
    (sha256sum -c "$here/source.sha256" >/dev/null)
    mkdir obj
    objs=()
    for f in "${lib[@]}" "${app[@]}"; do
        obj="obj/${f//\//_}.o"
        extra=()
        compiler="$cc"
        case "$f" in
            *.c) extra=(-std=gnu17);;
            *.cpp) compiler="$cxx"; extra=(-std=gnu++20 -fno-exceptions -fno-rtti -fno-unwind-tables
                    -fno-threadsafe-statics -fno-use-cxa-atexit);;
        esac
        "$compiler" "${flags[@]}" "${extra[@]}" -c "$f" -o "$obj"
        objs+=("$obj")
    done
    "$ar" rcs libsupport.a "${objs[@]:0:${#lib[@]}}"
    "$cc" -march=r3000 -mabi=32 -mfp32 -mno-abicalls -G8 -no-pie -static -nostdlib \
        -Wl,-gc-sections -Tcmake/executable.ld "${objs[@]:${#lib[@]}}" libsupport.a -lgcc -o example08_spinningCube.elf
    python3 -B tools/convertExecutable.py example08_spinningCube.elf example08_spinningCube.psexe
    sha256sum -c "$here/output.sha256"
    sha256sum example08_spinningCube.psexe
)
build 1
build 2
cmp "$work/build-1/example08_spinningCube.psexe" "$work/build-2/example08_spinningCube.psexe"
sha256sum "$work"/build-{1,2}/example08_spinningCube.psexe
# PCSX ReARMed's standard executable suffix is .exe. The alias is byte-exact.
ln "$work/build-1/example08_spinningCube.psexe" "$work/spinningCube.exe"
cmp "$work/spinningCube.exe" "$work/build-2/example08_spinningCube.psexe"
