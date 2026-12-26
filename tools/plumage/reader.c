/* SPDX-License-Identifier: GPL-2.0-or-later
 * Random input for the reader of a converted theme's start file (launcher/plumage/pack.h),
 * in one process so that many are tried. Each file is GOOD with some of it changed:
 * bytes as they lie, words of its unpacked tables, or its length. All of it
 * is then drawn as menu --try does (plumage.h). Build with the compiler's checks:
 *
 * clang -O1 -g -w -fsanitize=address,undefined -fno-sanitize=function,shift,alignment,pointer-overflow \
 *       -fno-sanitize-recover=all '-DBIRD_LOOK="plumage/look.h"' -DPL_PROGRAMS=1 -o reader tools/plumage/reader.c
 * usage: reader GOOD COUNT SEED     A crash names the seed that repeats it.
 *        reader GOOD COUNT SEED programs     random programs for a theme's machine
 *                                            (script.h) instead, drawn with GOOD's pictures. */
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

/* Any words the loader lets through: known and unknown steps, calls of the menu's own
 * functions with the right and the wrong number of values, jumps to anywhere. */
static void programs(unsigned long long first, unsigned long long count) {
    static u8 blob[MS_BYTES] __attribute__((aligned(4)));
    unsigned long long loaded = 0, ended = 0;
    for (unsigned long long n = 0; n < count; n++) {
        struct ms_head *h = (struct ms_head *)(void *)blob;
        u32 *code = (u32 *)(void *)(blob + sizeof(*h)), words, bytes;
        at_case = first + n, seed = at_case * 0x9e3779b97f4a7c15ULL | 1ULL;
        for (int i = 0; i < 8; i++) (void)any(1);
        words = 4U + any(300U);
        h->magic = MS_MAGIC, h->version = MS_VERSION, h->words = words, h->strings = 3U, h->text = 24U, h->globals = 1U + any(40U), h->names = 0U;
        h->entry = 0U, h->init = words - 1U;
        for (u32 i = 0U; i < words; i++) {
            u32 kind = any(10U);
            if (kind < 3U) code[i] = MS_PUSH | (u32)(any(2U) ? odd[any(sizeof(odd) / sizeof(*odd))] : (int)any(800U) - 40) << 8;
            else if (kind == 3U) code[i] = MS_PUSH | (any(2U) ? MS_STATIC : MS_DYNAMIC) >> 8 | any(4U) << 8;
            else if (kind < 7U) {
                u32 id = any(sizeof(ms_arity)), many = ms_arity[id];
                /* enough values first, or nearly no call would happen */
                for (u32 k = 0U; k < many && i + 1U < words; k++) code[i++] = any(6U) ? MS_PUSH | (any(720U)) << 8 : MS_PUSH | (u32)odd[any(sizeof(odd) / sizeof(*odd))] << 8;
                code[i] = MS_SYS | id << 8 | many << 16;
            } else if (kind == 7U) code[i] = (any(2U) ? MS_JZ : any(2U) ? MS_CALL : MS_JMP) | any(words) << 8;
            else code[i] = (1U + any(MS_OPS - 1U)) | any(64U) << 8;
            /* jumps and calls of the menu have to be whole, or the loader refuses */
            if (i < words && ((code[i] & 255U) == MS_SYS && kind >= 8U)) code[i] = MS_POP;
        }
        code[words - 1U] = MS_RET;
        if (!any(30U)) code[any(words)] = (u32)seed; /* and some the loader must refuse */
        for (u32 i = 0U; i < 3U; i++) code[words + i] = any(8U) ? any(20U) : (u32)seed; /* where its strings begin */
        bytes = sizeof(*h) + words * 4U + 3U * 4U + h->text;
        for (u32 i = bytes - h->text; i < bytes; i++) blob[i] = any(4U) ? (u8)('A' + any(26U)) : (u8)any(256U);
        blob[bytes - 1U] = 0;
        if (!ms_load(blob, bytes)) continue;
        loaded++;
        alarm(10);
        for (int frame = 0; frame < 3; frame++) {
            ms.failed = 0, ms_stopped = 0;
            selection = any(4U);
            ms_pressed_ms = any(2U) ? 0U : 100000U;
            pl_begin();
            ended += (unsigned)ms_frame(1000U + (u64)frame * 50U);
            pl_show();
        }
        alarm(0);
        ms.code = 0;
    }
    printf("%llu programs, %llu loaded, %llu frames ran to their end\n", count, loaded, ended);
}

int main(int argc, char **argv) {
    static u32 index[PL_INDEX_BYTES / 4U];
    static u8 good[2U << 20];
    struct pl_head head;
    unsigned long long count = argc > 2 ? strtoull(argv[2], 0, 10) : 0, first = argc > 3 ? strtoull(argv[3], 0, 10) : 1, taken = 0, over = 0;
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
    if (argc > 4) {
        if (!pl_take(-1, good, size)) return 2;
        pl_background = -1, pl_page.whole = 1;
        programs(first, count);
        return 0;
    }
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
            over += !pl_try_all();
        }
        alarm(0);
        pl_pack.map = 0, pl_pack.pic_count = pl_pack.place_count = pl_pack.op_count = pl_pack.font_count = 0U;
        free(made);
    }
    printf("%llu files, %llu taken and drawn, %llu of them refused for too much on a page\n", count, taken, over);
    return 0;
}
