#!/bin/bash
# Compare Linux's and the C library's copies with the changed ones (copy-ahead.patch and
# glibc-copy.patch): the same bytes, the same count when a page of the program is missing, and nothing
# read ahead beyond what is copied.
#
#   check-copy.sh TREE OLD_LIB NEW_LIB [OLD_MEMCPY NEW_MEMCPY]
#
# TREE is the kernel source for two headers, the LIBs are copies of arch/arm64/lib, the MEMCPYs glibc's
# sysdeps/aarch64/memcpy.S. Elsewhere than on AArch64: CC=aarch64-linux-gnu-gcc RUN=qemu-aarch64
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
tree=$(realpath "$1") old=$(realpath "$2") new=$(realpath "$3")
[ $# = 3 ] || { old_c=$(realpath "$4") new_c=$(realpath "$5"); }
cc=${CC:-cc} run=${RUN:-} rounds=${ROUNDS:-200000}
case "$("$cc" -dumpmachine)" in aarch64*) ;; *) echo "check-copy: $cc does not build for AArch64" >&2; exit 2 ;; esac
work=$(mktemp -d "${TMPDIR:-/tmp}/check-copy.XXXXXX")
trap 'find "$work" -type f -delete; find "$work" -depth -type d -delete' EXIT

# What the files need of the kernel's headers, and of glibc's.
mkdir -p "$work/shim/linux" "$work/shim/asm" "$work/read"
cat >"$work/shim/linux/linkage.h" <<'H'
#ifndef SHIM
#define SHIM
#define JOIN_(a, b) a##_##b
#define JOIN(a, b) JOIN_(a, b)
#define SYM_FUNC_START(x) .text; .globl JOIN(x, WHO); .type JOIN(x, WHO), %function; .p2align 6; JOIN(x, WHO):
#define SYM_FUNC_END(x)
#define SYM_FUNC_ALIAS(x, y)
#define EXPORT_SYMBOL(x)
#define PAGE_SIZE 4096
#define L1_CACHE_SHIFT 6
#define BIT(n) (1 << (n))
#define GENMASK(h, l) (((2 << (h)) - 1) - ((1 << (l)) - 1))
#endif
H
for name in linux/const linux/bits asm/{assembler,page,cache,cpufeature,alternative,alternative-macros,kernel-pgtable,mmu,sysreg}; do
    echo '#include <linux/linkage.h>' >"$work/shim/$name.h"
done
cp "$tree"/arch/arm64/include/asm/{asm-uaccess,asm-extable,gpr-num}.h "$work/shim/asm/"
cat >"$work/shim/sysdep.h" <<'H'
#include <linux/linkage.h>
#define L(x) .L##x
#define ENTRY(x) SYM_FUNC_START(x)
#define END(x)
#define PTR_ARG(n)
#define SIZE_ARG(n)
#define libc_hidden_builtin_def(x)
H

objects=()
build() { # WHO SOURCE...
    local who=$1 file; shift
    for file in "$@"; do
        "$cc" -D__ASSEMBLY__ -DWHO="$who" -I"$work/shim" -c "$file" -o "$work/$who-${file##*/}.o"
        objects+=("$work/$who-${file##*/}.o")
    done
}
files=(copy_page.S clear_page.S copy_to_user.S copy_from_user.S)
build old "${files[@]/#/$old/}" ${old_c:+"$old_c"}
build new "${files[@]/#/$new/}" ${new_c:+"$new_c"}
# Once more with every prefetch as a real read, which stops at a page nobody may touch.
for file in "$new"/{copy_page,copy_template,copy_to_user,copy_from_user}.S ${new_c:+"$new_c"}; do
    sed 's/prfm\([[:space:]]*\)pldl1keep, /ldrb\1wzr, /' "$file" >"$work/read/${file##*/}"
    ! grep -q '^[^/*]*prfm' "$work/read/${file##*/}" || { echo "check-copy: a prefetch it does not know in $file" >&2; exit 1; }
done
build read "$work"/read/{copy_page,copy_to_user,copy_from_user}.S "$new/clear_page.S" ${new_c:+"$work/read/${new_c##*/}"}
"$cc" -std=gnu11 -O2 -Wall -Wextra -Werror -static ${new_c:+-DLIBC} "$here/check-copy.c" "${objects[@]}" -o "$work/check"
$run "$work/check" "$rounds"
