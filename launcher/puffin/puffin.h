/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Puffin: the menu as little things on a floor of tiles (apps/puffin/README.md).
 * Home is the floor, and a red pointer hops from tile to tile with the D-pad. A
 * list of games is a stair of books, the chosen one pulled out, beside a card with
 * what is known; any other list is books with their names on the spines. Nothing moves at rest. */

#define INK_PAPER 0xffe8d6U
#define INK_TEXT 0x3d2b56U
#define INK_SOFT 0x6e5d86U
#define INK_BACK 0xffffffU
#define INK_HUE 0xef476fU
#define LK_MS 150U
#define LK_RADIUS 10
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
#define PF_LILAC 0xcdb4dbU
#define PF_MINT 0xd8f3dcU
#define PF_RED 0xe63946U
#define PF_TEAL 0x52796fU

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

/* A thing standing at (x,y) on Home's floor, in its big pixels. */
static void pf_put(int x, int y, u32 which, int big) {
    int half = (big ? PF_BIG : PF_SMALL) / 2, foot = big ? PF_BIG_FOOT : PF_SMALL_FOOT;
    x = (x - half) / PF_PX * PF_PX + half, y = (y - foot) / PF_PX * PF_PX + foot;
    if (big) fk_part(x - PF_BIG / 2, y - PF_BIG_FOOT, pf_big[which], PF_BIG, PF_BIG);
    else fk_part(x - PF_SMALL / 2, y - PF_SMALL_FOOT, pf_small[which], PF_SMALL, PF_SMALL);
}

/* A tile w wide, its top's middle at (x,y). */
static void pf_tile(int x, int y, int w, u32 top) {
    int h = w / 4, half = w / 2, deep = 15;
    int face[4][2] = {{x, y - h}, {x + half, y}, {x, y + h}, {x - half, y}};
    int l[4][2] = {{x - half, y}, {x, y + h}, {x, y + h + deep}, {x - half, y + deep}};
    int r[4][2] = {{x, y + h}, {x + half, y}, {x + half, y + deep}, {x, y + h + deep}};
    fk_poly(l, 4, 0xa98cc0U, 256U);
    fk_poly(r, 4, 0x9276abU, 256U);
    fk_poly(face, 4, top, 256U);
    fn_line(x - half + 1, y, x, y + h, ink_mix(top, 0xffffffU, 110U), 256U);
    fn_line(x, y + h, x + half - 1, y, ink_mix(top, 0xffffffU, 70U), 256U);
}

static void pf_flat(u32 tone) {
    for (int i = 0; i < FW * FH; i++) ink_to[i] = 0xff000000U | tone;
}

static void pf_home(const struct fk *s) {
    char words[96], line[96], behind[5][48];
    struct fk_row row;
    pf_flat(INK_PAPER);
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
    for (int i = 0; i < n; i++) pf_tile(PF_X(i), PF_Y(i), w * 12 / 13, i == (int)s->sel ? PF_GOLD : PF_LILAC);
    /* The things, the furthest first. */
    for (int depth = 0; depth < k - 1; depth++)
        for (int r = 0; r < rows; r++) {
            int c = depth - r, i = r * cols + c;
            if (c < 0 || c >= cols || i >= n || !fk_row((u32)i, &row)) continue;
            int up = i == (int)s->sel ? 9 * s->t / 256 : 0;
            pf_put(PF_X(i), PF_Y(i) - up, pf_thing(row.icon), big);
        }
    /* The pointer, over everything: it hops from the tile it was on. */
    static int from, to, count;
    if (count != n) count = n, from = to = (int)s->sel;
    if (to != (int)s->sel) from = to, to = (int)s->sel;
    int t = s->t < 256 ? s->t : 256;
    int x = PF_X(from) + (PF_X(to) - PF_X(from)) * t / 256;
    int y = PF_Y(from) + (PF_Y(to) - PF_Y(from)) * t / 256;
    y -= (big ? 84 : 64) + t * (256 - t) / 341;
    if (y < 24) y = 24;
    int arrow[3][2] = {{x, y}, {x - 12, y - 21}, {x + 12, y - 21}};
    fk_poly(arrow, 3, PF_RED, 256U);
#undef PF_X
#undef PF_Y
    if (!fk_row(s->sel, &row)) return;
    int right = ink_status(FW - 18, 31, INK_TEXT);
    int room = right - 80 < 228 ? right - 80 : 228;
    u32 length = 0U, under = fk_behind(s->sel, behind, 5U);
    for (u32 i = 0U; i < under; i++) {
        for (const char *c = i ? ", " : ""; *c && length + 1U < sizeof(words); c++) words[length++] = *c;
        for (const char *c = behind[i]; *c && length + 1U < sizeof(words); c++) words[length++] = *c;
    }
    words[length] = 0;
    const char *sub = under ? words : row.value;
    /* What is under the tile, on two lines at most, broken at a space. */
    char second[96];
    second[0] = 0;
    if (ink_width(&puffin_note, sub) > 224)
        for (int cut = (int)string_length(sub) - 1; cut > 0; cut--) {
            if (sub[cut] != ' ') continue;
            u32 n = 0U;
            for (; n < (u32)cut; n++) line[n] = sub[n];
            line[n] = 0;
            if (ink_width(&puffin_note, line) > 224) continue;
            for (n = 0U; sub[cut + 1 + n] && n + 1U < sizeof(second); n++) second[n] = sub[cut + 1 + n];
            second[n] = 0;
            sub = line;
            break;
        }
    int width = ink_width(&puffin_title, row.name);
    if (ink_width(&puffin_note, sub) > width) width = ink_width(&puffin_note, sub);
    if (ink_width(&puffin_note, second) > width) width = ink_width(&puffin_note, second);
    if (width < 222) width = 222;
    if (width > room) width = room;
    ink_box(18, 18, 18 + width + 36, second[0] ? 116 : sub[0] ? 96 : 72, 18, INK_TEXT);
    (void)ink_text(&puffin_title, 36, 45, row.name, INK_BACK, width);
    if (sub[0]) (void)ink_text(&puffin_note, 36, 76, sub, 0xe7d8ffU, width);
    if (second[0]) (void)ink_text(&puffin_note, 36, 97, second, 0xe7d8ffU, width);
}

