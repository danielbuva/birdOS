#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Salsa64's original vitest: plain CPU/VI animation, no special RSP marker.
set -euo pipefail
export LC_ALL=C LANG=C TZ=UTC
here=$(cd -- "$(dirname -- "$0")" && pwd)
repo=$(cd -- "$here/../../../.." && pwd)
work=$(realpath -m -- "${1:?usage: bash n64/build.sh OUTSIDE_REPO_DIR [--elf-only|--package-only]}")
case "$work" in "$repo"|"$repo"/*) echo "output must be outside checkout" >&2; exit 2;; esac
mode=${2:-}
case "$mode" in ""|--elf-only|--package-only) ;; *) exit 2;; esac
source_ref=69b4d844df702a9f138bd8fe5689eda4f607e8b0
cache="$work/cache"
mkdir -p "$cache/source" "$cache/debs"
fetch() { python3 -B "$here/../fetch-verified.py" "$@"; }
while read -r sha part; do
    path=${part#./}
    fetch "https://raw.githubusercontent.com/ricowp81/Salsa64/$source_ref/$path" "$cache/source/$path" "$sha"
done < "$here/source.sha256"
while IFS=$'\t' read -r sha path; do
    fetch "https://deb.debian.org/debian/$path" "$cache/debs/${path##*/}" "$sha"
done < "$here/toolchain.tsv"
if [[ $mode != --package-only ]]; then
tool="$work/toolchain"
test ! -e "$tool" || { echo "choose a fresh output directory" >&2; exit 2; }
mkdir -p "$tool"
while IFS=$'\t' read -r _sha path; do
    dpkg-deb -x "$cache/debs/${path##*/}" "$tool"
done < "$here/toolchain.tsv"
export LD_LIBRARY_PATH="$tool/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cc="$tool/usr/lib/llvm-19/bin/clang"
ld="$tool/usr/lib/llvm-19/bin/ld.lld"
"$cc" --version | head -1
"$ld" --version
# Clang 14 is the author's compiler. Use the pinned rootless Clang 19
# command-line override without changing a source file or Makefile flag.
build() (
    dir="$work/build-$1"
    test ! -e "$dir"
    mkdir -p "$dir"
    while read -r _sha part; do
        path=${part#./}
        mkdir -p "$dir/$(dirname "$path")"
        cp -- "$cache/source/$path" "$dir/$path"
    done < "$here/source.sha256"
    cd "$dir"
    sha256sum -c "$here/source.sha256" >/dev/null
    cd tests/roms/src/vitest
    make CC="$cc" LD="$ld"
    sha256sum build/salsa64-vitest.elf
)
build 1
build 2
fi
a="$work/build-1/tests/roms/src/vitest/build"
b="$work/build-2/tests/roms/src/vitest/build"
cmp "$a/salsa64-vitest.elf" "$b/salsa64-vitest.elf"
for d in "$a" "$b"; do (cd "$d" && sha256sum -c "$here/elf.sha256"); done
if [[ $mode = --elf-only ]]; then
    printf '%s\n' 'ELF only; no cartridge, runtime or workload qualification.'
    exit 0
fi
# Author's versioned packaging tool and installer. The Rust toolchain
# verifies the components; --locked validates the published crate graph.
export RUSTUP_HOME="$work/rust/rustup" CARGO_HOME="$work/rust/cargo"
rustup="$cache/rustup-init"
fetch https://static.rust-lang.org/rustup/archive/1.29.1/x86_64-unknown-linux-gnu/rustup-init "$rustup" dda7234360b7f578ca8b0ddcb80145646fa61a67c1720a5abc7051b35c9fcb71
chmod u+x "$rustup"
packer="$work/rust/nust/bin/nust64"
if [[ $mode = --package-only ]]; then
    # Resume only a previously prepared, exactly verified local packer.
    printf '%s  %s\n' 2aafdb5221b4614f4f4f311c4290f36dffb6c892ad9d7754f39b9a1ee7bb6e78 "$packer" | sha256sum -c -
else
    timeout 300s "$rustup" -y --no-modify-path --profile minimal --default-toolchain 1.90.0
    timeout 300s "$CARGO_HOME/bin/cargo" +1.90.0 install --root "$work/rust/nust" nust64 --version 0.4.1 --locked
fi
"$CARGO_HOME/bin/rustc" +1.90.0 --version
"$packer" --version
mapfile -t crates < <(find "$CARGO_HOME/registry/cache" -name 'nust64-0.4.1.crate' -type f)
mapfile -t locks < <(find "$CARGO_HOME/registry/src" -path '*/nust64-0.4.1/Cargo.lock' -type f)
test "${#crates[@]}" = 1 && test "${#locks[@]}" = 1
printf '%s  %s\n' 2c3a625f3bff9c51862221d1957de32e5eb15d6bf1793a8f8f51c0cd9c53ae6e "${crates[0]}" | sha256sum -c -
printf '%s  %s\n' 7ba45326834405d5cd8f5eccee2a65544d8a2b6a84ea6314b3b9bc3836402ec4 "${locks[0]}" | sha256sum -c -
mapfile -t ipls < <(find "$CARGO_HOME/registry/src" -path '*/nust64-0.4.1/src/ipl3/ipl3_prod.z64' -type f)
test "${#ipls[@]}" = 1
# Check the exact open libdragon r7 release IPL3 ID in the author's
# Dockerfile. Do not use a different IPL3 or an external boot firmware.
printf '%s  %s\n' 7f014ed41cc53bb1a5e44f211f8c3dec "${ipls[0]}" | md5sum -c -
printf '%s  %s\n' 2d7a1bbabeb9d3a987de3d9d297a5ce7b4b6417f611373e322eb735b4bb4b789 "${ipls[0]}" | sha256sum -c -
for d in "$a" "$b"; do
    (cd "$d/.." && "$packer" -n "SALSA64 VITEST" --elf build/salsa64-vitest.elf)
    (cd "$d" && sha256sum -c "$here/output.sha256")
    python3 -B - "$d/salsa64-vitest.z64" "${ipls[0]}" <<'PYROM'
from pathlib import Path
import sys
rom, ipl = (Path(p).read_bytes() for p in sys.argv[1:])
if rom[64:len(ipl)] != ipl[64:]:
    raise SystemExit("ROM does not contain expected open IPL3")
PYROM
    sha256sum "$d/salsa64-vitest.z64"
done
cmp "$a/salsa64-vitest.z64" "$b/salsa64-vitest.z64"
