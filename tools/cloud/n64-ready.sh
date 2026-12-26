#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Compile the programs that Nintendo 64 games draw with, for exactly one build of the graphics driver
# (docs/MESA_FIRST.md, "Compiled with the build"). The real core makes them from its own lists, and Mesa's
# stand-in for the graphics chip takes the draws. No GPU, no handheld and no game.
#   QEMU="qemu-aarch64 -L ROOT" tools/cloud/n64-ready.sh DRIVER CORE HOST SHIM OUT
# DRIVER  panfrost_dri.so with mesa-ready.patch, the very file of the build
# CORE    parallel_n64_libretro.so          HOST  lrhost_gl from the core's tools/, for the same machine
# SHIM    libpanfrost_noop_drm_shim.so of a Mesa with -Dtools=drm-shim
# OUT     OUT-gliden64.foz and OUT-gliden64_idx.foz, the same with gln64, one pair for each of the core's two
#         drawing plugins. MESA_READY_SHADERS takes the name without the ending.
# It writes the core's lists to /storage/.cache/ParallelN64, so run it where that is nobody's: a container.
set -euo pipefail
[[ $# = 5 ]] || { sed -n '3,14s/^# \?//p' "$0" >&2; exit 2; }
driver=$(realpath "$1") core=$(realpath "$2") host=$(realpath "$3") shim=$(realpath "$4") out=$(realpath -m "$5")
lists=$(cd "$(dirname "$0")/../system/n64-programs" && pwd)
kept=/storage/.cache/ParallelN64/shaders
[[ ! -e $kept ]] || { echo "$kept is there already" >&2; exit 1; }
work=$(mktemp -d)
trap 'rm -rf "$work" "$kept"' EXIT
mkdir -p "$work/drv" "$work/sys" "$kept"
cp "$driver" "$work/drv/panfrost_dri.so"
# A cartridge that does nothing. Its name and sums decide what the core calls the two lists.
python3 - "$work/cart.z64" <<'P'
import struct, sys
head = bytes.fromhex("80371240 0000000f 80000400 00000000") + struct.pack(">II", 0x12345678, 1) + bytes(8) + b"BIRD COP0 CART      " + bytes(12)
# The picture unit runs, so that the core has pictures to end, and then a branch to itself.
video = 0x3002, 0x200000, 320, 100, 0, 0x03E52239, 0x20D, 0xC15, 0x0C150C15, 0x006C02EC, 0x002501FF, 0x000E0204, 0x200, 0x400
code = struct.pack(">I", 0x3C08A440)  # lui t0, 0xa440
for i, v in enumerate(video):
    code += struct.pack(">III", 0x3C090000 | v >> 16, 0x35290000 | v & 0xFFFF, 0xAD090000 | i * 4)  # lui t1; ori t1; sw t1
code += bytes.fromhex("1000ffff00000000")
open(sys.argv[1], "wb").write((head + code).ljust(1 << 20, b"\0"))
P
cp "$lists/gliden64.keys" "$kept/GLideN64.e33761f3.GLES.keys"
cp "$lists/gln64.keys" "$kept/gln64_1234567800000001.keys"
for plugin in gliden64 gln64; do
    # shellcheck disable=SC2086
    (cd "$work" && timeout 300 ${QEMU:-} env LD_PRELOAD="$shim" PAN_GPU_ID=7093 LIBGL_DRIVERS_PATH="$work/drv" EGL_PLATFORM=surfaceless \
        MESA_SHADER_CACHE_DIR="$work/$plugin" MESA_DISK_CACHE_SINGLE_FILE=1 LRHOST_SYSTEM_DIR="$work/sys" "$host" "$core" cart.z64 3 \
        parallel-n64-gfxplugin=$plugin parallel-n64-rspplugin=hle parallel-n64-gliden64-EnableShadersStorage=True) >"$work/$plugin.log" 2>&1 ||
        { cat "$work/$plugin.log" >&2; exit 1; }
    found=$(find "$work/$plugin" -name foz_cache.foz)
    [[ -s $found ]]
    # The driver writes on several threads, so in any order. By key, the same input gives the same files.
    python3 - "$found" "$out-$plugin" <<'P'
import struct, sys
data, index = open(sys.argv[1], "rb").read(), open(sys.argv[1][:-4] + "_idx.foz", "rb").read()
parts = {}
for at in range(16, len(index), 64):
    key, (where,) = index[at:at + 40], struct.unpack_from("<Q", index, at + 56)
    size, = struct.unpack_from("<I", data, where)
    assert data[where - 40:where] == key
    parts[key] = index[at + 40:at + 56], data[where:where + 16 + size]
new, table = bytearray(data[:16]), bytearray(index[:16])
for key in sorted(parts):
    head, part = parts[key]
    new += key
    table += key + head + struct.pack("<Q", len(new))
    new += part
assert len(new) == len(data) and len(table) == len(index)
open(sys.argv[2] + ".foz", "wb").write(new)
open(sys.argv[2] + "_idx.foz", "wb").write(table)
P
    # Every program has at least its two sources and itself in the index: 64 bytes each after 16.
    made=$((($(stat -c %s "$out-$plugin"_idx.foz) - 16) / 64))
    listed=$(grep -cE '^(0x)?[0-9a-f]{16}' "$lists/$plugin.keys")
    echo "$plugin: $listed programs listed, $made entries, $(stat -c %s "$out-$plugin.foz") bytes"
    [[ $made -gt $((listed * 2)) ]]
done
