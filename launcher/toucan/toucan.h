/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Toucan: the menu as loud blocks with black lines and hard shadows
 * (apps/toucan/README.md). Home is a strict grid the D-pad walks; every name
 * fills its block and is cut off by its lower edge, and the chosen block turns
 * black. A list is a column of numbered blocks beside a card with the picture and
 * a ruled table. Flat colour only; nothing moves at rest. */

#define INK_PAPER 0xf4efe2U
#define INK_TEXT 0x111111U
#define INK_SOFT 0x4a453cU
#define INK_BACK 0xfffdf6U
#define INK_HUE 0xff5d3aU
#define LK_MS 140U
#define LK_RADIUS 0
/* The hints stand on a black bar under a strip of the blocks' colours. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xfffdf6U
#define FOOT_DISC 0xffd23fU
#define FOOT_LETTER 0x111111U
#define FOOT_TEXT 0xfffdf6U
#include "../flock/kit.h"
#include "assets.generated.h"

#define TO_CREAM 0xf4efe2U
#define TO_YELLOW 0xffd23fU
#define TO_ROWS 6

static const u32 to_hues[] = {0xff5d3aU, 0xffd23fU, 0x3bceacU, 0x5b7cfaU, 0xff8fc7U, 0xb6e04aU,
                              0xffa62bU, 0xb79cffU, 0x6fd3ffU};

static u32 to_columns_for(u32 count) {
    return count <= 4U ? 2U : count <= 9U ? 3U : count <= 16U ? 4U : 5U;
}

static u32 lk_columns(void) {
    return view == VIEW_MENU && !menu_page ? to_columns_for(current_count()) : 0U;
}

static void to_rect(int x, int y, int w, int h, u32 tone) { ink_fill(x, y, x + w, y + h, tone, 256U); }

/* A flat block with a black line round it and a hard shadow `lift` deep. */
static void to_block(int x, int y, int w, int h, u32 face, int lift, u32 shadow) {
    to_rect(x + lift, y + lift, w, h, shadow);
    to_rect(x, y, w, h, INK_TEXT);
    to_rect(x + 4, y + 4, w - 8, h - 8, face);
}

/* One huge letter, stretched to w by h. ink_mask does this too, but checks every
 * pixel against the screen; a page of names is drawn at each frame of a move, so
 * here the edges are cut once. */
static void to_letter(int x, int y, int w, int h, const u8 *mask, int mask_w, int mask_h, u32 tone) {
    static u16 from[FW];
    static u8 part[FW];
    if (w <= 0 || h <= 0) return;
    u32 step_x = ((u32)mask_w << 16) / (u32)w, step_y = ((u32)mask_h << 16) / (u32)h;
    int c0 = x < 0 ? -x : 0, c1 = x + w > ink_w ? ink_w - x : w;
    int r0 = y < ink_top ? ink_top - y : 0, r1 = y + h > ink_end ? ink_end - y : h;
    for (int c = c0; c < c1; c++) {
        u32 u = (u32)c * step_x;
        from[c - c0] = (u16)(u >> 16);
        part[c - c0] = (int)(u >> 16) + 1 < mask_w ? (u8)(u >> 8) : 0;
    }
    for (int r = r0; r < r1; r++) {
        u32 v = (u32)r * step_y, fy = v >> 8 & 255U;
        const u8 *upper = mask + (v >> 16) * (u32)mask_w;
        const u8 *lower = (int)(v >> 16) + 1 < mask_h ? upper + mask_w : upper;
        u32 *out = ink_to + (y + r) * ink_w + x + c0;
        for (int c = 0; c < c1 - c0; c++) {
            u32 at = from[c], next = at + (part[c] != 0), fx = part[c];
            u32 a = upper[at], b = upper[next], d = lower[at], e = lower[next];
            if (!(a | b | d | e)) continue;
            if ((a & b & d & e) == 255U) {
                out[c] = tone;
                continue;
            }
            u32 share = ((a * (256U - fx) + b * fx) * (256U - fy) +
                         (d * (256U - fx) + e * fx) * fy) >> 16;
            out[c] = ink_mix(out[c], tone, share);
        }
    }
}

