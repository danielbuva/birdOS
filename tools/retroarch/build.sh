#!/bin/bash
# RG34XX-SP frontend experiment only. Never modify a SYSTEM, card or release.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
work=${WORK:-$root/kernel/work/retroarch}
dist=${ROCKNIX:-$HOME/rocknix-distribution-20260701}
system=${SYSTEM:-$root/kernel/work/rocknix-system-exact-20260701}
pin=3e4ee5852e6ca5ea73a38369d2639fad2262648b
source=bdba046fa6766380bc2457532f38e589df769aaf
image=ghcr.io/rocknix/rocknix-build@sha256:a360f7280ff4b87f2614dd6085336df287c3bc6f2fccd87c7f5673f5cef1daed
inputs=$work/inputs

verify() (
    cd "$inputs"
    echo "ba14ddf6fd6712185334cce15d1fa7d36f3419195a34ae6fd6f1ade42095e94f  source.tgz" | shasum -a 256 -c -
    shasum -a 256 -c "$here/sdk.sha256"
)

providers_check() (
    cd "$inputs"
    echo "fd6cbfe794c2b59565f62afa96c58501f4abc63ec07f888f4758a92fa61d178c  gambatte.tgz
9a93b2b7dfdac77ceba5a558a580e74667dd6fede4585b91eefb60f03b72df23  zlib.tgz" | shasum -a 256 -c -
)

case ${1:-} in
reference)
    : "${SQUASHFS:?set SQUASHFS to the pinned pruned 20260701 SYSTEM}"
    echo "974358b5879de6458249db90e9020cfd09be04d1c45d8a6263a11d5ab07364b8  $SQUASHFS" | shasum -a 256 -c -
    mkdir "$work/reference"
    docker run --rm --pull never --network none -v "$SQUASHFS:/SYSTEM:ro" -v "$work/reference:/out" \
        --entrypoint /usr/bin/unsquashfs \
        bird-hermetic-system:6019c7c8d93cdf2f7d9679b6bb8aba2265ac474604c1e0829b42fd91a96bb793 \
        -no-xattrs -no-progress -d /out -f /SYSTEM 'usr/lib/*.so*' usr/lib/alsa-lib usr/lib/gbm \
        usr/lib/pipewire-0.3 usr/lib/spa-0.2 usr/lib/pulseaudio usr/lib/libretro/gambatte_libretro.info \
        usr/share/alsa/alsa.conf usr/share/alsa/alsa.conf.d usr/share/glvnd/egl_vendor.d \
        usr/share/pipewire/client.conf usr/share/pipewire/client-rt.conf usr/share/xkeyboard-config-2 \
        "usr/share/libretro/autoconfig/H700 Gamepad.cfg" usr/share/retroarch-assets/rgui
    python3 -B "$here/runtime.py" "$work/reference" "$work/providers" "$work/link" ;;
root)
    python3 -B "$here/runtime.py" "$work/reference" "$work/providers" "$work/root" \
        --frontend "$work/pilot/retroarch"
    echo "f6ad018de0693e10fbd3412eb77c1648198550808802a2f98125f3fc9a72e853  $work/root.tar" | shasum -a 256 -c - ;;
fetch-providers)
    mkdir -p "$inputs"
    curl -fLsS https://codeload.github.com/libretro/gambatte-libretro/tar.gz/6924c76ba03dadddc6e97fa3660f3d3bc08faa94 -o "$inputs/gambatte.tgz"
    curl -fLsS https://zlib.net/fossils/zlib-1.3.1.tar.gz -o "$inputs/zlib.tgz"
    providers_check ;;
providers)
    providers_check
    : "${TOOLCHAIN:?set TOOLCHAIN to the ROCKNIX H700 toolchain directory}"
    mkdir "$work/providers"
    docker run --rm --pull never --init --platform linux/amd64 --network none \
        -v "$inputs:/inputs:ro" -v "$here:/recipe:ro" -v "$work/providers:/out" \
        -v "$TOOLCHAIN:/work/build.ROCKNIX-H700.aarch64/toolchain:ro" \
        --entrypoint /bin/bash "$image" /recipe/providers.sh ;;
fetch)
    mkdir -p "$inputs"
    curl -fLsS "https://codeload.github.com/libretro/RetroArch/tar.gz/$source" -o "$inputs/source.tgz"
    for arch in arm64 amd64; do
        registry=$image
        repo='http://archive.ubuntu.com/ubuntu jammy main'
        if [ "$arch" = arm64 ]; then
            registry=ubuntu@sha256:4fbb8e6a8395de5a7550b33509421a2bafbc0aab6c06ba2cef9ebffbc7092d90
            repo='http://ports.ubuntu.com/ubuntu-ports noble main universe'
        fi
        docker run --rm --platform "linux/$arch" --user 0 -v "$inputs:/inputs" -w /inputs \
            -v "$here/sdk.sha256:/pins:ro" --entrypoint /bin/bash "$registry" -ec '
            echo "deb [signed-by=/usr/share/keyrings/ubuntu-archive-keyring.gpg] $1" >/etc/apt/sources.list
            rm -f /etc/apt/sources.list.d/*.{sources,list}
            apt-get update
            grep -E "_($2)\.deb$" /pins | cut -c67- | cut -d_ -f1 | xargs apt-get download
        ' bash "$repo" "${arch/arm64/arm64|all}"
    done
    verify ;;
check) verify ;;
control|game|pilot)
    verify
    : "${TOOLCHAIN:?set TOOLCHAIN to the ROCKNIX H700 toolchain directory}"
    mount="$system:/shipping:ro"
    if [ "$1" = pilot ]; then
        echo "9f0eec6d6e0a92d3028e9c7b7e71b102022d36287c554e3d6ca9c6d97d26437b  $work/link.tar" | shasum -a 256 -c -
        mount="$work/link.tar:/link.tar:ro"
    fi
    mkdir "$work/$1"
    git -C "$dist" archive "$pin" projects/ROCKNIX/packages/emulators/libretro/retroarch >"$work/$1/package.tar"
    docker run --rm --pull never --init --platform linux/amd64 --network none \
        -v "$inputs:/inputs:ro" -v "$here:/recipe:ro" -v "$work/$1:/out" \
        -v "$mount" -v "$TOOLCHAIN:/work/build.ROCKNIX-H700.aarch64/toolchain:ro" \
        --entrypoint /bin/bash "$image" /recipe/compile.sh "$source" "$1" ;;
*) echo 'usage: build.sh fetch|check|control|game|pilot|fetch-providers|providers|reference|root' >&2; exit 2 ;;
esac
