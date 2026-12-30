#!/bin/sh
# Build bird-boot, birdOS's own step between BL31 and Linux.
#
#     build.sh UBOOT_TGZ UBOOT_BIN UBOOT_SECTOR DIRECTORY
#
# UBOOT_TGZ is the pinned v2026.01 archive: zstd, xxhash and libfdt come from
# there. UBOOT_BIN is the U-Boot that takes over whatever bird-boot does not
# know, and UBOOT_SECTOR the card's sector where it will be. Writes bird-boot.bin,
# bird-boot.elf, bird-boot.dtb (tree.py) and a copy of UBOOT_BIN to DIRECTORY. CROSS_COMPILE names the compiler.
# BROTLI_TGZ, off: Brotli's v1.1.0 archive, for kernel files from pair.py (README.md).
# HALVES_ONLY=1, off: START with it knows no other kernel and leaves zstd out. For a build whose own KERNEL is one.
# ZSTD_HALVES=LINUX, off: the same START for zstd halves, which unpack sooner, with the decoder of that Linux tree. It has to
# have tools/system/zstd-registers.patch. Means START_ALONE.
# FOUR_CORES=1, off: with ZSTD_HALVES and MIDDLE. START unpacks on all four cores, and its KERNEL has many small frames (frames.c).
# MIDDLE=1, off: START's second core goes on with a middle part while Linux starts (middle.h). For HALVES_ONLY.
# CARD18=1, off: START can take the card to 1.8 V (faster.c), if the build's selector asks for it.
# BESIDE=1, off: the selector names a whole kernel for U-Boot, and START takes the file FAST beside it. So it isn't START_ALONE.
# WHY=1, off: for trials, START leaves in the clock's words how it ended (say_end() in boot.c), and in Linux's tree when it was where
# between the choice and the kernel's first piece (CARD_STAMP in boot.h).
# With "lab" as the sector it is for trials from memory only (check/lab.h).
# TWO_PARTS=1, off: bird-boot.bin is only lock.c, which the loader would keep for good, and the rest
# is START, a file of the build itself (agreement.h). START_ALONE=1 marks a START whose kernel U-Boot can't start.
# STRESS=ROUNDS, lab only: unpack such a kernel so often before Linux (check/stress.h).
set -eu
here=$(cd "$(dirname "$0")" && pwd -P)
panel=$here/../uboot-fast/panel
[ $# = 4 ] || { sed -n '3,10p' "$0" >&2; exit 2; }
archive=$1 uboot=$2 sector=$3 out=$4
cc=${CROSS_COMPILE:-aarch64-linux-gnu-}gcc
objcopy=${CROSS_COMPILE:-aarch64-linux-gnu-}objcopy
top=u-boot-2026.01
echo "03bb43c58d2343ee48dd191e0f181f0108425b179d84519add3a977071c3f654  $archive" | sha256sum -c - >/dev/null
mkdir -p "$out"
rm -rf "$out/source" "$out/headers"
mkdir "$out/source" "$out/headers"
tar -xzf "$archive" -C "$out/source" --strip-components=1 \
    $top/lib/zstd $top/lib/xxhash.c $top/scripts/dtc/libfdt \
    $top/include/linux/zstd.h $top/include/linux/zstd_lib.h $top/include/linux/zstd_errors.h $top/include/linux/xxhash.h
# compat.h stands in for all of these.
for name in linux/kernel linux/stddef linux/math64 linux/printk linux/types linux/compiler linux/string \
    linux/errno linux/compat linux/module asm/unaligned asm/byteorder asm/io asm/system linux/libfdt \
    bird_panel_hook bird_safe sunxi_gpio stdio stdlib string memory; do
    mkdir -p "$(dirname "$out/headers/$name.h")"
    : >"$out/headers/$name.h"
done
echo '#include <libfdt.h>' >"$out/headers/linux/libfdt.h"
python3 -I - "$uboot" "$sector" >"$out/headers/uboot.h" <<'PY'
import sys, zlib
data = open(sys.argv[1], 'rb').read()
sector = '' if sys.argv[2] == 'lab' else f'#define UBOOT_SECTOR {int(sys.argv[2])}u\n'
print(f'{sector}#define UBOOT_BYTES {len(data)}u\n#define UBOOT_CRC {zlib.crc32(data):#x}u')
PY
# The count of unfinished starts only ends with a U-Boot that goes on with it: jump/patches/count.patch.
[ "$sector" = lab ] || grep -aqF bird.unfinished=1 "$uboot" || { echo "this U-Boot is built without the item count" >&2; exit 1; }
s=$out/source
# No floating point and no NEON: Linux gets those registers as BL31 left them.
# Both fixes are for our processor's revision, r0p4, and no compiler is sure to have them on.
flags="-std=gnu11 -O2 -ffreestanding -fno-builtin -fno-common -fno-pic -fno-stack-protector -fno-tree-loop-distribute-patterns
    -fno-asynchronous-unwind-tables -ffunction-sections -fdata-sections -mgeneral-regs-only -mcpu=cortex-a53 -mno-outline-atomics
    -mfix-cortex-a53-835769 -mfix-cortex-a53-843419
    -D__KERNEL__ -DDYNAMIC_BMI2=0 -DBIRD_PANEL_FDT
    -I$here -I$out/headers -I$s/include -I$s/scripts/dtc/libfdt -I$panel -include $here/compat.h"
first="$here/lock.c $here/step.c"
both="$here/go.c $here/card.c $here/files.c $here/choice.c $here/lib.c"
rest="$here/boot.c $here/cpu.c $panel/bird-panel.c $panel/bird-panel-hook.c"
if [ "$sector" = lab ]; then
    flags="$flags -include $here/check/lab.h"
    both="$both $here/check/lab.c"
    [ -z "${STRESS:-}" ] || flags="$flags -DSTRESS=$STRESS"
fi
[ -z "${TWO_PARTS:-}" ] || flags="$flags -DTWO_PARTS"
[ -z "${CARD18:-}" ] || { flags="$flags -DCARD18"; rest="$rest $here/faster.c"; }
zstd="huf_decompress zstd_ddict zstd_decompress zstd_decompress_block"
zstd_common="entropy_common error_private fse_decompress zstd_common"
if [ -n "${HALVES_ONLY:-}" ]; then
    [ -n "${BROTLI_TGZ:-}${ZSTD_HALVES:-}" ] && [ -n "${TWO_PARTS:-}" ] ||
        { echo "HALVES_ONLY needs TWO_PARTS and BROTLI_TGZ or ZSTD_HALVES" >&2; exit 2; }
    flags="$flags -DHALVES_ONLY"
    zstd='' zstd_common=''
fi
[ -n "${HALVES_ONLY:-}" ] && [ -z "${BESIDE:-}" ] || rest="$rest $here/unpack.c"
objects=
number=0
build() { # FLAGS FILE
    number=$((number + 1))
    # shellcheck disable=SC2086
    $cc $flags $1 -c "$2" -o "$out/$number.o"
    objects="$objects $out/$number.o"
}
pair=
if [ -n "${ZSTD_HALVES:-}" ]; then
    [ -n "${HALVES_ONLY:-}" ] && [ -z "${BROTLI_TGZ:-}" ] || { echo "ZSTD_HALVES needs HALVES_ONLY and no BROTLI_TGZ" >&2; exit 2; }
    grep -qF "birdOS: the two functions that unpack SYSTEM" "$ZSTD_HALVES/lib/zstd/Makefile" ||
        { echo "$ZSTD_HALVES has no zstd-registers.patch" >&2; exit 1; }
    rm -r "$s/lib/zstd"
    cp -r "$ZSTD_HALVES/lib/zstd" "$s/lib/zstd"
    cp "$ZSTD_HALVES/include/linux/zstd.h" "$ZSTD_HALVES/include/linux/zstd_lib.h" "$ZSTD_HALVES/include/linux/zstd_errors.h" "$s/include/linux/"
    for name in linux/unaligned linux/swab linux/limits linux/export; do : >"$out/headers/$name.h"; done
    zstd="zstd_ddict zstd_decompress"
    zstd_common="entropy_common error_private fse_decompress zstd_common"
    pair=-DPAIR
    [ -n "${BESIDE:-}" ] || START_ALONE=1       # the U-Boot in the loader only knows Brotli halves
    # Both are choices that zstd makes for itself. The first never falls on the other way with less than 16 MB unpacked, and
    # START is read before Linux, so 20 KB that nobody runs cost almost a millisecond.
    flags="$flags $pair -DZSTD_HALVES -DZSTD_FORCE_DECOMPRESS_SEQUENCES_SHORT -DHUF_FORCE_DECOMPRESS_X1"
    if [ -n "${FOUR_CORES:-}" ]; then
        [ -n "${MIDDLE:-}" ] || { echo "FOUR_CORES needs MIDDLE" >&2; exit 2; }
        pair="$pair -DFOUR_CORES"
        flags="$flags -DFOUR_CORES"
        rest="$rest $here/frames.c"
    else
        rest="$rest $here/pair.c"
    fi
elif [ -n "${BROTLI_TGZ:-}" ]; then
    echo "e720a6ca29428b803f4ad165371771f5398faba397edf6778837a18599ea13ff  $BROTLI_TGZ" | sha256sum -c - >/dev/null
    mkdir "$s/brotli"
    tar -xzf "$BROTLI_TGZ" -C "$s/brotli" --strip-components=2 brotli-1.1.0/c/common brotli-1.1.0/c/dec brotli-1.1.0/c/include
    patch -d "$s/brotli" -p1 --fuzz=0 -s <"$here/brotli.patch"
    pair=-DPAIR
    # pair.py never uses the word list, so its 123 KB stay out. A file that does is refused.
    flags="$flags $pair -DBROTLI_EXTERNAL_DICTIONARY_DATA -I$s/brotli/include"
    rest="$rest $here/pair.c"
fi
if [ -n "${MIDDLE:-}" ]; then
    [ -n "$pair" ] && [ -n "${HALVES_ONLY:-}" ] || { echo "MIDDLE needs HALVES_ONLY" >&2; exit 2; }
    pair="$pair -DMIDDLE"
    flags="$flags -DMIDDLE"
fi
[ -z "${WHY:-}" ] || flags="$flags -DWHY"
[ -z "${BESIDE:-}" ] || flags="$flags -DBESIDE"
own() { # FILES
    for file in $1; do build "-Wall -Wextra -Werror -Wno-unused-parameter -Wno-sign-compare" "$file"; done
}
link() { # NAME PLACE END FLAGS_FOR_START_S, with everything that was built until now
    # shellcheck disable=SC2086
    $cc -x assembler-with-cpp $4 "-DBASE=$2" -c "$here/start.S" -o "$out/start.o"
    # shellcheck disable=SC2086
    $cc -nostdlib -static "-Wl,--gc-sections,--defsym=BASE=$2,--defsym=BASE_END=$3,-z,max-page-size=4096,--build-id=none,-Map=$out/$1.map" \
        -T "$here/link.ld" "$out/start.o" $objects -lgcc -o "$out/$1.elf"
    $objcopy -O binary "$out/$1.elf" "$out/$1.bin"
}
own "$both"
if [ -n "${TWO_PARTS:-}" ]; then
    shared=$objects
    own "$first"
    link bird-boot 0x4a000000 0x4a100000 ""
    objects=$shared
    # Only START knows the build's RAM size. The locked part and shared objects stay the same.
    if [ "${BIRD_DEVICE:-}" = rg35xxsp ]; then flags="$flags -DRG35XXSP"; fi
else
    own "$first"
fi
own "$rest"
for name in $zstd; do build "-Dmemcpy=__builtin_memcpy -Dmemset=__builtin_memset" "$s/lib/zstd/decompress/$name.c"; done
if [ -n "${ZSTD_HALVES:-}" ]; then      # as Linux's own Makefile compiles these two
    build "-Dmemcpy=__builtin_memcpy -Dmemset=__builtin_memset -frename-registers" "$s/lib/zstd/decompress/zstd_decompress_block.c"
    build "-Dmemcpy=__builtin_memcpy -Dmemset=__builtin_memset -O3 -fweb" "$s/lib/zstd/decompress/huf_decompress.c"
fi
for name in $zstd_common; do build "" "$s/lib/zstd/common/$name.c"; done
build "" "$s/lib/xxhash.c"
if [ -n "${BROTLI_TGZ:-}" ]; then
    # It has its own words for two of ours, and pair.c gives it its memory. Its many copies of 16 bytes are
    # two instructions each, not a call: that alone is a fifth of the time.
    printf '%s\n' '#undef noinline' '#undef __always_inline' '#define malloc(n) ((void)(n), NULL)' \
        '#define free(p) ((void)(p))' >"$out/headers/brotli.h"
    for name in common/constants common/context common/dictionary common/platform common/shared_dictionary common/transform \
        dec/bit_reader dec/decode dec/huffman dec/state; do build "-include $out/headers/brotli.h -Dmemcpy=__builtin_memcpy -Dmemset=__builtin_memset" "$s/brotli/$name.c"; done
fi
for name in fdt fdt_ro fdt_rw fdt_wip fdt_strerror; do build "" "$s/scripts/dtc/libfdt/$name.c"; done
if [ -n "${TWO_PARTS:-}" ]; then
    # Its memory ends where U-Boot is read to (boot.h, UBOOT_COPY).
    link START 0x4a100000 0x4b000000 "$pair -DSTART_FILE -DSTART_FLAGS=${START_ALONE:-0}"
    python3 -I - "$out/START.bin" "$out/START" <<'PY'
import struct, sys, zlib
data = bytearray(open(sys.argv[1], 'rb').read())
magic, _, _, size = struct.unpack_from('<4I', data)
assert magic == 0x54525453 and size == len(data) <= 0x100000
struct.pack_into('<I', data, 4, zlib.crc32(data[8:]))
open(sys.argv[2], 'wb').write(data)
PY
    rm "$out/START.bin"
else
    link bird-boot 0x4a000000 0x4a100000 "$pair"
fi
python3 -B "$here/tree.py" "$out/bird-boot.dtb"
[ "$uboot" -ef "$out/uboot.bin" ] || cp "$uboot" "$out/uboot.bin"
rm -rf "$out/source" "$out/headers" "$out"/*.o
ls -l "$out/bird-boot.bin" ${TWO_PARTS:+"$out/START"}
