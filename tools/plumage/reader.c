/* SPDX-License-Identifier: GPL-2.0-or-later
 * Random input for the reader of a converted theme's start file (launcher/plumage/pack.h),
 * in one process so that many are tried. Each file is GOOD with some of it changed:
 * bytes as they lie, words of its unpacked tables, or its length. Home, a list and
 * the pages of our own are then drawn from it. Build with the compiler's checks:
 *
 * clang -O1 -g -w -fsanitize=address,undefined -fno-sanitize=function,shift,alignment,pointer-overflow \
 *       -fno-sanitize-recover=all '-DBIRD_LOOK="plumage/look.h"' -o reader tools/plumage/reader.c
 * usage: reader GOOD COUNT SEED     A crash names the seed that repeats it. */
#define main film_main
#include "../look/film.c"
#undef main
#include <signal.h>
#include <time.h>

static u64 seed;
static u32 any(u32 n) {
    seed ^= seed << 13, seed ^= seed >> 7, seed ^= seed << 17;
    return n ? (u32)(seed >> 16) % n : 0U;
}
static const int odd[] = {0, 1, -1, 2, 31, 32, 64, 255, 256, 720, 2048, 4096, 32767, -32768, 32768, 65535, 65536, 0x7fffffff, (int)0x80000000};
static unsigned long long at_case;
static void slow(int s) {
    (void)s;
    fprintf(stderr, "one file took over 10 s: seed %llu\n", at_case);
    abort();
}

int main(int argc, char **argv) {
    static u32 index[PL_INDEX_BYTES / 4U];
    static u8 good[2U << 20];
    struct pl_head head;
    unsigned long long count = argc > 2 ? strtoull(argv[2], 0, 10) : 0, first = argc > 3 ? strtoull(argv[3], 0, 10) : 1, taken = 0, most = 0;
    FILE *file = argc > 2 ? fopen(argv[1], "rb") : 0;
    u32 size = file ? (u32)fread(good, 1, sizeof(good), file) : 0U, words;
    if (size < sizeof(head)) return 2;
    memcpy(&head, good, sizeof(head));
    words = pl_unpack(good + 64, head.stored, (u8 *)index, sizeof(index)) / 4U;
    if (!words) return 2;
    film_root = "/nowhere", fb = film_screen, fb_fd = FB_FD;
    menu_page = 0U, view = VIEW_MENU;
    refresh_menu();
    signal(SIGALRM, slow);
    for (unsigned long long n = 0; n < count; n++) {
        u32 bytes = size, kind;
        u8 *made;
        at_case = first + n, seed = at_case * 0x9e3779b97f4a7c15ULL | 1ULL;
        for (int i = 0; i < 8; i++) (void)any(1);
        kind = any(8U);
        if (kind < 2U) { /* as it lies */
            made = malloc(size), memcpy(made, good, size);
            for (u32 k = 1U + any(12U); k--;) made[any(kind ? size : head.stored + 64U)] = (u8)any(256U);
        } else if (kind == 2U) {
            bytes = any(size), made = malloc(bytes ? bytes : 1U), memcpy(made, good, bytes);
            if (any(2U) && bytes >= 64U) ((struct pl_head *)(void *)made)->bytes = bytes;
        } else { /* its tables, packed again as one run of plain bytes */
            u32 raw = words * 4U, more = (raw - 15U) / 255U + 1U, stored = 1U + more + raw, base = (64U + stored + 3U) & ~3U, o = 64U, rest = size - head.base;
            u32 *t;
            bytes = base + rest, made = calloc(1, bytes);
            memcpy(made, good, 64);
            ((struct pl_head *)(void *)made)->stored = stored, ((struct pl_head *)(void *)made)->base = base, ((struct pl_head *)(void *)made)->bytes = bytes;
            made[o++] = 0xf0;
            for (u32 left = raw - 15U; more--; left -= left < 255U ? left : 255U) made[o++] = left < 255U ? (u8)left : 255U;
            t = malloc(raw), memcpy(t, index, raw);
            for (u32 k = 1U + any(8U); k--;) {
                /* A field of one kind of table, so that small ones are found too. */
                u32 table = any(5U), start = table ? index[table * 2U - 1U] : 0U, each = table == 1U ? 7U : table == 2U ? 6U : table == 3U ? 10U : table == 4U ? 28U : 10U;
                u32 rows = table ? index[table * 2U - 2U] : 1U, where = start + any(rows) * each + any(each);
                if (where < words) t[where] = any(3U) ? (u32)odd[any(sizeof(odd) / sizeof(*odd))] : any(2U) ? any(1000U) : (u32)seed;
            }
            memcpy(made + o, t, raw), memcpy(made + base, good + head.base, rest);
            free(t);
        }
        alarm(10);
        if (pl_take(-1, made, bytes)) {
            taken++;
            pl_background = -1, pl_page.whole = 1, pl_shown = 0;
            for (u32 k = 0U; k < 6U; k++) {
                menu_page = k < 3U ? 0U : MENU_NODE_PLAY, view = k == 5U ? VIEW_SEARCH : VIEW_MENU;
                refresh_menu();
                selection = k < 3U ? any(current_count()) : 0U;
                film_ms += 40U;
                pl_compose(film_ms);
                if ((u32)(PL_WORK - pl_page.left) > most) most = (u32)(PL_WORK - pl_page.left);
            }
        }
        alarm(0);
        pl_pack.map = 0, pl_pack.pic_count = pl_pack.place_count = pl_pack.op_count = pl_pack.font_count = 0U;
        free(made);
    }
    printf("%llu files, %llu taken and drawn, at most %.1f screens of work in a frame\n", count, taken, (double)most / (PLW * PLH));
    return 0;
}