/* The huge letters stretched to fill: `name` in capitals, its capitals `h` high
 * with their top at y, as wide as `w` allows. A short name is not spread wider
 * than a third over its own shape, a long one is squeezed. Lines below `end`
 * are cut off. A name the huge letters lack is written plainly. Returns the
 * width it took. */
static int to_fit(const char *name, int x, int y, int w, int h, u32 tone, int end) {
    char upper[64];
    u32 n = 0U;
    int natural = 0, plain = ink_coded(name);
    const struct xmb_glyph *cap = &toucan_huge.glyphs['H' - 32];
    for (; name[n] && n + 1U < sizeof(upper); n++) {
        char c = name[n];
        if ((u8)c >= 128U) plain = 1;
        upper[n] = c >= 'a' && c <= 'z' ? (char)(c - 32) : c;
    }
    upper[n] = 0;
    for (const char *at = upper; !plain && *at;) {
        const struct xmb_glyph *g = ink_next_glyph(&toucan_huge, &at);
        if (!g->advance) plain = 1;
        natural += g->advance;
    }
    if (plain || !natural) {
        (void)ink_text(&toucan_title, x, y + h / 2, name, tone, w);
        return ink_width(&toucan_title, name) < w ? ink_width(&toucan_title, name) : w;
    }
    int wide = natural * h * 4 / (cap->height * 3);
    if (wide > w) wide = w;
    int kept = ink_end, pen = 0;
    if (end < ink_end) ink_end = end;
    for (const char *at = upper; *at;) {
        const struct xmb_glyph *g = ink_next_glyph(&toucan_huge, &at);
        int x0 = x + (pen + g->left) * wide / natural;
        int x1 = x + (pen + g->left + g->width) * wide / natural;
        int y0 = y + (g->top - cap->top) * h / cap->height;
        int y1 = y + (g->top - cap->top + g->height) * h / cap->height;
        to_letter(x0, y0, x1 - x0, y1 - y0, toucan_huge.bits + g->at, g->width, g->height, tone);
        pen += g->advance;
    }
    ink_end = kept;
    return wide;
}

/* The names under a row: in two columns under black rules where there is
 * room, else one tight column. */
static void to_contents(u32 row, int x, int y, int w, int h, int columns, u32 tone) {
    char behind[9][48];
    int step = columns > 1 ? 28 : 18;
    u32 most = (u32)(h / step * columns), n = fk_behind(row, behind, most < 9U ? most : 9U);
    for (u32 i = 0U; i < n; i++) {
        int cx = x + (int)(i % (u32)columns) * (w / columns);
        int cy = y + (int)(i / (u32)columns) * step;
        if (columns > 1) to_rect(cx, cy, w / columns - 8, 3, tone);
        (void)ink_text(&toucan_note, cx, cy + step / 2 + (columns > 1), behind[i], tone, w / columns - 8);
    }
}

/* A name too long to be squeezed into one line goes on two, broken at the space
 * nearest its middle. */
static void to_name(const char *name, int x, int y, int w, int h, u32 tone) {
    char first[64];
    int n = 0, cut = -1;
    for (; name[n] && n < 63; n++)
        if (name[n] == ' ') {
            int middle = (int)string_length(name) / 2;
            if (cut < 0 || (n - middle) * (n - middle) < (cut - middle) * (cut - middle)) cut = n;
        }
    if (cut < 0 || ink_width(&toucan_huge, name) * h * 2 / 150 < w * 2) {
        (void)to_fit(name, x, y, w, h, tone, y + h + 14);
        return;
    }
    for (int i = 0; i < cut; i++) first[i] = name[i];
    first[cut] = 0;
    (void)to_fit(first, x, y - 4, w, h / 2, tone, y + h);
    (void)to_fit(name + cut + 1, x, y + h / 2 + 2, w, h / 2, tone, y + h + 8);
}

