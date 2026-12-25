#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# The DSperate test builds of docs/DSPERATE.md, from pinned source.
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
#   dsperate-stages           a53-noprofile without SDL, for DS_PROFILE's time per stage
#   dsperate-fast             a53-noprofile with our speed patches (docs/DSPERATE.md)
#   dsperate-fast-stages      dsperate-fast without SDL, for the same
#   libSDL2-2.0.so.0          SDL with only its dummy drivers, for ds-bench.sh:
#                             the system's SDL has no screenless driver
set -euo pipefail
commit=6e87946d10732cd6d56b6399bdf4d53029086b42
sdl=8236e01a9f758d15927624925c6043f84d8a261f   # release-2.30.12, the version on the units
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
# A Git commit names its whole content, so this is the check of the source.
fetch() {
    git init -q "$1"
    git -C "$1" fetch -q --depth 1 "$2" "$3"
    [[ $(git -C "$1" rev-parse FETCH_HEAD) == "$3" ]]
    git -C "$1" checkout -q FETCH_HEAD
}
fetch "$src" https://github.com/beebono/DSperate "$commit"
fetch "$work/sdl" https://github.com/libsdl-org/SDL "$sdl"
git -C "$src" apply "$recipe/save-writer.patch"

build() {
    local name=$1; shift
    cmake -S "$src" -B "$work/$name" -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_TOOLCHAIN_FILE="$src/cmake/aarch64-linux-gnu.cmake" \
        -DDSPERATE_TESTS=OFF -DDSPERATE_HEADLESS=OFF "$@" >"$work/$name.log" 2>&1
}
finish() {
    ninja -C "$work/$1" >"$work/$1.log" 2>&1 || { tail -30 "$work/$1.log" >&2; exit 1; }
    aarch64-linux-gnu-strip -o "$out/dsperate-$1" "$work/$1/src/frontend/${2:-sdl/dsperate}"
    rm -rf "${work:?}/$1"
}

off=()
for part in X11 WAYLAND KMSDRM OPENGL OPENGLES VULKAN ALSA PULSEAUDIO PIPEWIRE JACK SNDIO OSS DBUS IBUS LIBSAMPLERATE HIDAPI; do
    off+=("-DSDL_$part=OFF")
done
{ cmake -S "$work/sdl" -B "$work/sdl/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_TOOLCHAIN_FILE="$src/cmake/aarch64-linux-gnu.cmake" -DSDL_UNIX_CONSOLE_BUILD=ON \
    -DSDL_STATIC=OFF -DSDL_TEST=OFF "${off[@]}" && ninja -C "$work/sdl/build"; } >"$work/sdl.log" 2>&1 ||
    { tail -30 "$work/sdl.log" >&2; exit 1; }
aarch64-linux-gnu-strip -o "$out/libSDL2-2.0.so.0" "$work/sdl/build/libSDL2-2.0.so.0"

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

# Our speed patches come last, so every build above is upstream's code.
stages() { build "$1" $tune -DDSPERATE_HEADLESS=ON -DDSPERATE_SDL=OFF || { tail -30 "$work/$1.log" >&2; exit 1; }; }
stages stages
finish stages headless/dsperate-headless

for change in short-memory calls-and-constants headless-layout geometry-thread sound-blocks background-rows polygon-lines press-to-picture panel-pace line-layers frame-end crossed-edges spans span-setup geometry-late io-short sound-runs start-fast status-early save-shared birdos; do git -C "$src" apply "$recipe/$change.patch"; done
build fast $tune || { tail -30 "$work/fast.log" >&2; exit 1; }
finish fast
stages fast-stages
finish fast-stages headless/dsperate-headless
(cd "$out" && sha256sum dsperate-{generic,a53,a53-noprofile,fast,stages,fast-stages} libSDL2-2.0.so.0 | tee SHA256SUMS)
