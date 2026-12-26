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
#include "../flock/kit.h"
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
    fk_line(x - half + 2, y, x, y - h + 1, 2, ink_mix(top, 0xffffffU, 150U));
    fk_line(x, y - h + 1, x + half - 2, y, 2, ink_mix(top, 0xffffffU, 90U));
}

static void pf_home(const struct fk *s) {
    char words[96];
    struct fk_row row;
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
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
    int arrow[3][2] = {{x, y + 10}, {x - 11, y - 8}, {x + 11, y - 8}};
    fk_poly(arrow, 3, INK_HUE, 256U);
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
    fk_poly(top, 4, ink_mix(face, 0xffffffU, 120U), 256U);
    fk_poly(side, 4, ink_mix(face, 0x3d2b56U, 90U), 256U);
    ink_fill(x, y, x + w, y + h, face, 256U);
}

static void pf_list(const struct fk *s) {
    static const u32 hues[] = {0xf4a6b8U, 0x9fd8cbU, 0xf9d56eU, 0xb8c0ffU, 0xffb38aU, 0xb6e2a1U};
    char behind[9][48], words[96];
    struct fk_row row;
    struct fk_game game;
    fk_gradient(0, 0, FW, FH, 0xd8f3dcU, 0xb7e4c7U);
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
    ink_box(x + 4, 56, x + w + 4, FH - 8, 16, 0x8fc4a4U);
    ink_box(x, 52, x + w, FH - 12, 16, INK_BACK);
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

static void lk_draw(const struct fk *s) {
    if (s->home) pf_home(s);
    else pf_list(s);
}

static void lk_start(void) {
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    for (int depth = 0; depth < 5; depth++)
        for (int r = 0; r < 3; r++) {
            int c = depth - r;
            if (c < 0 || c >= 3) continue;
            pf_tile(FW / 2 + (c - r) * 85, 160 + (c + r) * 42, 164, 14, 0xcdb4dbU, 0xa98cc0U, 0x9276abU);
        }
}
