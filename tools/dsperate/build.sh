#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# The three DSperate test builds of docs/DSPERATE.md, from pinned source.
# Test binaries only: they never go into SYSTEM.
#
#   tools/dsperate/build.sh [OUTPUT]      needs Docker (Mac or Linux)
#
# OUTPUT defaults to the ignored kernel/work/dsperate. On Ubuntu 24.04 with the
# packages below, `build.sh --here OUTPUT` builds without Docker.
#
#   dsperate-generic          upstream flags and compiler profile, our patch
#   dsperate-a53              the same with -mcpu=cortex-a53
#   dsperate-a53-noprofile    -mcpu=cortex-a53, no profile
set -euo pipefail
commit=6e87946d10732cd6d56b6399bdf4d53029086b42
gcc=13.3.0   # the compiler upstream's profile was made with
recipe=$(cd "$(dirname "$0")" && pwd)

if [[ ${1:-} != --here ]]; then
    out=${1:-$recipe/../../kernel/work/dsperate}
    mkdir -p "$out"
    out=$(cd "$out" && pwd)
    exec docker run --rm --platform linux/arm64 -v "$recipe:/recipe:ro" -v "$out:/out" \
        ubuntu:24.04 bash -euc '
            export DEBIAN_FRONTEND=noninteractive
            apt-get update -qq
            apt-get install -y -qq --no-install-recommends ca-certificates git cmake ninja-build \
                g++ pkg-config libsdl2-dev >/dev/null
            exec bash /recipe/build.sh --here /out'
fi

out=$(cd "${2:?OUTPUT}" && pwd)
found=$(aarch64-linux-gnu-g++ -dumpfullversion)
[[ $found == "$gcc" ]] || { echo "needs GCC $gcc, found $found" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
src=$work/src
git init -q "$src"
git -C "$src" fetch -q --depth 1 https://github.com/beebono/DSperate "$commit"
# A Git commit names its whole content, so this is the check of the source.
[[ $(git -C "$src" rev-parse FETCH_HEAD) == "$commit" ]]
git -C "$src" checkout -q FETCH_HEAD
git -C "$src" apply "$recipe/save-writer.patch"

build() {
    local name=$1; shift
    cmake -S "$src" -B "$work/$name" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_TOOLCHAIN_FILE="$src/cmake/aarch64-linux-gnu.cmake" \
        -DDSPERATE_TESTS=OFF -DDSPERATE_HEADLESS=OFF "$@" >"$work/$name.log" 2>&1
}
finish() {
    ninja -C "$work/$1" >"$work/$1.log" 2>&1 || { tail -30 "$work/$1.log" >&2; exit 1; }
    aarch64-linux-gnu-strip -o "$out/dsperate-$1" "$work/$1/src/frontend/sdl/dsperate"
    rm -rf "${work:?}/$1"
}

build generic -DDSPERATE_PGO=use || { tail -30 "$work/generic.log" >&2; exit 1; }
finish generic

# The profile counts how often source runs, so it holds for another CPU
# setting. Only the recorded flags differ: the first configure stops on that
# and leaves the new fingerprint.
tune=-DDSPERATE_TUNE=-mcpu=cortex-a53
cp -r "$src/pgo/aarch64" "$work/profile"
build a53 $tune -DDSPERATE_PGO=use -DDSPERATE_PGO_DIR="$work/profile" || true
sed -i "s/^fingerprint .*/fingerprint $(cat "$work/a53/pgo-fingerprint")/" "$work/profile/MANIFEST"
build a53 $tune -DDSPERATE_PGO=use -DDSPERATE_PGO_DIR="$work/profile" || { tail -30 "$work/a53.log" >&2; exit 1; }
finish a53

build a53-noprofile $tune || { tail -30 "$work/a53-noprofile.log" >&2; exit 1; }
finish a53-noprofile
(cd "$out" && sha256sum dsperate-generic dsperate-a53 dsperate-a53-noprofile | tee SHA256SUMS)
