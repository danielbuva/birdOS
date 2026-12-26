/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Oriole: the menu as a card catalog drawer (apps/oriole/README.md). Tabbed
 * index cards stand one behind another; the chosen one stands up out of the
 * drawer with what is known typed on it. Nothing moves at rest. */

#define INK_PAPER 0xf3ead0U
#define INK_TEXT 0x2b1d10U
#define INK_SOFT 0x6b5a3aU
#define INK_BACK 0xfff8e4U
#define INK_HUE 0xc0453cU
#define LK_MS 110U
#define LK_RADIUS 4
/* The hints stand on the front of the drawer. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf6ead0U
#define FOOT_DISC 0xd9b56cU
#define FOOT_LETTER 0x2b1d10U
#define FOOT_TEXT 0xf6ead0U
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"

#define OR_WOOD 0x6b4a2fU
#define OR_DEEP 0x3f2a19U
#define OR_TAB 0xe9dcb8U
#define OR_EDGE 0xb59f72U
#define OR_BLUE 0x9fb4c9U
#define OR_TOP 128          /* the chosen card's top */
#define OR_NEXT 344         /* the first card in front of it */

/* Oak: long figure running across, pores, and each plank its own shade. */
static void or_wood(int x0, int y0, int x1, int y1, u32 tone, u32 seed) {
    for (int y = y0; y < y1; y++) {
        u32 *out = ink_to + y * ink_w;
        if ((y - y0) & 1) { /* every other row is the one above */
            for (int x = x0; x < x1; x++) out[x] = out[x - ink_w];
            continue;
        }
        /* The figure runs along the plank: worked out once for every four pixels. */
        for (int x = x0; x < x1; x += 4) {
            int wave = y * 6 + fk_sin((x + (int)seed) * 170) / 1100 + fk_sin((x * 2 + y * 13) * 55) / 3000;
            int ring = (wave % 38 + 38) % 38;
            int by = (int)(fn_noise((u32)x / 4U, (u32)y) % 11U) - 5 - (ring < 6 ? 12 - ring * 2 : 0);
            u32 made = ink_mix(tone, by < 0 ? 0x000000U : 0xffe0b0U, (u32)(by < 0 ? -by : by) * 4U);
            for (int k = x; k < x + 4 && k < x1; k++) out[k] = made;
        }
    }
}

/* Brass, rounded: bright along the top, deep toward the foot. */
static void or_brass(int x0, int y0, int x1, int y1) {
    fk_gradient(x0, y0, x1, y1, 0xf2d796U, 0x96732fU);
    fn_bevel(x0, y0, x1, y1, 2, 0xfff0c4U, 0x5a421aU, 230U);
}

static void or_screw(float x, float y) {
    ink_disc(x, y, 4.0f, 0x5a421aU);
    ink_disc(x - 0.6f, y - 0.6f, 2.8f, 0xe9cc8cU);
    ink_segment(x - 2.0f, y + 1.5f, x + 2.0f, y - 1.5f, 0.7f, 0x5a421aU);
}

static void or_drawer(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (painted) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    or_wood(0, 0, FW, FH, OR_WOOD, 0U);
    fn_bevel(0, 0, FW, FH, 3, 0xc99a6aU, 0x2a1a0eU, 200U);
    ink_box(28, 16, FW - 28, FH, 8, 0x241509U);
    or_wood(32, 20, FW - 32, FH, OR_DEEP, 411U);
    for (int k = 0; k < 14; k++) { /* the inside, darker against its walls */
        ink_fill(32 + k, 20, 33 + k, FH, 0x000000U, (u32)(14 - k) * 9U);
        ink_fill(FW - 33 - k, 20, FW - 32 - k, FH, 0x000000U, (u32)(14 - k) * 9U);
        ink_fill(32, 20 + k, FW - 32, 21 + k, 0x000000U, (u32)(14 - k) * 11U);
    }
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = 1;
}

/* Card stock: fibres, a few brown freckles of age, and the edges handled most
 * gone darker. Made once; every card is cut from it. */
