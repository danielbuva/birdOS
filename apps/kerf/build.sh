#!/bin/bash
# app.py runs this in a folder that holds the patched source as kerf/. $1 is the app folder.
# Built in a pinned Ubuntu 24.04 container (glibc 2.39, older than birdOS's 2.41), on x86-64 or arm64.
set -euo pipefail
out=$(realpath "$1")
recipe=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
image=ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
mkdir -p "$out/bin" "$out/samples" "$out/LICENSES"

# The compile, the same on the host and in the container.
compile='
    cross=aarch64-linux-gnu
    export PKG_CONFIG_LIBDIR=/usr/lib/$cross/pkgconfig:/usr/share/pkgconfig
    cmake -S "$1/handheld" -B "$3" -DCMAKE_BUILD_TYPE=Release -DKERF_BUILD_TESTS=OFF \
        -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=aarch64 -DCMAKE_CXX_COMPILER=$cross-g++ \
        -DCMAKE_CXX_FLAGS="-mcpu=cortex-a53" -DSDL2_DIR=/usr/lib/$cross/cmake/SDL2 >/dev/null
    cmake --build "$3" --target kerf -j"$(nproc)" >/dev/null
    $cross-strip -o "$2/bin/kerf" "$3"/kerf
'

export compile
if command -v aarch64-linux-gnu-g++ >/dev/null && [ -e /usr/lib/aarch64-linux-gnu/cmake/SDL2/sdl2-config.cmake ]; then
    # A Linux host that already has the cross compiler and the arm64 SDL2.
    scratch=$(mktemp -d)
    trap 'rm -rf "$scratch"' EXIT
    bash -euc "$compile" compile "$PWD/kerf" "$out" "$scratch"
else
# A build host behind a proxy passes it on to apt.
net=()
[ -z "${http_proxy:-}" ] || net=(--network host -e http_proxy)

docker run --rm ${net[@]+"${net[@]}"} -v "$PWD/kerf:/src:ro" -v "$out:/out" -e compile -e OWNER="$(id -u):$(id -g)" "$image" bash -euc '
    if [ "$(dpkg --print-architecture)" != arm64 ]; then
        # An x86 host takes the arm64 libraries from the ports mirror.
        dpkg --add-architecture arm64
        sed -i "s/^Types: deb$/Types: deb\nArchitectures: amd64/" /etc/apt/sources.list.d/ubuntu.sources
        printf "Types: deb\nURIs: http://ports.ubuntu.com/ubuntu-ports\nSuites: noble noble-updates\nComponents: main universe\nArchitectures: arm64\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" >/etc/apt/sources.list.d/arm64.sources
    fi
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
        cmake make pkg-config g++-aarch64-linux-gnu libsdl2-dev:arm64 >/dev/null
    bash -euc "$compile" compile /src /out /tmp/build
    chown -R "$OWNER" /out
'
fi

install -m 755 "$recipe/kerf.sh" "$out/bin/kerf.sh"
cp kerf/handheld/samples/demo_beat.wav "$out/samples/"
cp kerf/LICENSE "$out/LICENSES/Kerf-MIT.txt"
cp kerf/third_party/licenses/dr_libs-LICENSE.txt kerf/third_party/licenses/font8x8-NOTICE.txt "$out/LICENSES/"
