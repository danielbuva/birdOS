#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# DSperate for birdOS, built like the other programs, after the base (docs/DSPERATE.md).
# Leaves /work/dsperate/root, which console.sh takes in only with dsperate=1.
#
# The variables are for trying this script outside the builder: a cross
# compiler, a folder with its packages, and how to run what it makes.
set -euo pipefail
ours=${DSPERATE_OURS:-/dsperate}
recipe=${DSPERATE_RECIPE:-/recipe}
menu=${GAME_MENU:?}
work=${DSPERATE_WORK:-/work/dsperate}
lib=/work/root/target/usr/lib
run=("$lib/ld-linux-aarch64.so.1" --inhibit-cache --library-path "$lib:$lib/pulseaudio")
toolchain=/work/root/host/share/buildroot/toolchainfile.cmake
strip=aarch64-birdos-linux-gnu-strip
archive=/inputs/providers/dsperate-6e87946d.tar.gz
[[ -z ${DSPERATE_HOST:-} ]] || source "$DSPERATE_HOST"
export PATH=/work/root/host/bin:$PATH

rm -rf "$work"
mkdir -p "$work"/{src,headers,root/usr/bin,root/usr/share/dsperate}
cd "$work"
tar -xf "$archive" -C src --strip-components=1
grep -v '^#' "$ours/series" | sed '1i save-writer' | while read -r change; do
    (cd src && git apply --whitespace=nowarn "$ours/$change.patch")
done
# What the volume bar and the menu share with birdOS's other programs.
cp "$ours"/bird_host.[ch] "$recipe"/bird-{menu-plane,plane-find}.h "$menu/game-menu.h" headers/
# Its OpenGL ES part stays in, unused: upstream's build without it doesn't compile.
opts=(-G Ninja -DCMAKE_TOOLCHAIN_FILE="$toolchain" -DCMAKE_BUILD_TYPE=Release
    -DDSPERATE_VERSION=v4.6.0-birdos -DDSPERATE_BIRDOS="$work/headers" -DDSPERATE_TUNE=-mcpu=cortex-a53
    -DDSPERATE_TESTS=OFF -DDSPERATE_HEADLESS=OFF -DDSPERATE_VULKAN=OFF -DDSPERATE_WAYLAND=OFF)
# Counts from real games, made on a handheld with this same compiler. A build
# with other flags or another compiler stops here instead of ignoring them.
if [[ -f $ours/profile.tar.xz ]]; then
    mkdir profile
    tar -xf "$ours/profile.tar.xz" -C profile
    opts+=(-DDSPERATE_PGO=use -DDSPERATE_PGO_DIR="$work/profile")
fi
cmake -S src -B build "${opts[@]}"
ninja -C build -j"${JOBS:-3}"
install -m755 build/src/frontend/sdl/dsperate root/usr/bin/
"$strip" --strip-unneeded root/usr/bin/dsperate
install -m644 "$ours/birdos.ini" root/usr/share/dsperate/

# It has to start with what SYSTEM has, play, and keep a place and a save: a
# test cartridge writes its save, and the second start goes on from the place.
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
rm -r home saves states game.nds build src
(cd root && find . -type f -print0 | sort -z | xargs -0 sha256sum) >manifest.sha256
cat manifest.sha256
