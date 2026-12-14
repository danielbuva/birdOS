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

case ${1:-} in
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
control|game)
    verify
    : "${TOOLCHAIN:?set TOOLCHAIN to the ROCKNIX H700 toolchain directory}"
    mkdir "$work/$1"
    git -C "$dist" archive "$pin" projects/ROCKNIX/packages/emulators/libretro/retroarch >"$work/$1/package.tar"
    docker run --rm --pull never --init --platform linux/amd64 --network none \
        -v "$inputs:/inputs:ro" -v "$here:/recipe:ro" -v "$work/$1:/out" \
        -v "$system:/shipping:ro" -v "$TOOLCHAIN:/work/build.ROCKNIX-H700.aarch64/toolchain:ro" \
        --entrypoint /bin/bash "$image" /recipe/compile.sh "$source" "$1" ;;
*) echo 'usage: build.sh fetch|check|control|game' >&2; exit 2 ;;
esac
