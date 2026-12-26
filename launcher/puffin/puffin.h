/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Puffin: the menu as little things on a floor of tiles (apps/puffin/README.md).
 * Home is the floor, and a red pointer hops from tile to tile with the D-pad. A
 * list is a shelf of thick slabs, the chosen one pulled out, beside a card with
 * what is known. Nothing moves at rest. */

#define INK_PAPER 0xffe8d6U
#define INK_TEXT 0x3d2b56U
#define INK_SOFT 0x6e5d86U
#define INK_BACK 0xffffffU
#define INK_HUE 0xef476fU
#define LK_MS 150U
#define LK_RADIUS 10
/* The hints stand on the front edge of the floor, a row of small tiles. */
#define INK_OWN_FOOT
#define FOOT_WORD 0x3d2b56U
#define FOOT_DISC 0x3d2b56U
#define FOOT_LETTER 0xfff4e8U
#define FOOT_TEXT 0x3d2b56U
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"
#include "parts.generated.h" /* the little things */

#define PF_GOLD 0xffd166U
#define PF_ROWS 6

/* parts.py's order. */
enum { PF_HANDHELD, PF_RECORD, PF_BOOKS, PF_TV, PF_BRUSHES, PF_TOOLBOX, PF_CLOCK, PF_MIXER, PF_DOOR,
       PF_LENS, PF_STAR, PF_CONSOLE, PF_CARTRIDGE, PF_CRATE, PF_PARCEL };

static u32 pf_thing(u32 icon) {
    switch (icon) {
    case XI_PLAY: return PF_HANDHELD;
    case XI_LISTEN: case XI_SONG: return PF_RECORD;
    case XI_READ: case XI_PAGE: return PF_BOOKS;
    case XI_WATCH: case XI_SCREEN: return PF_TV;
    case XI_CREATE: case XI_PALETTE: return PF_BRUSHES;
    case XI_TOOLS: case XI_WRENCH: return PF_TOOLBOX;
    case XI_CLOCK: return PF_CLOCK;
    case XI_SLIDERS: return PF_MIXER;
    case XI_POWER: case XI_MOON: case XI_RESTART: return PF_DOOR;
    case XI_SEARCH: return PF_LENS;
    case XI_STAR: return PF_STAR;
    case XI_SYSTEM: return PF_CONSOLE;
    case XI_GAME: return PF_CARTRIDGE;
    case XI_FOLDER: case XI_STACK: case XI_CARD: return PF_CRATE;
    default: return PF_PARCEL;
    }
}

static u32 pf_columns_for(u32 count) {
    return count <= 4U ? 2U : count <= 9U ? 3U : count <= 16U ? 4U : 5U;
}

static u32 lk_columns(void) {
    return view == VIEW_MENU && !menu_page ? pf_columns_for(current_count()) : 0U;
}

/* A thing standing at (x,y) on the floor. */
static void pf_put(int x, int y, u32 which, int big) {
    if (big) fk_part(x - PF_BIG / 2, y - PF_BIG_FOOT, pf_big[which], PF_BIG, PF_BIG);
    else fk_part(x - PF_SMALL / 2, y - PF_SMALL_FOOT, pf_small[which], PF_SMALL, PF_SMALL);
}

