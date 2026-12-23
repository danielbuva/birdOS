#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# app.py runs this in a folder that holds the engine's source as webkit/. $1 is the app folder.
#
# Built in a pinned Ubuntu 24.04 container on x86-64 or arm64, or straight on such a machine that has
# the tools. Two to four hours on four cores, 2 GB of memory for each core, 10 GB of disk. Later
# builds take ccache's word for what did not change if CCACHE_DIR names a folder that stays.
set -euo pipefail
recipe=$(dirname "$(realpath "${BASH_SOURCE[0]}")")
image=ubuntu@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09
tools="clang lld llvm cmake ninja-build ccache mmdebstrap ca-certificates curl pkg-config perl python3 ruby gperf unifdef
libglib2.0-dev-bin libwayland-bin wayland-protocols icu-devtools fontconfig xz-utils"

if [ -z "${BIRD_INSIDE:-}" ]; then
    out=$(realpath "$1")
    for tool in clang ld.lld llvm-strip cmake ninja mmdebstrap ruby gperf unifdef glib-mkenums wayland-scanner icupkg fc-cache; do
        command -v "$tool" >/dev/null || missing=$tool
    done
    if [ -z "${missing:-}" ] && . /etc/os-release 2>/dev/null && [ "${VERSION_ID:-}" = 24.04 ]; then
        exec env BIRD_INSIDE=1 bash "$0" "$out"
    fi
    # A build host behind a proxy passes it on to apt.
    net=()
    [ -z "${http_proxy:-}" ] || net=(--network host -e http_proxy)
    cache=${CCACHE_DIR:-$PWD/ccache}
    mkdir -p "$cache"
    exec docker run --rm ${net[@]+"${net[@]}"} -v "$PWD:/work" -v "$recipe/../..:/bird:ro" -v "$out:/out" -v "$cache:/ccache" \
        -e CCACHE_DIR=/ccache -e BIRD_INSIDE=1 -e OWNER="$(id -u):$(id -g)" -w /work "$image" bash -euc "
        apt-get update -qq
        DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends $(echo $tools) >/dev/null
        bash /bird/apps/browser/build.sh /out
        chown -R \"\$OWNER\" /out"
fi

out=$1
export SYSROOT=$PWD/sysroot
"$recipe/sysroot.sh" "$SYSROOT"
libs=$SYSROOT/usr/lib/aarch64-linux-gnu

# What is off: all sound and video (the decoders are the largest part, and a page's video is too slow
# here), 3D, PDF, and what this handheld has nothing for. JavaScript keeps both of its quick stages.
# WebAssembly runs interpreted: the engine does not build without it, and some sites ask for it.
off=()
for name in VIDEO WEB_AUDIO WEB_CODECS SPEECH_SYNTHESIS MEDIA_STREAM MEDIA_RECORDER MEDIA_SOURCE MEDIA_SESSION ENCRYPTED_MEDIA \
    WEBGL PDFJS SPELLCHECK GAMEPAD NOTIFICATIONS XSLT FTL_JIT WEBASSEMBLY_BBQJIT WEBASSEMBLY_OMGJIT \
    WPE_LEGACY_API WPE_PLATFORM_DRM WEBDRIVER DOCUMENTATION INTROSPECTION JOURNALD_LOG MINIBROWSER BUBBLEWRAP_SANDBOX; do
    off+=("-DENABLE_$name=OFF")
done
for name in GSTREAMER GSTREAMER_WEBRTC GSTREAMER_GL AVIF JPEGXL LCMS ATK FLITE LIBBACKTRACE LIBHYPHEN SYSPROF_CAPTURE; do
    off+=("-DUSE_$name=OFF")
done
# The package is always at /app: starter.c puts it there.
cmake -S webkit -B build -G Ninja -DPORT=WPE -DCMAKE_BUILD_TYPE=Release -DCMAKE_TOOLCHAIN_FILE="$recipe/arm64.cmake" \
    -DCMAKE_INSTALL_PREFIX=/app -DCMAKE_INSTALL_LIBDIR=lib -DCMAKE_INSTALL_LIBEXECDIR=libexec \
    -DCMAKE_C_FLAGS_RELEASE="-O2 -DNDEBUG" -DCMAKE_CXX_FLAGS_RELEASE="-O2 -DNDEBUG" \
    -DUSE_LD_LLD=ON -DENABLE_WPE_PLATFORM=ON -DENABLE_WPE_PLATFORM_WAYLAND=ON -DENABLE_WEBASSEMBLY=ON "${off[@]}" >cmake.log ||
    { tail -40 cmake.log; exit 1; }
# Once in a while a file is compiled before a header it needs is made. A second run finds it.
ninja -C build -k 0 >ninja.log || ninja -C build >ninja.log || { tail -40 ninja.log; exit 1; }

"$recipe/package.sh" webkit build "$SYSROOT" "$out"