static void to_home(const struct fk *s) {
    char words[96];
    struct fk_row row;
    ink_fill(0, 0, FW, FH, TO_CREAM, 256U);
    const char *title = ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words));
    int right = ink_status(FW - 16, 34, INK_TEXT);
    (void)to_fit(title, 14, 10, right - 40, 46, INK_TEXT, FH);
    to_rect(0, 64, FW, 7, INK_TEXT);
    if (!s->count) return;
    int n = (int)s->count, cols = (int)to_columns_for(s->count);
    int rows = (n + cols - 1) / cols, gap = 12;
    int w = (FW - 24 - (cols - 1) * gap - 8) / cols;
    int h = (FH - 83 - (rows - 1) * gap - 14) / rows;
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int on = i == (int)s->sel;
        int x = 12 + (i % cols) * (w + gap), y = 83 + (i / cols) * (h + gap);
        u32 hue = fk_hue((u32)i, to_hues, 9U);
        /* The chosen block is black on its own colour, and stands higher. */
        int lift = on ? 7 + 5 * s->t / 256 : 7;
        if (on) look_chosen(y, y + h + 7);
        if (on) x -= lift - 7, y -= lift - 7;
        to_block(x, y, w, h, on ? INK_TEXT : hue, lift, on ? hue : INK_TEXT);
        u32 ink = on ? hue : INK_TEXT;
        int tall = h * 52 / 100;
        /* The name rises from under the edge as the block is chosen. */
        int rise = on ? (256 - s->t) * tall / 512 : 0;
        (void)to_fit(row.name, x + 10, y + h - tall - 9 + rise, w - 20, tall, ink, y + h - 4);
        char number[8];
        fk_number(number, (u32)i + 1U, 2);
        if (h >= 90) {
            ink_icon(x + 28, y + 24, row.icon, 30, ink);
            (void)fk_text_r(&toucan_title, x + w - 10, y + 24, number, ink, 80);
        } else
            (void)fk_text_r(&toucan_note, x + w - 8, y + 13, number, ink, 60);
    }
    /* What is left of the last row: the chosen block's contents. */
    char any[1][48];
    if (n % cols && fk_behind(s->sel, any, 1U) && fk_row(s->sel, &row)) {
        int x = 12 + (n % cols) * (w + gap), y = 83 + (rows - 1) * (h + gap);
        int wide = (cols - n % cols) * (w + gap) - gap;
        to_block(x, y, wide, h, INK_BACK, 7, INK_TEXT);
        to_contents(s->sel, x + 14, y + 5, wide - 20, h - 10, wide >= 300 ? 2 : 1,
                    INK_TEXT);
    }
}

static void to_head(const struct fk *s) {
    char words[96];
    to_rect(0, 0, FW, 64, INK_TEXT);
    int right = ink_status(FW - 16, 32, TO_CREAM);
    (void)to_fit(ink_place(s->root, words, sizeof(words)), 14, 10, right - 40, 44, TO_CREAM, FH);
}

/* One line of the card's table: a label in a black cell, the fact beside it. */
static int to_fact(int x, int y, int w, const char *label, const char *value) {
    char words[48];
    if (!value[0]) return y;
    to_rect(x, y, w, 3, INK_TEXT);
    to_rect(x, y + 3, 92, 23, INK_TEXT);
    (void)ink_text(&toucan_note, x + 8, y + 14, ink_note(label, words, sizeof(words)), TO_CREAM, 80);
    (void)ink_text(&toucan_note, x + 100, y + 14, value, INK_TEXT, w - 104);
    return y + 26;
}