/* A tile w wide, its top's middle at (x,y), `deep` thick. */
static void pf_tile(int x, int y, int w, int deep, u32 top, u32 left, u32 right) {
    int h = w / 4, half = w / 2;
    int face[4][2] = {{x, y - h}, {x + half, y}, {x, y + h}, {x - half, y}};
    int l[4][2] = {{x - half, y}, {x, y + h}, {x, y + h + deep}, {x - half, y + deep}};
    int r[4][2] = {{x, y + h}, {x + half, y}, {x + half, y + deep}, {x, y + h + deep}};
    fk_poly(l, 4, left, 256U);
    fk_poly(r, 4, right, 256U);
    fk_poly(face, 4, top, 256U);
    /* A glaze: lighter toward the lamp, with a set-in line round it. */
    int lit[4][2] = {{x, y - h}, {x + half / 5, y - h * 4 / 5}, {x - half * 3 / 5, y}, {x - half, y}};
    fk_poly(lit, 4, 0xffffffU, 46U);
    u32 line = ink_mix(top, 0x3d2b56U, 44U);
    int in = w / 10;
    fn_line(x - half + in, y, x, y + h - in / 2, ink_mix(top, 0xffffffU, 130U), 256U);
    fn_line(x, y + h - in / 2, x + half - in, y, ink_mix(top, 0xffffffU, 130U), 256U);
    fn_line(x - half + in, y, x, y - h + in / 2, line, 256U);
    fn_line(x, y - h + in / 2, x + half - in, y, line, 256U);
    fn_line(x - half + 2, y, x, y - h + 1, ink_mix(top, 0xffffffU, 150U), 256U);
    fn_line(x, y - h + 1, x + half - 2, y, ink_mix(top, 0xffffffU, 90U), 256U);
    fn_line(x, y + h + 1, x, y + h + deep - 1, ink_mix(left, 0xffffffU, 80U), 256U);
}

/* The room: a lit wall running into the floor's faint tiling. Painted once. */
static void pf_room(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (painted) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    fk_gradient(0, 0, FW, FH, 0xfff1e4U, 0xf8d9c4U);
    for (int k = -12; k < 24; k++) { /* the grout, seen from the same corner */
        fn_line(k * 90 - 20, 90, k * 90 - 20 + (FH - 90) * 2, FH, 0xefc9b4U, 256U);
        fn_line(k * 90 + 20, 90, k * 90 + 20 - (FH - 90) * 2, FH, 0xefc9b4U, 256U);
    }
    for (int y = 90; y < 200; y++) /* far off, it fades into the wall */
        ink_fill(0, y, FW, y + 1, 0xfdead9U, (u32)(200 - y) * 256U / 110U);
    fn_grain(0, 0, FW, FH, 3);
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = 1;
}

static void pf_home(const struct fk *s) {
    char words[96];
    struct fk_row row;
    pf_room();
    if (!s->count) return;
    int n = (int)s->count, cols = (int)pf_columns_for(s->count), rows = (n + cols - 1) / cols;
    int k = cols + rows;
    int big = n <= 12;
    int tall = big ? PF_BIG_FOOT : PF_SMALL_FOOT;
    int w = (FW - 30) * 2 / k;
    int fit = (FH - 70 - tall - 14) * 4 / k;
    if (fit < w) w = fit;
    if (w > 170) w = 170;
    w &= ~3;
    int ox = FW / 2 - (cols - rows) * w / 4;
    int oy = 56 + (FH - 56 - (tall + 14 + (k - 2) * w / 4 + w / 4)) / 2 + tall;
#define PF_X(i) (ox + ((i) % cols - (i) / cols) * w / 2)
#define PF_Y(i) (oy + ((i) % cols + (i) / cols) * w / 4)
    /* The shade the raised floor throws on the room's. */
    for (int i = 0; i < n; i++) {
        int x = PF_X(i) + 10, y = PF_Y(i) + 24, half = w / 2, h = w / 4;
        int p[4][2] = {{x, y - h}, {x + half, y}, {x, y + h}, {x - half, y}};
        fk_poly(p, 4, 0x7a4a5aU, 26U);
    }
    /* Back to front: every tile and its thing, the furthest first. */
    for (int depth = 0; depth < k - 1; depth++)
        for (int r = 0; r < rows; r++) {
            int c = depth - r, i = r * cols + c, on = i == (int)s->sel;
            if (c < 0 || c >= cols || i >= n || !fk_row((u32)i, &row)) continue;
            int up = on ? 12 * s->t / 256 : 0;
            pf_tile(PF_X(i), PF_Y(i) - up, w - 6, 14 + up, on ? PF_GOLD : 0xcdb4dbU,
                    on ? 0xd9a93fU : 0xa98cc0U, on ? 0xb88a2bU : 0x9276abU);
            pf_put(PF_X(i), PF_Y(i) - up, pf_thing(row.icon), big);
        }
    /* The pointer, over everything: it hops from the tile it was on. */
    static int from, to, count;
    if (count != n) count = n, from = to = (int)s->sel;
    if (to != (int)s->sel) from = to, to = (int)s->sel;
    int t = s->t < 256 ? s->t : 256;
    int x = PF_X(from) + (PF_X(to) - PF_X(from)) * t / 256;
    int y = PF_Y(from) + (PF_Y(to) - PF_Y(from)) * t / 256;
    y -= tall - 10 + 4 * t * (256 - t) / 1600;
    if (y < 58) y = 58;
    int under[3][2] = {{x + 3, y + 14}, {x - 8, y - 4}, {x + 14, y - 4}};
    fk_poly(under, 3, 0x3d2b56U, 50U);
    int arrow[3][2] = {{x, y + 10}, {x - 11, y - 8}, {x + 11, y - 8}};
    fk_poly(arrow, 3, INK_HUE, 256U);
    int glint[3][2] = {{x - 8, y - 6}, {x - 1, y - 6}, {x - 1, y + 5}};
    fk_poly(glint, 3, 0xffffffU, 80U);
    fk_line(x - 10, y - 8, x + 10, y - 8, 3, 0xff8fa8U);
#undef PF_X
#undef PF_Y
    if (!fk_row(s->sel, &row)) return;
    int right = ink_status(FW - 16, 28, INK_TEXT);
    int width = ink_width(&puffin_title, row.name);
    if (width > right - 70) width = right - 70;
    ink_box(12, 8, 12 + width + 28, 50, 10, INK_TEXT);
    (void)ink_text(&puffin_title, 26, 29, row.name, INK_BACK, right - 70);
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    (void)ink_text(&puffin_note, 18, 68, words, INK_SOFT, 90);
}