/* A book lying on the stair: 132 wide, 27 thick, its foot's middle at (x,y). */
static void pf_book(int x, int y, u32 cover, u32 edge) {
    int w = 66, q = 33, h = 27;
    int l[4][2] = {{x - w, y - h}, {x, y - h + q}, {x, y + q}, {x - w, y}};
    int r[4][2] = {{x, y - h + q}, {x + w, y - h}, {x + w, y}, {x, y + q}};
    int top[4][2] = {{x, y - h - q}, {x + w, y - h}, {x, y - h + q}, {x - w, y - h}};
    fk_poly(l, 4, cover, 256U);
    fk_poly(r, 4, 0x333333U, 256U);
    fk_poly(top, 4, edge, 256U);
}

/* A book seen from its spine, for a list that is not games: its front at (x,y). */
static void pf_slab(int x, int y, int w, int h, u32 face, u32 cover) {
    int top[4][2] = {{x, y}, {x + 10, y - 8}, {x + w + 10, y - 8}, {x + w, y}};
    int side[4][2] = {{x + w, y}, {x + w + 10, y - 8}, {x + w + 10, y + h - 8}, {x + w, y + h}};
    ink_fill(x + 6, y + h, x + w + 6, y + h + 4, 0x3d2b56U, 40U);
    ink_fill(x + 12, y + h + 4, x + w + 4, y + h + 8, 0x3d2b56U, 20U);
    fk_poly(top, 4, ink_mix(face, 0xffffffU, 120U), 256U);
    fk_poly(side, 4, ink_mix(face, 0x3d2b56U, 90U), 256U);
    fk_gradient(x, y, x + w, y + h, ink_mix(face, 0xffffffU, 46U), ink_mix(face, 0x3d2b56U, 16U));
    ink_fill(x, y, x + 12, y + h, cover, 256U);
    ink_fill(x, y, x + w, y + 2, 0xffffffU, 170U);
    ink_fill(x, y + h - 2, x + w, y + h, 0x3d2b56U, 50U);
}

#define PF_SPINES 7
static void pf_spines(const struct fk *s, const u32 (*covers)[2]) {
    struct fk_row row;
    int most = ((int)s->count - PF_SPINES) * 256;
    int pos = (int)s->sel * 256 + s->off, base = pos - 3 * 256;
    if (base > most) base = most;
    if (base < 0) base = 0;
    for (int i = base / 256; i <= base / 256 + PF_SPINES && i < (int)s->count; i++) {
        if (i < 0 || !fk_row((u32)i, &row)) continue;
        int k = i * 256 - base, d = i * 256 - pos;
        int out = d < 0 ? 256 + d : 256 - d;
        if (out < 0) out = 0;
        if (k > (PF_SPINES - 1) * 256 + 128) continue;
        int x = 14 + (6 * k + 48 * out) / 256, y = 66 + (52 * k - 4 * out) / 256;
        u32 face = covers[i % 8][1];
        pf_slab(x, y, FW - 336 - 116, 42, face, covers[i % 8][0]);
        int end = x + FW - 336 - 128, middle = y + 21;
        if (row.star) ink_icon(end - 9, middle, XI_STAR, 18, INK_TEXT), end -= 26;
        if (row.value[0]) end = fk_text_r(&puffin_note, end, middle, row.value, INK_TEXT, 130) - 10;
        (void)ink_text(&puffin_text, x + 24, middle, row.name, row.muted ? INK_SOFT : INK_TEXT,
                       end - x - 24);
    }
}

