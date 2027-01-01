#!/bin/bash
# app.py runs this in a folder that holds the official SunVox files as sunvox/. $1 is the app folder.
# Only pad.c runs with SunVox. The language sheets are drawn on the build host.
set -euo pipefail
out=$(realpath "$1")
recipe=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
image=ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
mkdir -p "$out/bin" "$out/lib" "$out/sunvox/linux_arm64" "$out/LICENSES"

pad_flag=
if [[ ${BIRD_DEVICE:-} == rg35xxsp ]]; then pad_flag=-DBIRD_PAD_SWITCH; fi
bash "$recipe/help.sh" "$out" "$pad_flag"

compile='
    aarch64-linux-gnu-gcc ${pad_flag:+"$pad_flag"} -shared -fPIC -O2 -mcpu=cortex-a53 -Wall -Wextra -I/usr/include/SDL2 -D_REENTRANT \
        "$1/pad.c" -o "$2/lib/pad.so" -ldl -lSDL2
    aarch64-linux-gnu-strip "$2/lib/pad.so"
'

export compile pad_flag
if command -v aarch64-linux-gnu-gcc >/dev/null && [ -e /usr/lib/aarch64-linux-gnu/cmake/SDL2/sdl2-config.cmake ]; then
    # A Linux host that already has the cross compiler and the arm64 SDL2.
    bash -euc "$compile" compile "$recipe" "$out"
else
# A build host behind a proxy passes it on to apt.
net=()
[ -z "${http_proxy:-}" ] || net=(--network host -e http_proxy)

docker run --rm ${net[@]+"${net[@]}"} -v "$recipe:/src:ro" -v "$out:/out" -e compile -e pad_flag -e OWNER="$(id -u):$(id -g)" "$image" bash -euc '
    if [ "$(dpkg --print-architecture)" != arm64 ]; then
        # An x86 host takes the arm64 libraries from the ports mirror.
        dpkg --add-architecture arm64
        sed -i "s/^Types: deb$/Types: deb\nArchitectures: amd64/" /etc/apt/sources.list.d/ubuntu.sources
        printf "Types: deb\nURIs: http://ports.ubuntu.com/ubuntu-ports\nSuites: noble noble-updates\nComponents: main universe\nArchitectures: arm64\nSigned-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg\n" >/etc/apt/sources.list.d/arm64.sources
    fi
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
        gcc-aarch64-linux-gnu libc6-dev-arm64-cross libsdl2-dev:arm64 >/dev/null
    bash -euc "$compile" compile /src /out
    chown -R "$OWNER" /out
'
fi

# The official program and presets, unchanged. The example songs stay out (25 MB).
cp sunvox/sunvox/linux_arm64/sunvox "$out/sunvox/linux_arm64/"
chmod 755 "$out/sunvox/linux_arm64/sunvox"
cp -r sunvox/instruments sunvox/effects sunvox/curves "$out/sunvox/"
cp sunvox/docs/license/* "$out/LICENSES/"
install -m 755 "$recipe/sunvox.sh" "$out/bin/sunvox.sh"
if [[ -n $pad_flag ]]; then
    sed 's/^width 720$/width 640/' "$recipe/sunvox_config.ini" >"$out/bin/sunvox_config.ini"
else
    cp "$recipe/sunvox_config.ini" "$out/bin/"
fi
