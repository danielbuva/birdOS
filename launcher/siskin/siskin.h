/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Siskin: the menu as a shelf of tapes (apps/siskin/README.md). Every row is a
 * spine; the chosen tape slides out of the stack, and its inlay card beside it
 * holds what is inside, or what is known of the game. The reels turn with each
 * press. Nothing moves at rest. */

#define INK_PAPER 0xefe6d2U
#define INK_TEXT 0x1b1714U
#define INK_SOFT 0x6b5d4aU
#define INK_BACK 0xfff8e8U
#define INK_HUE 0xc0532fU
#define LK_MS 120U
#define LK_RADIUS 0
#include "../flock/kit.h"
#include "assets.generated.h"

#define SI_WOOD 0x3a2d25U
#define SI_DARK 0x261d18U
#define SI_AMBER 0xf2b35aU
#define SI_PITCH 42

#define SI_TOP 60

static const u32 si_hues[] = {0xd9534fU, 0xe8963aU, 0xe6c53fU, 0x7fae4fU, 0x3f9e93U, 0x4f7fc0U,
                              0x8a68b5U, 0xc05f8cU, 0x8c8c8cU};

/* One tape's spine: the shell, the paper label, its colour and its name. */
static void si_spine(int x, int y, int w, const struct fk_row *row, u32 at, int out) {
    /* Solid, not blended: nine shadows a frame. */
    ink_fill(x + 4, y + 36, x + w + 4, y + 40, SI_DARK, 256U);
    ink_fill(x + w, y + 4, x + w + 4, y + 36, SI_DARK, 256U);
    ink_box(x, y, x + w, y + 36, 5, INK_TEXT);
    ink_fill(x + 8, y + 4, x + w - 8, y + 32, out ? INK_BACK : INK_PAPER, 256U);
    ink_fill(x + 8, y + 4, x + 34, y + 32, fk_hue(at, si_hues, 9U), 256U);
    int end = x + w - 18;
    if (row->star) ink_icon(end - 8, y + 18, XI_STAR, 17, INK_HUE), end -= 24;
    if (row->value[0]) end = fk_text_r(&siskin_note, end, y + 18, row->value, INK_SOFT, w / 2 - 20) - 8;
    else if (out) end = fk_text_r(&siskin_note, end, y + 18, "side A", INK_SOFT, 90) - 8;
    (void)ink_text(&siskin_text, x + 46, y + 18, row->name, row->muted ? INK_SOFT : INK_TEXT,
                   end - x - 46);
}

/* The stack: seven spines and the two going past, the chosen one pulled out. A
 * list has ends; Home goes round. */
static void si_stack(const struct fk *s, int x, int w, int pull) {
    int n = (int)s->count, middle = 214;
    ink_end = 392;
    ink_top = 52;
    for (int k = -5; k <= 5; k++) {
        struct fk_row row;
        int i = (int)s->sel + k;
        if (s->home && n >= 5) {
            if (k < -(n / 2) || k > (n - 1) / 2) continue; /* one spine for each */
            i = ((i % n) + n) % n;
        }
        else if (i < 0 || i >= n) continue;
        int moved = k * 256 - s->off;
        int y = middle - 18 + moved * SI_PITCH / 256;
        if (y < 16 || y > 400 || !fk_row((u32)i, &row)) continue;
        int near = 256 - (moved < 0 ? -moved : moved);
        if (near < 0) near = 0;
        si_spine(x + pull * near / 256, y, w, &row, (u32)i, near > 128);
    }
    ink_top = 0;
    ink_end = FH;
}

static void si_reel(int x, int y, int turn) {
    ink_disc((float)x, (float)y, 27.0f, INK_PAPER);
    ink_disc((float)x, (float)y, 12.0f, INK_TEXT);
    for (int k = 0; k < 6; k++) {
        int a = turn + k * 65536 / 6;
        fk_line(x + fk_cos(a) * 11 / 32768, y + fk_sin(a) * 11 / 32768,
                x + fk_cos(a) * 24 / 32768, y + fk_sin(a) * 24 / 32768, 4, INK_TEXT);
    }
}

/* A cassette with its label in the row's colour; the reels stand where the
 * presses so far have left them. */