static void pf_stair(const struct fk *s, const u32 (*covers)[2]) {
    int move = (FW - 720) / 4;
    /* Where the chosen book is, and the first one on the stair, both in 1/256. */
    int pos = (int)s->sel * 256 + s->off;
    int base = pos - 3 * 256, most = ((int)s->count - 8) * 256;
    if (base > most) base = most;
    if (base < 0) base = 0;
    for (int i = base / 256 + 8; i >= base / 256; i--) {
        if (i >= (int)s->count) continue;
        int k = i * 256 - base, p = pos - base, d = i * 256 - pos;
        int out = d < 0 ? 256 + d : 256 - d;
        if (out < 0) out = 0;
        int x = 120 + move + (33 * k - 12 * p + 78 * out) / 256;
        int y = 174 + (33 * k - 9 * p - 6 * out) / 256;
        if (k > 7 * 256 + 128) continue;
        pf_book(x, y, covers[i % 8][0], covers[i % 8][1]);
    }
}

static void pf_list(const struct fk *s) {
    static const u32 covers[8][2] = {{0x3f7d52U, 0xd9e8a0U}, {0x1f6fa8U, 0xffd36bU}, {0x6a4c93U, 0xf4d8ffU},
                                    {0xa83b2cU, 0xffcf9eU}, {0x1d2b53U, 0x8fd3ffU}, {0xd9822bU, 0xfff1c9U},
                                    {0xc2457aU, 0xffd6e8U}, {0x4a4a4aU, 0xff8a3dU}};
    char behind[6][48], words[96], line[96];
    struct fk_row row;
    struct fk_game game;
    pf_flat(PF_MINT);
    int right = ink_status(FW - 18, 24, INK_TEXT);
    (void)ink_text(&puffin_title, 18, 26, ink_place(s->root, words, sizeof(words)), INK_TEXT,
                   (right < FW - 336 ? right : FW - 336) - 30);
    if (!s->count) return;
    /* Games lie on the sketch's stair and are named on the card; any other list
     * shows its names on the books' spines. */
    if (fk_row(0U, &row) && !row.game) pf_spines(s, covers);
    else pf_stair(s, covers);
    if (!fk_row(s->sel, &row)) return;
    int x = FW - 336, w = 312, y = 262, room = w - 36;
    ink_box(x, 46, x + w, FH - 6, 24, INK_BACK);
    if (!fk_art(x + 18, 64, w - 36, 168)) {
        pf_tile(x + w / 2, 190, 150, PF_LILAC);
        fk_part(x + w / 2 - PF_CARD / 2, 190 - PF_CARD_FOOT, pf_card[pf_thing(row.icon)], PF_CARD, PF_CARD);
    }
    (void)ink_text(&puffin_title, x + 18, y, row.name, 0x22333bU, room);
    if (fk_game(&game)) {
        (void)ink_text(&puffin_text, x + 18, y += 38,
                       join_facts(line, sizeof(line), game.system, " \xc2\xb7 ", game.year), 0x22333bU, room);
        const char *players = game.players[0] ? ink_note(game.players, words, sizeof(words)) : "";
        (void)ink_text(&puffin_text, x + 18, y += 31,
                       join_facts(line, sizeof(line), game.genre, " \xc2\xb7 ", players), 0x22333bU, room);
        if (game.maker[0]) (void)ink_text(&puffin_text, x + 18, y += 42, game.maker, PF_TEAL, room);
    } else if (row.value[0]) {
        (void)ink_text(&puffin_title, x + 18, y + 44, row.value, PF_TEAL, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 5U);
        for (u32 i = 0U; i < n; i++)
            (void)ink_text(&puffin_text, x + 18, y += 30, behind[i], PF_TEAL, room);
    }
    if (row.star) ink_icon(x + w - 28, FH - 30, XI_STAR, 20, PF_RED);
}

/* The hints stand on the screen's own colour, nothing under them. */
static void ink_own_foot(void) {
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, view == VIEW_MENU && !menu_page ? INK_PAPER : PF_MINT, 256U);
}

static void lk_draw(const struct fk *s) {
    if (s->home) pf_home(s);
    else pf_list(s);
}

static void lk_start(void) {
    pf_flat(INK_PAPER);
    for (int depth = 0; depth < 5; depth++)
        for (int r = 0; r < 3; r++) {
            int c = depth - r;
            if (c >= 0 && c < 3) pf_tile(FW / 2 + (c - r) * 85, 180 + (c + r) * 42, 156, PF_LILAC);
        }
}
