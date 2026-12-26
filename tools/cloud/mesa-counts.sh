#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Count what Mesa's OpenGL ES driver runs while programs draw, for compose.sh's mesa_counted
# (docs/MESA_COUNTED.md). Nothing here needs a GPU or a handheld.
#   CC=aarch64-...-gcc QEMU=qemu-aarch64 tools/cloud/mesa-counts.sh BUILD SHIM ROOT mesa-counts.tar.xz
# BUILD  Mesa with every patch that mesa_counted=1 takes, configured as the base does and with -Db_pgo=generate.
#        The compiler must have the base's exact version: another one ignores the counts.
# SHIM   libpanfrost_noop_drm_shim.so of a build with -Dtools=drm-shim: a graphics chip that draws nothing
# ROOT   a system root with the base's libraries (EGL, GLES, libdrm, the C library)
set -euo pipefail
[[ $# = 4 ]] || { sed -n '3,12s/^# \?//p' "$0" >&2; exit 2; }
build=$(realpath "$1") shim=$(realpath "$2") root=$(realpath "$3") out=$(realpath -m "$4")
here=$(cd "$(dirname "$0")" && pwd)
driver=src/gallium/targets/dri/libgallium_dri.so
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
find "$build" -name '*.gcda' -delete
"$CC" -O2 -I"${GL_HEADERS:-$root/usr/include}" "$here/mesa-draws.c" -o "$work/mesa-draws" -ldl
# The driver is linked with a version script that hides libgcov's own list, so take that library in whole.
(cd "$build" && ninja "$driver" >/dev/null && eval "$(ninja -t commands "$driver" | tail -n 1) \
    -o '$work/panfrost_dri.so' -Wl,--whole-archive '$("$CC" -print-file-name=libgcov.a)' -Wl,--no-whole-archive")
for way in client stream map port block; do
    # The times it prints are the emulator's. Only the counts matter.
    "$QEMU" -L "$root" -E MESA_SHADER_CACHE_DISABLE=true -E LD_LIBRARY_PATH=/usr/lib -E LD_PRELOAD="$shim" \
        -E PAN_GPU_ID=7093 -E LIBGL_DRIVERS_PATH="$work" "$work/mesa-draws" "$way" 60 800
done
# And how it makes programs for the chip, of the kinds that games hand it.
"$CC" -O2 -I"${GL_HEADERS:-$root/usr/include}" "$here/frame-path/mesa-shader-cost.c" -o "$work/mesa-shader-cost" -ldl
"$QEMU" -L "$root" -E MESA_SHADER_CACHE_DISABLE=true -E LD_LIBRARY_PATH=/usr/lib -E LD_PRELOAD="$shim" \
    -E PAN_GPU_ID=7093 -E LIBGL_DRIVERS_PATH="$work" "$work/mesa-shader-cost" 4 "$here"/mesa-shaders/*.shader_test
cd "$build"
[[ $(find . -name '*.gcda' | wc -l) -gt 700 ]]
find . -name '*.gcda' | LC_ALL=C sort |
    tar -cf - --owner=0 --group=0 --numeric-owner --mtime=@0 --mode=644 -T - | xz -9e >"$out"
ls -l "$out"
