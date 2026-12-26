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
#include "parts.generated.h" /* the cassette's shell */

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
    ink_fill(x + 4, y + 36, x + w + 4, y + 40, 0x1a1210U, 256U);
    ink_fill(x + w, y + 4, x + w + 4, y + 36, 0x1a1210U, 256U);
    /* The clear plastic case: a lit top edge and its own shade below. */
    ink_box(x, y, x + w, y + 36, 5, 0x18130fU);
    ink_fill(x + 4, y + 1, x + w - 4, y + 2, 0x9a8c80U, 256U);
    ink_fill(x + 3, y + 2, x + w - 3, y + 3, 0x4c423aU, 256U);
    /* Paper, a little darker toward its foot. */
    u32 paper = out ? INK_BACK : INK_PAPER;
    for (int k = 4; k < 32; k += 4)
        ink_fill(x + 8, y + k, x + w - 8, y + k + 4, ink_mix(paper, 0x8a7a60U, (u32)(k - 4) * 2U), 256U);
    u32 hue = fk_hue(at, si_hues, 9U);
    ink_fill(x + 8, y + 4, x + 34, y + 32, hue, 256U);
    ink_fill(x + 8, y + 4, x + 34, y + 7, ink_mix(hue, 0xffffffU, 80U), 256U);
    ink_fill(x + 34, y + 4, x + 36, y + 32, 0x18130fU, 256U);
    ink_fill(x + 40, y + 29, x + w - 14, y + 30, 0xc3b496U, 256U); /* a ruled line */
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

/* A hub with its teeth and the tape wound round it: `wound` of 256 full. */
static void si_reel(int x, int y, int turn, int wound) {
    ink_disc((float)x, (float)y, (float)(15 + 12 * wound / 256), 0x3b2418U);
    ink_disc((float)x, (float)y, 14.0f, 0xf2eee2U);
    ink_disc((float)x, (float)y, 9.0f, 0x100d0bU);
    for (int k = 0; k < 6; k++) {
        int a = turn + k * 65536 / 6;
        fk_line(x + fk_cos(a) * 10 / 32768, y + fk_sin(a) * 10 / 32768,
                x + fk_cos(a) * 5 / 32768, y + fk_sin(a) * 5 / 32768, 3, 0xf2eee2U);
    }
}

/* A cassette with its label striped in the row's colour; the reels stand where
 * the presses so far have left them, and the tape has crossed from one to the
 * other by as far as the list is read. */
static void si_cassette(const struct fk *s, int x, int y, int list, u32 hue, const char *name) {
    const u32 *shell = list ? si_cassette_list : si_cassette_home;
    int pw = list ? SI_CASSETTE_LIST_W : SI_CASSETTE_HOME_W;
    int ph = list ? SI_CASSETTE_LIST_H : SI_CASSETTE_HOME_H;
    int w = pw - 12, h = ph - 14;
    ink_fill(x + 13, y + 49, x + w - 13, y + h - 38, hue, 256U);
    ink_fill(x + 13, y + 49, x + w - 13, y + 52, ink_mix(hue, 0xffffffU, 90U), 256U);
    fk_part(x, y, shell, pw, ph);
    (void)fk_text_c(&siskin_text, x + w / 2, y + 29, name, INK_TEXT, w - 60);
    int cy = y + 84, turn = ((int)s->sel * 256 - s->off) * 24;
    int read = s->count > 1U ? (int)(s->sel * 256U / (s->count - 1U)) : 0;
    si_reel(x + w / 2 - 74, cy, turn, 256 - read);
    si_reel(x + w / 2 + 74, cy, turn * 5 / 4, read);
}

/* The shelf's wood: boards with their grain, painted once and kept. */
static void si_wood(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (painted) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    for (int y = 0; y < FH; y++) {
        u32 *out = ink_to + y * ink_w;
        for (int x = 0; x < FW; x++) {
            u32 board = (u32)x / 180U;
            u32 h = (board * 977U + (u32)(y + fk_sin((x + (int)board * 131) * 260) / 6000) / 3U) * 2654435761U;
            int grain = (int)(h >> 27) - 16;
            int tone = 58 + grain / 2 - y * 14 / FH;
            if (x % 180 < 2) tone -= 22;
            out[x] = (u32)tone << 16 | (u32)(tone * 3 / 4) << 8 | (u32)(tone * 5 / 9);
        }
    }
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = 1;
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
    si_wood();
    si_stack(s, 24, 370, 44);
    if (!s->count || !fk_row(s->sel, &row)) return;
    int x = 462, w = FW - x - 14;
    si_cassette(s, x, 68, 0, fk_hue(s->sel, si_hues, 9U), row.name);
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
    si_wood();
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
    si_cassette(s, x + 20, 286, 1, fk_hue(s->sel, si_hues, 9U), row.name);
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
    si_wood();
    ink_fill(0, 0, FW, 50, SI_DARK, 256U);
    for (int k = -3; k <= 3; k++) ink_box(24, 196 + k * SI_PITCH, 394, 232 + k * SI_PITCH, 5, INK_TEXT);
}
