#!/bin/bash
# app.py runs this in a folder that holds the patched source as lgpt/. $1 is the app folder.
# Built in a pinned Ubuntu 24.04 container (glibc 2.39, older than birdOS's 2.41), on x86-64 or arm64.
set -euo pipefail
out=$(realpath "$1")
recipe=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
image=ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
mkdir -p "$out/bin" "$out/LICENSES"

# The compile, the same on the host and in the container. LGPT has no out-of-tree build, so it
# works on a copy.
compile='
    cross=aarch64-linux-gnu
    cp -r "$1" "$3/lgpt"
    cd "$3/lgpt/projects"
    make -j"$(nproc)" PLATFORM=RG35XXPLUS PWD="$PWD" DEVKIT=/usr/ CC=$cross-gcc CXX=$cross-g++ \
        OPT_FLAGS="-O2 -mcpu=cortex-a53" LIBS="-lSDL2 -lpthread" \
        INCLUDES="-Iinclude -I$PWD/../sources -I/usr/include/SDL2 -I/usr/include/$cross -D_REENTRANT" >/dev/null 2>&1
    $cross-strip -o "$2/bin/lgpt" lgpt-rg35xxplus.elf
'

export compile
# LGPT's makefile draws its font with Pillow.
if command -v aarch64-linux-gnu-g++ >/dev/null && [ -e /usr/lib/aarch64-linux-gnu/cmake/SDL2/sdl2-config.cmake ] &&
    python3 -c 'import PIL' 2>/dev/null; then
    # A Linux host that already has the cross compiler and the arm64 SDL2.
    scratch=$(mktemp -d)
    trap 'rm -rf "$scratch"' EXIT
    bash -euc "$compile" compile "$PWD/lgpt" "$out" "$scratch"
else
# A build host behind a proxy passes it on to apt.
net=()
[ -z "${http_proxy:-}" ] || net=(--network host -e http_proxy)

docker run --rm ${net[@]+"${net[@]}"} -v "$PWD/lgpt:/src:ro" -v "$out:/out" -e compile -e OWNER="$(id -u):$(id -g)" "$image" bash -euc '
    if [ "$(dpkg --print-architecture)" != arm64 ]; then
        # An x86 host takes the arm64 libraries from the ports mirror.
        dpkg --add-architecture arm64
        sed -i "s/^Types: deb$/Types: deb\nArchitectures: amd64/" /etc/apt/sources.list.d/ubuntu.sources
        printf "Types: deb\nURIs: http://ports.ubuntu.com/ubuntu-ports\nSuites: noble noble-updates\nComponents: main universe\nArchitectures: arm64\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" >/etc/apt/sources.list.d/arm64.sources
    fi
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
        make g++-aarch64-linux-gnu libsdl2-dev:arm64 python3-pil >/dev/null
    bash -euc "$compile" compile /src /out /tmp
    chown -R "$OWNER" /out
'
fi

install -m 755 "$recipe/lgpt.sh" "$out/bin/lgpt.sh"
# The tracker reads these from beside its program.
cp "$recipe/config.xml" "$recipe/mapping.xml" "$out/bin/"
cp lgpt/LICENSE "$out/LICENSES/LittleGPTracker-GPL-3.0.txt"
