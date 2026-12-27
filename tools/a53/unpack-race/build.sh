#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# build.sh BROTLI_TGZ ZSTD_LIB OUT: race for a handheld, with the decoders compiled as bird-boot's build.sh does.
# ZSTD_LIB is the lib folder of zstd 1.5.6. ZSTD_REGISTERS=1 adds the loops that our Linux has (tools/system/zstd-registers.patch).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$here/../../..
cc=${CC:-aarch64-linux-gnu-gcc}
out=$3
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
echo "e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff  $1" | sha256sum -c - >/dev/null
mkdir "$work/brotli" "$work/lib"
tar -xzf "$1" -C "$work/brotli" --strip-components=2 brotli-1.1.0/c/common brotli-1.1.0/c/dec brotli-1.1.0/c/include
patch -d "$work/brotli" -p1 --fuzz=0 -s <"$root/kernel/bird-boot/brotli.patch"
mkdir "$work/lib/zstd"
cp -r "$2/common" "$2/decompress" "$2/"*.h "$work/lib/zstd/"
blocks= tables=
if [ "${ZSTD_REGISTERS:-0}" = 1 ]; then
    # Without the part for the kernel's Makefile, whose flags stand here instead.
    sed '/^--- a\/lib\/zstd\/Makefile/,/^--- a\/lib\/zstd\/decompress\/huf/{/^--- a\/lib\/zstd\/decompress\/huf/!d}' \
        "$root/tools/system/zstd-registers.patch" | patch -d "$work" -p1 -s
    blocks=-frename-registers tables='-O3 -fweb'
fi
flags="-std=gnu11 -O2 -fno-stack-protector -fno-tree-loop-distribute-patterns -mgeneral-regs-only -mcpu=cortex-a53
    -mno-outline-atomics -mfix-cortex-a53-835769 -mfix-cortex-a53-843419 -ffunction-sections -fdata-sections"
z=$work/lib/zstd b=$work/brotli
for name in constants context dictionary platform shared_dictionary transform; do
    $cc $flags -DBROTLI_EXTERNAL_DICTIONARY_DATA -I"$b/include" -c "$b/common/$name.c" -o "$work/b-$name.o"
done
for name in bit_reader decode huffman state; do
    $cc $flags -DBROTLI_EXTERNAL_DICTIONARY_DATA -I"$b/include" -c "$b/dec/$name.c" -o "$work/b-$name.o"
done
for name in decompress/huf_decompress decompress/zstd_ddict decompress/zstd_decompress decompress/zstd_decompress_block \
    common/entropy_common common/error_private common/fse_decompress common/zstd_common common/xxhash; do
    case $name in *_block) more=$blocks ;; */huf*) more=$tables ;; *) more= ;; esac
    $cc $flags $more -DZSTD_NO_INTRINSICS -DXXH_NAMESPACE=ZSTD_ '-Dnoinline=__attribute__((noinline))' \
        '-D__cold=__attribute__((cold))' -I"$z" -I"$z/common" -c "$z/$name.c" -o "$work/z-$(basename "$name").o"
done
$cc -std=gnu11 -O2 -Wall -Wextra -mcpu=cortex-a53 -static -pthread -DXXH_NAMESPACE=ZSTD_ -I"$root/kernel/bird-boot" -I"$b/include" \
    -I"$z" -I"$z/common" "$here/race.c" "$work"/*.o -Wl,--gc-sections -o "$out"
