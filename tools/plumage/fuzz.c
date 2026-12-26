/* SPDX-License-Identifier: GPL-2.0-or-later
 * Plumage under a fuzzer that follows coverage (libFuzzer): made themes'
 * programs, a pack's tables and whole files, drawn by the menu itself with the
 * address and behaviour checkers. reader.c is its sibling with random input.
 *
 * clang -O1 -g -w -fsanitize=fuzzer,address,undefined -fno-sanitize=function,shift,alignment,pointer-overflow \
 *       -fno-sanitize-recover=all '-DBIRD_LOOK="plumage/look.h"' -DPL_PROGRAMS=1 -o fuzz tools/plumage/fuzz.c
 * node tools/plumage/seeds.mjs CORPUS
 * PLUMAGE_GOOD=start.bird ./fuzz -max_len=65536 -timeout=30 -rss_limit_mb=2048 CORPUS
 * (start.bird: what tools/es-theme/test.mjs writes as good/start.bird)
 *
 * The first byte says what the rest is: 0 a program, 1 changes to the good
 * file's tables (word number, two bytes; value, four), 2 a whole file. */
#define READER_AS_PART
#include "reader.c"

static u8 good[2U << 20];
static u32 good_size, good_index[PL_INDEX_BYTES / 4U], good_words;

int LLVMFuzzerInitialize(int *argc, char ***argv) {
    const char *path = getenv("PLUMAGE_GOOD");
    FILE *file = path ? fopen(path, "rb") : 0;
    struct pl_head head;
    (void)argc, (void)argv;
    good_size = file ? (u32)fread(good, 1, sizeof(good), file) : 0U;
    if (good_size < sizeof(head)) fprintf(stderr, "PLUMAGE_GOOD names no start.bird\n"), exit(2);
    fclose(file);
    memcpy(&head, good, sizeof(head));
    good_words = pl_unpack(good + 64, head.stored, (u8 *)good_index, sizeof(good_index)) / 4U;
    if (!good_words) exit(2);
    film_root = "/nowhere", fb = film_screen, fb_fd = FB_FD;
    menu_page = 0U, view = VIEW_MENU;
    refresh_menu();
    return 0;
}

static void gone(void) {
    ms.code = 0;
    pl_pack.map = 0, pl_pack.pic_count = pl_pack.place_count = pl_pack.op_count = pl_pack.font_count = 0U;
}

static void drawn(u8 *made, u32 bytes) {
    if (pl_take(-1, made, bytes)) {
        pl_background = -1, pl_page.whole = 1, pl_shown = 0;
        (void)pl_try_all();
    }
    gone();
}

int LLVMFuzzerTestOneInput(const u8 *data, size_t size) {
    if (size < 2U || size > 1U << 20) return 0;
    const u8 kind = data[0] % 3U;
    data++, size--;
    if (kind == 0U) {
        static u8 blob[MS_BYTES] __attribute__((aligned(4)));
        if (size > sizeof(blob) || !pl_take(-1, good, good_size)) return 0;
        memset(blob, 0, sizeof(blob)), memcpy(blob, data, size);
        pl_background = -1, pl_page.whole = 1;
        ms_mark_of = 0U;
        ms_serial = pl_pack.serial;
        if (ms_load(blob, (u32)size)) {
            menu_page = 0U, view = VIEW_MENU;
            refresh_menu();
            for (u32 frame = 0U; frame < 4U; frame++) {
                selection = frame % (current_count() ? current_count() : 1U);
                ms_pressed_ms = 1000U + frame * 70U;
                pl_compose(1000U + frame * 70U);
            }
            selection = 0U;
        }
        gone();
    } else if (kind == 1U) {
        u32 *t = malloc(good_words * 4U), bytes;
        u8 *made;
        memcpy(t, good_index, good_words * 4U);
        for (size_t i = 0U; i + 6U <= size; i += 6U) {
            u32 where = data[i] | (u32)data[i + 1U] << 8;
            memcpy(t + where % good_words, data + i + 2U, 4U);
        }
        made = repacked(good, good_size, t, good_words * 4U, &bytes);
        drawn(made, bytes);
        free(t), free(made);
    } else {
        u8 *made = malloc(size);
        memcpy(made, data, size);
        if (size >= sizeof(struct pl_head)) ((struct pl_head *)(void *)made)->bytes = (u32)size;
        drawn(made, (u32)size);
        free(made);
    }
    return 0;
}
