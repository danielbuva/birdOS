#!/bin/bash
# Compare a kernel tree's zstd decoder with a changed one (zstd-registers.patch).
#
#   check-zstd.sh TREE OLD_LIB NEW_LIB [SEEDS [TRIES]]
#
# TREE is the kernel source for the headers. OLD_LIB and NEW_LIB are two copies of
# lib/zstd. The changed loop exists on AArch64 only: elsewhere set CC to a cross
# compiler and RUN to an emulator, for example
#   CC=aarch64-linux-gnu-gcc RUN=qemu-aarch64-static
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
tree=$(realpath "$1") old=$(realpath "$2") new=$(realpath "$3") seeds=${4:-4} tries=${5:-20000}
cc=${CC:-cc} run=${RUN:-}
case "$("$cc" -dumpmachine)" in aarch64*) ;; *) echo "check-zstd: $cc does not build for AArch64" >&2; exit 2 ;; esac
objcopy=${OBJCOPY:-$(command -v "${cc%gcc*}objcopy" || command -v objcopy)}
work=$(mktemp -d "${TMPDIR:-/tmp}/check-zstd.XXXXXX")
trap 'find "$work" -type f -delete; find "$work" -depth -type d -delete' EXIT

# The few kernel headers the decoder needs, as user space has them.
mkdir -p "$work/shim/linux"
cat >"$work/shim/linux/types.h" <<'H'
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <limits.h>
#define __LITTLE_ENDIAN 1234
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32; typedef uint64_t u64;
typedef uint16_t __le16; typedef uint32_t __le32; typedef uint64_t __le64;
#define __always_inline inline __attribute__((__always_inline__))
#define noinline __attribute__((__noinline__))
#define __cold __attribute__((__cold__))
#define __maybe_unused __attribute__((__unused__))
#define __packed __attribute__((__packed__))
#define __aligned(n) __attribute__((__aligned__(n)))
#define fallthrough __attribute__((__fallthrough__))
#define likely(x) __builtin_expect(!!(x), 1)
#define unlikely(x) __builtin_expect(!!(x), 0)
#define WARN_ON(x) (x)
#define pr_debug(...) ((void)0)
#define EXPORT_SYMBOL_GPL(x)
#define swab32 __builtin_bswap32
#define swab64 __builtin_bswap64
#define div_u64(a, b) ((uint64_t)(a) / (b))
#define get_unaligned(p) ({ struct { __typeof__(*(p)) v; } __packed const *u_ = (const void *)(p); u_->v; })
#define put_unaligned(x, p) ({ struct { __typeof__(*(p)) v; } __packed *u_ = (void *)(p); u_->v = (x); })
#define get_unaligned_le16(p) get_unaligned((const uint16_t *)(p))
#define get_unaligned_le32(p) get_unaligned((const uint32_t *)(p))
#define get_unaligned_le64(p) get_unaligned((const uint64_t *)(p))
#define put_unaligned_le16(x, p) put_unaligned((uint16_t)(x), (uint16_t *)(p))
#define put_unaligned_le32(x, p) put_unaligned((uint32_t)(x), (uint32_t *)(p))
#define put_unaligned_le64(x, p) put_unaligned((uint64_t)(x), (uint64_t *)(p))
#define get_unaligned_be32(p) swab32(get_unaligned_le32(p))
#define get_unaligned_be64(p) swab64(get_unaligned_le64(p))
#define put_unaligned_be32(x, p) put_unaligned_le32(swab32(x), p)
#define put_unaligned_be64(x, p) put_unaligned_le64(swab64(x), p)
/* The frames carry no checksum. */
struct xxh64_state { uint64_t unused; };
static inline uint64_t xxh64(const void *p, size_t n, uint64_t s) { (void)p; (void)n; return s; }
static inline void xxh64_reset(struct xxh64_state *s, uint64_t seed) { s->unused = seed; }
static inline int xxh64_update(struct xxh64_state *s, const void *p, size_t n) { (void)s; (void)p; (void)n; return 0; }
static inline uint64_t xxh64_digest(const struct xxh64_state *s) { return s->unused; }
H
for name in compiler kernel limits math64 module printk stddef swab unaligned xxhash; do
    echo '#include <linux/types.h>' >"$work/shim/linux/$name.h"
done
for name in zstd zstd_errors zstd_lib; do
    cp "$tree/include/linux/$name.h" "$work/shim/linux/"
done

build() {
    local name=$1 lib=$2 file object objects=()
    mkdir "$work/$name"
    for file in common/{entropy_common,error_private,fse_decompress,zstd_common} \
        decompress/{huf_decompress,zstd_ddict,zstd_decompress,zstd_decompress_block}; do
        object=$work/$name/${file##*/}.o
        "$cc" -std=gnu11 -mcpu=cortex-a53 -O2 -w -ffreestanding -fno-stack-protector -fno-pic -include linux/types.h \
            -I"$work/shim" -I"$lib" -c "$lib/$file.c" -o "$object"
        objects+=("$object")
    done
    "$cc" -r -nostdlib -o "$work/$name.o" "${objects[@]}"
    "$objcopy" --redefine-syms=<("${NM:-${objcopy%objcopy}nm}" -g --defined-only "$work/$name.o" |
        awk -v p="$name" '{print $3, p "_" $3}') "$work/$name.o"
}
build old "$old"
build new "$new"
"$cc" -std=gnu11 -O2 -Wall -Wextra -Werror -static -no-pie "$here/check-zstd.c" "$work/old.o" "$work/new.o" -o "$work/check"
python3 -B "$here/check-zstd-frames.py" "$work/frames"

pids=()
for seed in $(seq "$seeds"); do
    $run "$work/check" "$work/frames" "$seed" "$tries" & pids+=($!)
done
for pid in "${pids[@]}"; do wait "$pid"; done
echo "zstd: both decoders agree"