/* A slab seen a little from above and from the right: its front at (x,y). */
static void pf_slab(int x, int y, int w, int h, u32 face) {
    int top[4][2] = {{x, y}, {x + 10, y - 8}, {x + w + 10, y - 8}, {x + w, y}};
    int side[4][2] = {{x + w, y}, {x + w + 10, y - 8}, {x + w + 10, y + h - 8}, {x + w, y + h}};
    ink_fill(x + 6, y + h, x + w + 6, y + h + 4, 0x3d2b56U, 40U);
    ink_fill(x + 12, y + h + 4, x + w + 4, y + h + 8, 0x3d2b56U, 20U);
    fk_poly(top, 4, ink_mix(face, 0xffffffU, 120U), 256U);
    fk_poly(side, 4, ink_mix(face, 0x3d2b56U, 90U), 256U);
    fk_gradient(x, y, x + w, y + h, ink_mix(face, 0xffffffU, 46U), ink_mix(face, 0x3d2b56U, 16U));
    ink_fill(x, y, x + w, y + 2, 0xffffffU, 170U);
    ink_fill(x, y + h - 2, x + w, y + h, 0x3d2b56U, 50U);
    ink_fill(x + 6, y + 6, x + 9, y + h - 6, 0xffffffU, 150U);
}

static void pf_list(const struct fk *s) {
    static const u32 hues[] = {0xf4a6b8U, 0x9fd8cbU, 0xf9d56eU, 0xb8c0ffU, 0xffb38aU, 0xb6e2a1U};
    char behind[9][48], words[96];
    struct fk_row row;
    struct fk_game game;
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (!painted) {
        fk_gradient(0, 0, FW, FH, 0xe2f7e5U, 0xacdfbeU);
        for (int y = 56; y < FH; y += 30) /* the wall's little tiles */
            for (int x = y % 60 == 26 ? 15 : 0; x < FW; x += 30) ink_fill(x, y, x + 2, y + 2, 0xffffffU, 110U);
        fn_grain(0, 0, FW, FH, 3);
        for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
        painted = 1;
    } else
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
    int right = ink_status(FW - 16, 28, INK_TEXT);
    (void)ink_text(&puffin_title, 16, 29, ink_place(s->root, words, sizeof(words)), INK_TEXT,
                   right - 40);
    if (!s->count) return;
    int first = (int)s->sel - PF_ROWS / 2;
    if (first > (int)s->count - PF_ROWS) first = (int)s->count - PF_ROWS;
    if (first < 0) first = 0;
    for (int k = 0; k < PF_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 66 + k * 60, on = first + k == (int)s->sel;
        int x = on ? 14 + 20 * s->t / 256 : 14;
        pf_slab(x, y, 350, 46, on ? PF_GOLD : hues[(u32)(first + k) % 6U]);
        int end = x + 336, middle = y + 23;
        if (row.star) ink_icon(end - 9, middle, XI_STAR, 18, INK_TEXT), end -= 26;
        if (row.value[0]) end = fk_text_r(&puffin_note, end, middle, row.value, INK_TEXT, 170) - 10;
        else if (row.leads) end = fk_text_r(&puffin_text, end, middle, ">", INK_TEXT, 20) - 8;
        (void)ink_text(&puffin_text, x + 16, middle, row.name, row.muted ? INK_SOFT : INK_TEXT,
                       end - x - 16);
    }
    if (!fk_row(s->sel, &row)) return;
    int x = 406, w = FW - x - 16;
    ink_box(x + 8, 62, x + w + 8, FH - 2, 18, 0x9ed0b0U);
    ink_box(x + 4, 56, x + w + 4, FH - 8, 16, 0x7fb896U);
    ink_box(x, 52, x + w, FH - 12, 16, INK_BACK);
    ink_box(x + 10, 60, x + w - 10, 236, 10, 0xf6ecf8U);
    int y = 250, room = w - 30;
    if (!fk_art(x + 14, 64, w - 28, 168)) {
        pf_tile(x + w / 2, 180, 150, 12, 0xcdb4dbU, 0xa98cc0U, 0x9276abU);
        pf_put(x + w / 2, 180, pf_thing(row.icon), 1);
    }
    (void)ink_text(&puffin_text, x + 15, y, row.name, INK_TEXT, room);
    if (fk_game(&game)) {
        char line[64];
        (void)ink_text(&puffin_note, x + 15, y += 32,
                       join_facts(line, sizeof(line), game.year, "  ", game.genre), INK_TEXT, room);
        (void)ink_text(&puffin_note, x + 15, y += 24, game.system, INK_SOFT, room);
        if (game.maker[0]) (void)ink_text(&puffin_note, x + 15, y += 24, game.maker, INK_SOFT, room);
        if (game.players[0])
            (void)ink_text(&puffin_note, x + 15, y += 24, ink_note(game.players, words, sizeof(words)),
                           INK_SOFT, room);
    } else if (row.value[0]) {
        (void)ink_text(&puffin_title, x + 15, y + 46, row.value, INK_TEXT, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 5U);
        for (u32 i = 0U; i < n; i++)
            (void)ink_text(&puffin_note, x + 15, y += 26, behind[i], INK_SOFT, room);
    }
}

static void ink_own_foot(void) {
    int h = INK_SH - INK_FOOT;
    ink_fill(0, 0, INK_SW, h, 0xcdb4dbU, 256U);
    ink_fill(0, 0, INK_SW, 2, 0xffffffU, 200U);
    for (int x = 0; x < INK_SW; x += 48) {
        ink_fill(x, 2, x + 46, 8, 0xe2d0ecU, 256U);
        ink_fill(x + 46, 0, x + 48, 8, 0x9276abU, 150U);
    }
    ink_fill(0, 8, INK_SW, 10, 0x9276abU, 150U);
}

static void lk_draw(const struct fk *s) {
    if (s->home) pf_home(s);
    else pf_list(s);
}

static void lk_start(void) {
    pf_room();
    for (int depth = 0; depth < 5; depth++)
        for (int r = 0; r < 3; r++) {
            int c = depth - r;
            if (c < 0 || c >= 3) continue;
            pf_tile(FW / 2 + (c - r) * 85, 160 + (c + r) * 42, 164, 14, 0xcdb4dbU, 0xa98cc0U, 0x9276abU);
        }
}
