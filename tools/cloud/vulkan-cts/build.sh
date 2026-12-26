#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Build only deqp-vk, not a full CTS submission or the OpenGL/SC/video suites.
# Usage: build.sh WORKDIR TOOLCHAIN.cmake
# WORKDIR must be new; optional CACHE is a directory of verified archives.
# TOOLCHAIN must specify Linux/aarch64 and <= glibc 2.41 headers/libraries.
set -eu
export LC_ALL=C
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
if [ "$#" -ne 2 ]; then
    echo "usage: $0 NEW_WORKDIR ARM64_TOOLCHAIN.cmake" >&2
    exit 2
fi
toolchain=$(realpath "$2")
[ -f "$toolchain" ]
mkdir -- "$1"
work=$(CDPATH='' cd -- "$1" && pwd)
cache=${CACHE:-$work/archives}
mkdir -p "$cache"
cache=$(CDPATH='' cd -- "$cache" && pwd)
strip=${STRIP:-aarch64-linux-gnu-strip}
readelf=${READELF:-aarch64-linux-gnu-readelf}
while read -r sha name dest url; do
    case "$sha" in ''|\#*) continue;; esac
    if [ ! -f "$cache/$name" ]; then
        curl --fail --location --retry 2 --output "$cache/$name.part" "$url"
        printf '%s  %s\n' "$sha" "$cache/$name.part" | sha256sum -c -
        mv -- "$cache/$name.part" "$cache/$name"
    fi
    printf '%s  %s\n' "$sha" "$cache/$name" | sha256sum -c -
    mkdir -p "$work/$dest"
    tar xf "$cache/$name" --strip-components=1 -C "$work/$dest"
done < "$here/sources.lock"
python3 -B "$here/select-cases.py" "$work/cts" > "$work/selected-cases.txt"
cmp "$here/cases.txt" "$work/selected-cases.txt"
cp "$work/cts/external/libpng/src/scripts/pnglibconf.h.prebuilt" \
   "$work/cts/external/libpng/src/pnglibconf.h"
# vulkan_headless is upstream's WSI-independent target; the target named
# "surfaceless" instead pulls in EGL/GLES. The chosen subset contains no video,
# so no extra video deps or video-generated content are needed.
cmake -S "$work/cts" -B "$work/build" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$toolchain" -DCMAKE_BUILD_TYPE=Release \
    '-DCMAKE_CXX_FLAGS_RELEASE=-O1 -DNDEBUG' '-DCMAKE_C_FLAGS_RELEASE=-O1 -DNDEBUG' \
    -DDE_CPU=DE_CPU_ARM_64 -DDEQP_TARGET=vulkan_headless -DSELECTED_BUILD_TARGETS=deqp-vk \
    -DDEQP_DISABLE_VK_VIDEO_TESTS=ON
cmake --build "$work/build" --parallel "${JOBS:-4}" --target deqp-vk
mkdir -p "$work/stage"
binary="$work/stage/deqp-vk"
cp "$work/build/external/vulkancts/modules/vulkan/deqp-vk" "$binary"
"$strip" --strip-unneeded "$binary"
"$readelf" -h "$binary" | grep -q 'Machine:.*AArch64'
# Reject any newer glibc requirement; the SDK still defines C++ ABI compatibility.
"$readelf" --version-info "$binary" > "$work/stage/elf-versions.txt"
python3 - "$work/stage/elf-versions.txt" <<'PY'
import re, sys
versions = [tuple(map(int, v.split('.'))) for v in re.findall(r'GLIBC_(\d+(?:\.\d+)+)', open(sys.argv[1]).read())]
if not versions or max(versions) > (2, 41):
    raise SystemExit("No glibc versions found or maximum exceeds 2.41: " + str(versions))
print("Highest glibc dependency:", ".".join(map(str, max(versions))))
PY
# Only explicit case resources, not the giant upstream mustpass files/whole data tree.
# Paths are relative to external/vulkancts/data, e.g. vulkan/amber/....
# An absent or empty data-files.txt denotes compiled-in cases (no resources).
if [ -f "$here/data-files.txt" ]; then
    while IFS= read -r path || [ -n "$path" ]; do
        case "$path" in ''|\#*) continue;; esac
        case "$path" in /*|../*|*/../*|*/..|..) echo "invalid resource path: $path" >&2; exit 1;; esac
        src="$work/cts/external/vulkancts/data/$path"
        [ -f "$src" ] && [ ! -L "$src" ]
        dest="$work/stage/$path"
        mkdir -p "$(dirname -- "$dest")"
        cp "$src" "$dest"
    done < "$here/data-files.txt"
fi
# The package is explicitly staged and kept out of Git.
wc -c < "$binary"
if [ -d "$work/stage/vulkan" ]; then du -sb "$work/stage/vulkan"; else echo "0 resource bytes"; fi
cp "$here/cases.txt" "$here/run.py" "$work/stage/"
"$readelf" -d "$binary" > "$work/stage/elf-dynamic.txt"
if grep -E 'NEEDED.*(libX11|libxcb|libwayland|libEGL|libGLES|libGLX)' "$work/stage/elf-dynamic.txt"; then
    echo "Unexpected window-system dependency" >&2
    exit 1
fi
grep NEEDED "$work/stage/elf-dynamic.txt"
