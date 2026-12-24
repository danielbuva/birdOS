#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Reproduce the reference line table only. No output in the package.
set -eu
root=$(cd "$(dirname "$0")/../.." && pwd -P)
out=$root/kernel/work/loader-web
src=${BIRD_SOURCE_DIR:-$HOME/birdOS/kernel/work/composition}
tools=${TOOLCHAIN:-/Volumes/bird-rocknix-toolchain-20260701/toolchain}
image=ghcr.io/rocknix/rocknix-build@sha256:a360f7280ff4b87f2614dd6085336df287c3bc6f2fccd87c7f5673f5cef1daed
verify() {
    [ "$(shasum -a 256 "$2" | cut -d' ' -f1)" = "$1" ] || { echo "SHA-256 mismatch $2" >&2; exit 1; }
}
verify 30abf4da07418ad0f840369c3e64dc6a0bc6a936d53a213ce10783f3d1a3430f "$src/boot/atf.tgz"
verify 2f91938caf7e431e0668d7d6f27d5a883e6cd42cb74cb9335cd09786014ca5e8 "$src/patches.tgz"
verify 088e5129e588d3491ee72d26c57e10637c6ebaeae083b6c4c50004401bd9996a "$tools/bin/aarch64-rocknix-linux-gnu-gcc-15.2.0"
mkdir -p "$out"
active=$(docker ps --format '{{.Names}}')
[ -z "$active" ] || { echo "Check running builds before compiling: $active" >&2; exit 1; }
docker run --rm --init --name "loader-web-lines-$$" --platform linux/amd64 --network none \
    --user "$(id -u):$(id -g)" --read-only --tmpfs /tmp:rw,exec,nosuid,size=1g \
    -v "$src/boot/atf.tgz:/input/atf.tgz:ro" -v "$src/patches.tgz:/input/patches.tgz:ro" \
    -v "$tools:/work/build.ROCKNIX-H700.aarch64/toolchain:ro" \
    -v "$out:/result:rw" "$image" sh -eu -c '
    TOOLCHAIN=/work/build.ROCKNIX-H700.aarch64/toolchain
    export TOOLCHAIN PATH=$TOOLCHAIN/bin:$PATH
    export CROSS_COMPILE=aarch64-rocknix-linux-gnu- SOURCE_DATE_EPOCH=1782880730
    export CCACHE_DISABLE=1 LC_ALL=C TZ=UTC DEBUG=0
    export _python_sysroot=$TOOLCHAIN _python_prefix=/ _python_exec_prefix=/
    mkdir /tmp/atf
    tar -xzf /input/atf.tgz --strip-components=1 -C /tmp/atf
    tar -xzOf /input/patches.tgz --wildcards "*/packages/tools/atf/patches/H700/000-use-gcc-for-asm.patch" >/tmp/atf.patch
    echo "35f6549d078fd11a9d9303436e9b981206c22350a1687d26d907a56858eaa1e1  /tmp/atf.patch" | sha256sum -c -
    echo >>/tmp/atf.patch
    patch -d /tmp/atf -p1 --fuzz=0 -s </tmp/atf.patch
    make -s -j4 -C /tmp/atf CC="aarch64-rocknix-linux-gnu-gcc -g" PLAT=sun50i_h616 \
        BUILD_STRING=20260601-266-g3e4ee5852e "BUILD_MESSAGE_TIMESTAMP=\"04:37:31, Jul  1 2026\"" bl31 >/tmp/atf.log 2>&1 || { tail -20 /tmp/atf.log; exit 1; }
    cd /tmp/atf/build/sun50i_h616/release
    echo "431009313966f9a6579ae5741976c15082071b387a3da82a8dee985383e97673  bl31.bin" | sha256sum -c -
    cp bl31/bl31.elf /result/bl31-debug.elf'