#define OR_SHEET_H (FH - 20)
static const u32 *or_paper(void) {
    static u32 sheet[(FW - 108) * OR_SHEET_H] __attribute__((aligned(16)));
    static int painted;
    if (!painted) {
        u32 *to = ink_to;
        int tw = ink_w, th = ink_h, w = FW - 108;
        ink_into(sheet, w, OR_SHEET_H);
        ink_fill(0, 0, w, OR_SHEET_H, INK_PAPER, 256U);
        fn_grain(0, 0, w, OR_SHEET_H, 7);
        for (int k = 0; k < 700; k++) { /* fibres */
            u32 n = fn_noise((u32)k, 3U), m = fn_noise((u32)k, 8U), o = fn_noise((u32)k, 15U);
            int x = (int)((n * 31U + o) % (u32)(w - 6)), y = (int)((m * 13U + o) % (OR_SHEET_H - 3));
            ink_fill(x, y, x + 2 + (int)(o % 4U), y + 1, o & 1U ? 0x8a6f44U : 0xfffdf4U, 70U);
        }
        for (int k = 0; k < 14; k++) {
            u32 n = fn_noise((u32)k, 51U), m = fn_noise((u32)k, 67U);
            ink_disc((float)(n * 19U % (u32)w), (float)(m % OR_SHEET_H), 0.8f + (float)(n % 3U) * 0.6f,
                     0xc9a874U);
        }
        for (int k = 0; k < 16; k++) {
            ink_fill(k, 0, k + 1, OR_SHEET_H, 0x8a6a35U, (u32)(16 - k) * 5U);
            ink_fill(w - 1 - k, 0, w - k, OR_SHEET_H, 0x8a6a35U, (u32)(16 - k) * 5U);
        }
        ink_into(to, tw, th);
        painted = 1;
    }
    return sheet;
}

/* A card with its tab; the tabs step across in threes, as in a real drawer. */
static void or_card(int y, int tall, int at, const char *name) {
    int tab = 66 + (((at % 3) + 3) % 3) * 196;
    /* The shade it casts on what stands behind. */
    for (int k = 1; k <= 8; k++) ink_fill(54, y - k, FW - 54, y - k + 1, 0x000000U, (u32)(9 - k) * 9U);
    ink_box(tab, y - 28, tab + 184, y + 6, 7, OR_TAB);
    ink_fill(tab + 8, y - 27, tab + 176, y - 26, 0xfff8e4U, 256U);
    ink_fill(tab + 182, y - 22, tab + 184, y, 0x8a6a35U, 130U);
    fn_grain(tab + 4, y - 26, tab + 180, y, 6);
    (void)fk_text_c(&oriole_note, tab + 92, y - 13, name, INK_TEXT, 164);
    const u32 *paper = or_paper();
    for (int row = y < 0 ? -y : 0; row < tall && row < OR_SHEET_H && y + row < ink_end; row++)
        for (int x = 0, w = FW - 108; x < w; x++) ink_to[(y + row) * ink_w + 54 + x] = paper[row * w + x];
    ink_fill(54, y, FW - 54, y + 1, 0xfffdf4U, 256U);
    ink_fill(54, y + 1, FW - 54, y + 2, OR_EDGE, 256U);
    ink_fill(54, y + tall - 1, FW - 54, y + tall, OR_EDGE, 256U);
    ink_fill(53, y, 54, y + tall, 0x000000U, 110U);
    ink_fill(FW - 54, y, FW - 53, y + tall, 0x000000U, 110U);
}

static void or_face(const struct fk *s, int y) {
    char words[128], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    char players[48];
    if (!fk_row(s->sel, &row)) return;
    int left = 82, right = FW - 82, is_game = fk_game(&game);
    int shown = 0;
    if (is_game) {
        fn_shadow(right - 164, y + 14, right + 6, y + 186, 4, 8, 100U);
        ink_fill(right - 164, y + 14, right + 6, y + 186, INK_BACK, 256U);
        shown = fk_art(right - 156, y + 20, 154, 160);
        if (!shown) ink_icon(right - 79, y + 100, row.icon, 90, OR_EDGE);
        /* Held by two paper corners. */
        int a[3][2] = {{right - 168, y + 10}, {right - 140, y + 10}, {right - 168, y + 38}};
        int b[3][2] = {{right + 10, y + 190}, {right - 18, y + 190}, {right + 10, y + 162}};
        fk_poly(a, 3, 0x3b2a18U, 235U);
        fk_poly(b, 3, 0x3b2a18U, 235U);
    }
    int room = (is_game ? right - 186 : right) - left;
    (void)ink_text(&oriole_title, left, y + 32, row.name, INK_TEXT, room);
    ink_fill(left, y + 54, left + room, y + 56, INK_HUE, 256U);
    ink_fill(left, y + 58, left + room, y + 59, INK_HUE, 110U);
    for (int k = 0; k < 5; k++)
        ink_fill(left, y + 90 + k * 28, left + room, y + 91 + k * 28, OR_BLUE, 256U);
    if (is_game) {
        const char *about[5][2] = {{"System", game.system},   {"Year", game.year},
                                   {"Kind", game.genre},     {"Maker", game.maker},
                                   {"Players", ink_note(game.players, players, sizeof(players))}};
        int line = y + 76;
        for (u32 i = 0U; i < 5U; i++)
            if (about[i][1][0]) {
                (void)ink_text(&oriole_note, left, line, about[i][0], INK_SOFT, 90);
                (void)ink_text(&oriole_text, left + 100, line, about[i][1], INK_TEXT, room - 100);
                line += 28;
            }
    } else if (row.value[0]) {
        (void)ink_text(&oriole_title, left, y + 100, row.value, INK_HUE, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 8U);
        for (u32 i = 0U; i < n; i++)
            (void)ink_text(&oriole_text, left + (int)(i / 4U) * 280, y + 76 + (int)(i % 4U) * 28,
                           behind[i], INK_TEXT, 260);
    }
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    (void)fk_text_r(&oriole_note, right, OR_NEXT - 12 + y - OR_TOP, words, INK_SOFT, 140);
    if (row.star) ink_icon(right - (is_game ? 196 : 16), y + 32, XI_STAR, 24, INK_HUE);
}

