#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# DSperate for birdOS, built like the other programs, after the base (docs/DSPERATE.md).
# Leaves /work/dsperate/root, which console.sh takes in and alpha-parts.py makes a part of its own.
#
# The variables are for trying this script outside the builder: a cross
# compiler, a folder with its packages, and how to run what it makes.
set -euo pipefail
ours=${DSPERATE_OURS:-/dsperate}
recipe=${DSPERATE_RECIPE:-/recipe}
menu=${GAME_MENU:?}
work=${DSPERATE_WORK:-/work/dsperate}
lib=/work/root/target/usr/lib
run=("$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$work/sdl:$lib:$lib/pulseaudio")
sdl=/work/cache/sdl2
toolchain=/work/root/host/share/buildroot/toolchainfile.cmake
strip=aarch64-birdos-linux-gnu-strip
archive=/inputs/providers/dsperate-6e87946d.tar.gz
[[ -z ${DSPERATE_HOST:-} ]] || source "$DSPERATE_HOST"
export PATH=/work/root/host/bin:$PATH

rm -rf "$work"
mkdir -p "$work"/{src,headers,root/usr/bin,root/usr/share/dsperate}
cd "$work"
tar -xf "$archive" -C src --strip-components=1
# Stick codes for about 200 games that come without a licence (no-stick-codes.patch).
rm -r src/src/core/cheat/analog_db
grep -v '^#' "$ours/series" | sed '1i save-writer' | while read -r change; do
    (cd src && git apply --whitespace=nowarn "$ours/$change.patch")
done
# What the volume bar and the menu share with birdOS's other programs.
cp "$ours"/bird_host.[ch] "$recipe"/bird-{menu-plane,plane-find}.h "$menu/game-menu.h" headers/
# Its OpenGL ES part stays in, unused: upstream's build without it doesn't compile.
# Buildroot's toolchain file says -O2 and takes a Release build's own -O3 away,
# and with -O2 most of the speed we measured is gone (docs/DSPERATE.md).
fast="-O3 -DNDEBUG"
if [[ -f /contract/panel.h ]]; then fast+=" -include $recipe/selected-panel.h"; fi
opts=(-G Ninja -DCMAKE_TOOLCHAIN_FILE="$toolchain" -DCMAKE_BUILD_TYPE=Release
    -DCMAKE_C_FLAGS_RELEASE="$fast" -DCMAKE_CXX_FLAGS_RELEASE="$fast"
    -DDSPERATE_VERSION=v4.6.0-birdos -DDSPERATE_BIRDOS="$work/headers" -DDSPERATE_TUNE=-mcpu=cortex-a53
    -DDSPERATE_TESTS=OFF -DDSPERATE_HEADLESS=OFF -DDSPERATE_VULKAN=OFF -DDSPERATE_WAYLAND=OFF)
# Counts from real games, made on a handheld by the same version of the compiler:
# it ignores those of another one. The recorded flags name folders and so differ
# in every build, which upstream's check refuses.
if [[ -n ${DSPERATE_COUNT:-} ]]; then
    # Only the program that makes those counts, with this build's own flags and folder: GCC
    # finds the counts of a file's private functions by the path it was given.
    opts+=(-DDSPERATE_PGO=generate -DDSPERATE_PGO_DIR="$work/profile")
elif [[ -f $ours/profile.tar.xz ]]; then
    mkdir profile
    tar -xf "$ours/profile.tar.xz" -C profile
    opts+=(-DDSPERATE_PGO=use -DDSPERATE_PGO_DIR="$work/profile" -DDSPERATE_PGO_STRICT=ON
        # What no counted game reached is still built for speed, not for size.
        "-DDSPERATE_TUNE=-mcpu=cortex-a53 -fprofile-partial-training")
    cmake -S src -B build "${opts[@]}" >/dev/null 2>&1 || true
    sed -i "s/^fingerprint .*/fingerprint $(cat build/pgo-fingerprint)/" profile/MANIFEST
fi
cmake -S src -B build "${opts[@]}" -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
python3 -B "$recipe/opt-check.py" build 3 --last
ninja -C build -j"${JOBS:-3}" >build.log 2>&1 || { tail -30 build.log >&2; exit 1; }
[[ -z ${DSPERATE_COUNT:-} ]] || exit 0
if [[ -d profile ]]; then
    # The counts belong to these files, and at most a few functions differ from what was counted.
    if grep -q 'gpu3d.*profile count data file not found' build.log; then echo 'the counts have no gpu3d' >&2; exit 1; fi
    refused=$({ grep -o "control flow of function '[^']*'" build.log || true; } | sort -u | wc -l)
    echo "functions that refuse their counts: $refused"
    [[ $refused -le 20 ]]
fi
install -m755 build/src/frontend/sdl/dsperate root/usr/bin/
"$strip" --strip-unneeded root/usr/bin/dsperate
install -m644 "$ours/birdos.ini" root/usr/share/dsperate/

# SYSTEM's SDL has no driver without a screen, so the check below gets the same
# version with only that one. It is in no build.
mkdir sdl-src
tar -xf "$sdl/SDL2-$(pkg-config --modversion sdl2).tar.gz" -C sdl-src --strip-components=1
off=()
for part in X11 WAYLAND KMSDRM OPENGL OPENGLES VULKAN ALSA PULSEAUDIO PIPEWIRE JACK SNDIO OSS DBUS IBUS LIBSAMPLERATE HIDAPI; do
    off+=("-DSDL_$part=OFF")
done
{ cmake -S sdl-src -B sdl-build -G Ninja -DCMAKE_TOOLCHAIN_FILE="$toolchain" -DCMAKE_BUILD_TYPE=Release \
    -DSDL_UNIX_CONSOLE_BUILD=ON -DSDL_STATIC=OFF -DSDL_TEST=OFF "${off[@]}" &&
    ninja -C sdl-build -j"${JOBS:-3}"; } >sdl.log 2>&1 || { tail -30 sdl.log >&2; exit 1; }
install -Dm755 sdl-build/libSDL2-2.0.so.0 sdl/libSDL2-2.0.so.0

# It has to start with the rest of what SYSTEM has, play, and keep a place and a
# save: a test cartridge writes its save, and the second start goes on from the place.
mkdir -p home/.config saves states
gzip -dc "$ours/save-test.nds.gz" >game.nds
sed 's/^sink = kms/sink = surface/' "$ours/birdos.ini" >check.ini
for turn in 1 2; do
    HOME=$work/home SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy DS_VERBOSE=1 timeout 100 "${run[@]}" \
        root/usr/bin/dsperate --defaults check.ini --default user.language=1 \
        --saves "$work/saves" --states "$work/states" --frames 300 game.nds >check.log 2>&1 ||
        { tail -20 check.log >&2; exit 1; }
    test -s saves/game.dsv
    test -n "$(find states -type f -size +100k)"
done
grep -q '^state: autoloaded ' check.log
rm -rf home saves states game.nds build src profile sdl sdl-src sdl-build
(cd root && find . -type f -print0 | sort -z | xargs -0 sha256sum) >manifest.sha256
cat manifest.sha256
