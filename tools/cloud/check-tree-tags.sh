#!/bin/sh
# Compare fdt_next_tag() of two copies of libfdt on a real device tree and on
# damaged ones: 90 million questions, same tag and same next offset each time.
#
#     check-tree-tags.sh OLD_FDT.C NEW_FDT.C TREE.DTB
#
# Both files stand in a scripts/dtc/libfdt folder of the kernel. tree-names.patch
# changes the second one. About 20 seconds. Reads outside the tree are caught.
set -eu
[ $# = 3 ] || { sed -n '2,8p' "$0"; exit 2; }
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
flags="-O2 -fsanitize=address,undefined -fno-sanitize=alignment -fno-sanitize-recover"
for one in old new; do
    [ $one = old ] && from=$1 || from=$2
    ${CC:-gcc} $flags -I"$(dirname "$1")" -c -o "$work/$one.o" "$from"
    objcopy $(nm "$work/$one.o" | awk -v n=$one '$2=="T"{print "--redefine-sym", $3 "=" n "_" $3}') "$work/$one.o"
done
cat > "$work/ask.c" <<'C'
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

uint32_t old_fdt_next_tag(const void *, int, int *), new_fdt_next_tag(const void *, int, int *);
static uint64_t seed = 88172645463325252ull;
static uint32_t any(void) { seed ^= seed << 13; seed ^= seed >> 7; seed ^= seed << 17; return seed >> 16; }
static uint32_t get(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4); return __builtin_bswap32(v); }
static void put(uint8_t *p, uint32_t v) { v = __builtin_bswap32(v); memcpy(p, &v, 4); }

int main(int argc, char **argv)
{
    static uint8_t whole[1 << 20];
    FILE *file = fopen(argv[1], "rb");
    int n = file ? fread(whole, 1, sizeof whole, file) : 0;
    long same = 0, tags = 0, other = 0;
    if (n < 40) return 2;
    int start = get(whole + 8), size = get(whole + 36);
    for (int t = 0; t < 3000; t++) {
        uint8_t *tree = calloc(1, n + 64);
        memcpy(tree, whole, n);
        if (t) {
            int how = any() % 4;
            if (how & 1)
                for (int i = 0; i < 200; i++) {
                    uint32_t at = start + any() % (size - 4);
                    if (any() & 1)      /* a wrong tag or a wild length */
                        put(tree + (at & ~3), any() % 3 ? any() % 12 : (any() % 2 ? 0x7ffffff0 : 0xfffffff0) + any() % 32);
                    else
                        tree[at] = any();
                }
            if (how & 2) {              /* total size, size of the structure, version */
                int which = any() % 3;
                if (which == 0) put(tree + 4, any() % (n + 1));
                if (which == 1) put(tree + 36, any() % 4 ? any() % (size * 2) : any());
                if (which == 2) put(tree + 20, any() % 20);
            }
            if (any() % 8 == 0) put(tree + 8, any() % 3 ? any() % (n + 64) : any());
        }
        for (int i = 0; i < 30000; i++) {
            int at, a = 1, b = 2;
            if (i < size / 4 + 4) at = i * 4;
            else switch (any() % 4) {
                case 0: at = any() % size; break;
                case 1: at = size - 16 + any() % 32; break;
                case 2: at = any(); break;
                default: at = n - start - 16 + (int)(any() % 32);
            }
            uint32_t x = old_fdt_next_tag(tree, at, &a), y = new_fdt_next_tag(tree, at, &b);
            if (x == y && a == b) { same++; tags += a >= 0; }
            else if (other++ < 5) printf("tree %d, offset %d: tag %u, next %d, now %u, %d\n", t, at, x, a, y, b);
        }
        free(tree);
    }
    printf("%ld the same, %ld of them a tag, %ld different\n", same, tags, other);
    puts(other || tags < 1000000 ? "FAIL" : "PASS");
    return other || tags < 1000000;
}
C
${CC:-gcc} $flags -o "$work/ask" "$work/ask.c" "$work/old.o" "$work/new.o"
"$work/ask" "$3"