static void si_cassette(const struct fk *s, int x, int y, int w, int h, u32 hue, const char *name) {
    ink_box(x, y, x + w, y + h, 10, INK_TEXT);
    ink_fill(x + 12, y + 10, x + w - 12, y + h - 26, hue, 256U);
    ink_fill(x + 22, y + 18, x + w - 22, y + 46, INK_PAPER, 256U);
    (void)fk_text_c(&siskin_text, x + w / 2, y + 32, name, INK_TEXT, w - 60);
    int cy = y + 84, turn = ((int)s->sel * 256 - s->off) * 24;
    ink_box(x + w / 2 - 110, cy - 33, x + w / 2 + 110, cy + 33, 30, INK_TEXT);
    ink_fill(x + w / 2 - 34, cy - 17, x + w / 2 + 34, cy + 17, 0x4a3b31U, 256U);
    si_reel(x + w / 2 - 74, cy, turn);
    si_reel(x + w / 2 + 74, cy, turn * 5 / 4);
}

static void si_head(const struct fk *s) {
    char words[96];
    u32 root = s->root;
    ink_fill(0, 0, FW, 50, SI_DARK, 256U);
    int right = ink_status(FW - 16, 26, 0xc9b79cU);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(root, words, sizeof(words));
    (void)ink_text(&siskin_title, 18, 26, title, SI_AMBER, right - 40);
}

static void si_home(const struct fk *s) {
    char behind[8][48];
    struct fk_row row;
    ink_fill(0, 0, FW, FH, SI_WOOD, 256U);
    si_stack(s, 24, 370, 44);
    if (!s->count || !fk_row(s->sel, &row)) return;
    int x = 462, w = FW - x - 14;
    si_cassette(s, x, 68, w, 158, fk_hue(s->sel, si_hues, 9U), row.name);
    u32 n = fk_behind(s->sel, behind, 7U);
    if (!n) return;
    ink_box(x, 240, x + w, 254 + (int)n * 24, 6, INK_PAPER);
    for (u32 i = 0U; i < n; i++)
        (void)ink_text(&siskin_note, x + 14, 259 + (int)i * 24, behind[i], INK_TEXT, w - 28);
}

/* The inlay card: the game's picture and what is known of it. */
static void si_list(const struct fk *s) {
    char behind[9][48], words[96];
    struct fk_row row;
    struct fk_game game;
    int x = 342, x1 = FW - 14;
    ink_fill(0, 0, FW, FH, SI_WOOD, 256U);
    si_stack(s, -10, 286, 26);
    if (!s->count || !fk_row(s->sel, &row)) return;
    ink_box(x, 62, x1, 278, 8, INK_PAPER);
    ink_fill(x + 12, 72, x1 - 12, 74, INK_HUE, 256U);
    (void)ink_text(&siskin_title, x + 16, 100, row.name, INK_TEXT, x1 - x - 32);
    int shown = fk_art(x + 14, 122, 144, 148);
    int tx = shown ? x + 172 : x + 18, room = x1 - 14 - tx, y = 134;
    if (fk_game(&game)) {
        const char *about[4] = {game.system, game.year, game.genre, game.maker};
        for (u32 i = 0U; i < 4U; i++)
            if (about[i][0])
                (void)ink_text(&siskin_note, tx, y, about[i], i ? INK_SOFT : INK_TEXT, room), y += 27;
        if (game.players[0])
            (void)ink_text(&siskin_note, tx, y, ink_note(game.players, words, sizeof(words)), INK_SOFT, room);
    } else if (row.value[0]) {
        (void)ink_text(&siskin_text, tx, y + 8, row.value, INK_HUE, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 5U);
        for (u32 i = 0U; i < n; i++, y += 29)
            (void)ink_text(&siskin_note, tx, y, behind[i], INK_SOFT, room);
    }
    si_cassette(s, x + 20, 288, x1 - x - 40, 138, fk_hue(s->sel, si_hues, 9U), row.name);
    if (s->count > 1U) {
        u32 length = append_number(words, 0U, s->sel + 1U);
        words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
        length = append_number(words, length, s->count);
        words[length] = 0;
        (void)ink_text(&siskin_note, 18, 416, words, 0xc9b79cU, 160);
    }
}

static void lk_draw(const struct fk *s) {
    if (s->home) si_home(s);
    else si_list(s);
    si_head(s);
}

static void lk_start(void) {
    ink_fill(0, 0, FW, FH, SI_WOOD, 256U);
    ink_fill(0, 0, FW, 50, SI_DARK, 256U);
    for (int k = -3; k <= 3; k++) ink_box(24, 196 + k * SI_PITCH, 394, 232 + k * SI_PITCH, 5, INK_TEXT);
}