static void ink_own_foot(void) {
    int h = INK_SH - INK_FOOT;
    or_wood(0, 0, INK_SW, h, 0x5a3a22U, 233U);
    ink_fill(0, 0, INK_SW, 2, 0xc99a6aU, 256U);
    ink_fill(0, 2, INK_SW, 5, 0x000000U, 100U);
    or_brass(18, 10, 78, 32);
    ink_fill(28, 15, 68, 27, 0xfff8e4U, 256U);
    or_screw(23.0f, 21.0f);
    or_screw(73.0f, 21.0f);
}

static void lk_draw(const struct fk *s) {
    char words[96];
    int n = (int)s->count;
    or_drawer();
    u32 root = s->root;
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(root, words, sizeof(words));
    int right = ink_status(FW - 44, 40, OR_TAB);
    int name = ink_width(&oriole_title, title);
    if (name > right - 110) name = right - 110;
    or_brass(40, 20, 72 + name, 62);
    ink_fill(50, 24, 62 + name, 58, INK_BACK, 256U);
    or_screw(45.0f, 41.0f);
    or_screw((float)(67 + name), 41.0f);
    (void)ink_text(&oriole_title, 56, 41, title, INK_TEXT, right - 110);
    if (!n) return;
    /* The card that arrives rises from the pile behind or in front. */
    int rise = s->off * 40 / 256;
    /* Behind: the cards already leafed past, only their tops showing. */
    for (int k = 3; k >= 1; k--) {
        struct fk_row row;
        int i = (int)s->sel - k;
        if (s->home && n >= 7) i = (i + n) % n;
        if (i < 0 || !fk_row((u32)i, &row)) continue;
        or_card(OR_TOP - k * 14 + 4, 60, (int)s->sel - k, row.name);
    }
    struct fk_row row;
    if (!fk_row(s->sel, &row)) return;
    int top = OR_TOP + (rise < 0 ? -rise : rise / 2);
    or_card(top, OR_NEXT - OR_TOP, (int)s->sel, row.name);
    or_face(s, top);
    ink_disc((float)(FW / 2), (float)(top + OR_NEXT - OR_TOP - 6), 9.0f, 0xc9a874U);
    ink_disc((float)(FW / 2), (float)(top + OR_NEXT - OR_TOP - 5), 7.0f, 0x2a1a0eU);
    /* In front: the cards still to come. */
    for (int k = 1; k <= 2; k++) {
        int i = (int)s->sel + k;
        if (s->home && n >= 7) i = i % n;
        if (i >= n || !fk_row((u32)i, &row)) continue;
        or_card(OR_NEXT + (k - 1) * 28 + 24, FH - OR_NEXT, (int)s->sel + k, row.name);
    }
    /* The drawer's front lip with its brass pull. */
    static u32 lip[(FW - 56) * 28] __attribute__((aligned(16)));
    static int grained;
    if (!grained) {
        u32 *to = ink_to;
        int tw = ink_w, th = ink_h;
        ink_into(lip, FW - 56, 28);
        or_wood(0, 0, FW - 56, 28, 0x80592fU, 97U);
        ink_into(to, tw, th);
        grained = 1;
    }
    fn_copy(lip, FW - 56, 28, 28, FH - 28, 0);
    ink_fill(28, FH - 28, FW - 28, FH - 26, 0xd2a878U, 256U);
    or_brass(FW / 2 - 70, FH - 23, FW / 2 + 70, FH - 5);
    ink_box(FW / 2 - 40, FH - 18, FW / 2 + 40, FH - 9, 4, 0x3a2810U);
    or_screw((float)(FW / 2 - 56), (float)(FH - 14));
    or_screw((float)(FW / 2 + 56), (float)(FH - 14));
}

static void lk_start(void) {
    or_drawer();
    or_card(OR_TOP, OR_NEXT - OR_TOP, 0, "");
}