static void to_list(const struct fk *s) {
    char words[96], number[8];
    struct fk_row row;
    struct fk_game game;
    ink_fill(0, 0, FW, FH, TO_YELLOW, 256U);
    to_head(s);
    if (!s->count) return;
    int first = (int)s->sel - TO_ROWS / 2;
    if (first > (int)s->count - TO_ROWS) first = (int)s->count - TO_ROWS;
    if (first < 0) first = 0;
    int wide = 372;
    for (int k = 0; k < TO_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 75 + k * 59, on = first + k == (int)s->sel, lift = on ? 4 + 5 * s->t / 256 : 4;
        int x = 12 - (lift - 4);
        if (on) look_chosen(y, y + 59);
        u32 hue = fk_hue((u32)(first + k), to_hues, 9U), face = on ? INK_TEXT : INK_BACK;
        u32 ink = on ? TO_CREAM : INK_TEXT;
        to_block(x, y, wide, 50, face, lift, on ? hue : INK_TEXT);
        /* The number in its own cell. */
        to_rect(x + 4, y + 4, 44, 42, on ? hue : INK_TEXT);
        fk_number(number, (u32)(first + k) + 1U, 2);
        (void)fk_text_c(&toucan_note, x + 26, y + 25, number, on ? INK_TEXT : TO_CREAM, 40);
        int end = x + wide - 14, middle = y + 25;
        if (row.star) ink_icon(end - 9, middle, XI_STAR, 18, ink), end -= 26;
        if (row.value[0]) end = fk_text_r(&toucan_note, end, middle, row.value, ink, wide / 2) - 10;
        else if (row.leads) end = fk_text_r(&toucan_text, end, middle, ">", ink, 20) - 8;
        (void)ink_text(&toucan_text, x + 60, middle, row.name, row.muted ? INK_SOFT : ink,
                       end - x - 60);
    }
    if (!fk_row(s->sel, &row)) return;
    int x = 402, w = FW - x - 16, y = 75, h = 352;
    u32 hue = fk_hue(s->sel, to_hues, 9U);
    to_block(x, y, w, h, INK_BACK, 7, INK_TEXT);
    int is_game = fk_game(&game);
    int art = is_game ? 176 : 220;
    to_rect(x + 4, y + 4, w - 8, art, hue);
    to_rect(x + 4, y + 4 + art, w - 8, 5, INK_TEXT);
    if (!fk_art(x + 16, y + 14, w - 32, art - 20)) {
        /* No picture: the row's place in the list, as big as the field. */
        fk_number(number, s->sel + 1U, 2);
        (void)to_fit(number, x + 16, y + 20, w - 32, art - 60, INK_TEXT, y + art);
    }
    /* The name fills the card's width. */
    int under = y + art + 18;
    to_name(row.name, x + 12, under, w - 24, 46, INK_TEXT);
    int at = under + 58;
    if (is_game) {
        at = to_fact(x + 4, at, w - 8, "YEAR", game.year);
        at = to_fact(x + 4, at, w - 8, "GENRE", game.genre);
        at = to_fact(x + 4, at, w - 8, "MAKER", game.maker);
        if (at + 26 <= y + h - 4)
            at = to_fact(x + 4, at, w - 8, "SYSTEM", game.system);
        if (game.players[0] && at + 26 <= y + h - 4)
            (void)to_fact(x + 4, at, w - 8, "PLAYERS", ink_note(game.players, words, sizeof(words)));
    } else if (row.value[0]) {
        (void)to_fit(row.value, x + 12, at + 8, w - 24, 34, INK_TEXT, y + h - 4);
    } else {
        to_contents(s->sel, x + 14, at - 4, w - 24, y + h - at - 4, 1, INK_TEXT);
    }
    if (s->count > 1U) {
        /* The place in the list, bare, on a black tag over the picture. */
        u32 length = append_number(words, 0U, s->sel + 1U);
        words[length++] = '/';
        length = append_number(words, length, s->count);
        words[length] = 0;
        int width = ink_width(&toucan_title, words);
        to_rect(x + w - width - 24, y + art - 36, width + 20, 40, INK_TEXT);
        (void)fk_text_r(&toucan_title, x + w - 14, y + art - 16, words, TO_CREAM, 140);
    }
}

static void ink_own_foot(void) {
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, INK_TEXT, 256U);
    for (int i = 0; i < 9; i++)
        ink_fill(i * INK_SW / 9, 0, (i + 1) * INK_SW / 9 - 3, 5, to_hues[i], 256U);
}

static void lk_draw(const struct fk *s) {
    if (s->home) to_home(s);
    else to_list(s);
}

static void lk_start(void) {
    ink_fill(0, 0, FW, FH, TO_CREAM, 256U);
    to_rect(0, 64, FW, 7, INK_TEXT);
    for (int i = 0; i < 9; i++)
        to_block(12 + (i % 3) * 232, 83 + (i / 3) * 118, 219, 106, to_hues[i], 7, INK_TEXT);
}
