/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lark: the menu as the front panel of an old workstation (apps/lark/README.md).
 * Home is a dock of bevelled buttons; the chosen one raises a drawer that shows
 * what is inside before anything is pressed. A list is a window with its rows,
 * the picture and labelled fields. Nothing moves at rest. */

#define INK_PAPER 0xaeb8c0U
#define INK_TEXT 0x101418U
#define INK_SOFT 0x3c4650U
#define INK_BACK 0xe4e9ecU
#define INK_HUE 0x3d5a6cU
#define LK_MS 130U
#define LK_RADIUS 0
#include "../flock/kit.h"
#include "assets.generated.h"

#define LA_FACE 0xaeb8c0U
#define LA_LIGHT 0xe8eef2U
#define LA_SHADE 0x4a5560U
#define LA_COPPER 0xc78b6cU
#define LA_DOCK 362          /* the top of the dock */
#define LA_ROWS 10

/* A raised (or, `sunk`, a lowered) face with its two edges. */
static void la_bevel(int x, int y, int w, int h, u32 face, int sunk) {
    u32 high = sunk ? LA_SHADE : LA_LIGHT, low = sunk ? LA_LIGHT : LA_SHADE;
    ink_fill(x, y, x + w, y + h, face, 256U);
    for (int i = 0; i < 3; i++) {
        ink_fill(x + i, y + i, x + w - i, y + i + 1, high, 256U);
        ink_fill(x + i, y + i, x + i + 1, y + h - i, high, 256U);
        ink_fill(x + i, y + h - i - 1, x + w - i, y + h - i, low, 256U);
        ink_fill(x + w - i - 1, y + i + 1, x + w - i, y + h - i, low, 256U);
    }
}

static void la_back(void) {
    ink_fill(0, 0, FW, FH, 0x4f7a80U, 256U);
    for (int y = 0; y < FH; y += 8)
        for (int x = y % 16 ? 4 : 0; x < FW; x += 8) ink_fill(x, y, x + 3, y + 3, 0x456c72U, 256U);
}

static u32 la_tint(u32 row) {
    static const u32 tints[] = {0xc78b6cU, 0x8fae8bU, 0xd9c27aU, 0x8aa1c9U, 0xb98fb5U, 0x9aa4adU};
    return tints[row % 6U];
}

static void la_status(void) {
    la_bevel(FW - 220, 12, 204, 44, LA_FACE, 0);
    (void)ink_status(FW - 28, 34, INK_TEXT);
}

static void la_home(const struct fk *s) {
    char behind[8][48], words[96];
    struct fk_row row;
    la_back();
    la_status();
    la_bevel(16, 12, 180, 44, LA_FACE, 0);
    (void)ink_text(&lark_title, 30, 34, ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)),
                   INK_TEXT, 152);
    if (!s->count) return;
    int n = (int)s->count;
    int wide = n * 100 > FW - 32 ? (FW - 32) / n : 100;
    int x0 = (FW - n * wide) / 2;
    /* The drawer of the chosen button, rising out of the dock. */
    if (fk_row(s->sel, &row)) {
        u32 inside = fk_behind(s->sel, behind, 7U);
        int width = 290, full = 62 + (int)inside * 36 + (inside ? 6 : 0);
        int x = x0 + (int)s->sel * wide + wide / 2 - width / 2;
        x = x < 12 ? 12 : x + width > FW - 12 ? FW - 12 - width : x;
        int up = s->t < s->enter ? s->t : s->enter;
        int y = LA_DOCK - 4 - full * up / 256;
        ink_end = LA_DOCK - 4;
        la_bevel(x, y, width, full, LA_FACE, 0);
        la_bevel(x + 8, y + 8, width - 16, 44, LA_COPPER, 0);
        (void)fk_text_c(&lark_title, x + width / 2, y + 30, row.name, INK_TEXT, width - 32);
        for (u32 i = 0U; i < inside; i++) {
            la_bevel(x + 8, y + 58 + (int)i * 36, width - 16, 34, 0xc3ccd3U, 0);
            (void)ink_text(&lark_text, x + 22, y + 75 + (int)i * 36, behind[i], INK_TEXT, width - 40);
        }
        ink_end = FH;
    }
    la_bevel(x0 - 8, LA_DOCK - 4, n * wide + 16, FH - LA_DOCK, LA_FACE, 0);
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int x = x0 + i * wide, on = i == (int)s->sel, cx = x + wide / 2;
        int square = wide > 52 ? 40 : wide - 10, named = wide >= 70;
        la_bevel(x + 1, LA_DOCK + 2, wide - 2, FH - LA_DOCK - 10, on ? 0xd5dde3U : LA_FACE, on);
        int cy = named ? LA_DOCK + 28 : LA_DOCK + 35;
        la_bevel(cx - square / 2, cy - square / 2, square, square, la_tint((u32)i), 0);
        ink_icon(cx, cy, row.icon, square * 7 / 10, INK_TEXT);
        if (named) (void)fk_text_c(&lark_note, cx, LA_DOCK + 58, row.name, INK_TEXT, wide - 8);
    }
}

static void la_field(int y, const char *label, const char *value) {
    if (!value[0]) return;
    (void)fk_text_r(&lark_note, 478, y, label, INK_SOFT, 90);
    la_bevel(488, y - 15, 196, 30, INK_BACK, 1);
    (void)ink_text(&lark_note, 496, y, value, INK_TEXT, 182);
}

static void la_list(const struct fk *s) {
    char words[96], title[128], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    la_back();
    la_bevel(12, 8, FW - 24, FH - 16, LA_FACE, 0);
    la_bevel(20, 16, FW - 40, 40, LA_COPPER, 0);
    (void)ink_text(&lark_title, 34, 36, ink_place(s->root, words, sizeof(words)), INK_TEXT, 360);
    u32 length = 0U;
    if (s->count) {
        length = append_number(title, 0U, s->sel + 1U);
        title[length++] = ' ', title[length++] = '/', title[length++] = ' ';
        length = append_number(title, length, s->count);
    }
    title[length] = 0;
    int right = ink_status(FW - 34, 36, INK_TEXT);
    (void)fk_text_r(&lark_note, right - 20, 36, title, INK_TEXT, 160);
    int wide = FW * 49 / 100 - 24;
    la_bevel(24, 64, wide, LA_ROWS * 34 + 12, INK_BACK, 1);
    if (!s->count) return;
    int first = (int)s->sel - LA_ROWS / 2;
    if (first > (int)s->count - LA_ROWS) first = (int)s->count - LA_ROWS;
    if (first < 0) first = 0;
    for (int k = 0; k < LA_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 70 + k * 34, on = first + k == (int)s->sel;
        u32 tone = on ? 0xffffffU : row.muted ? INK_SOFT : INK_TEXT;
        if (on) ink_fill(29, y, 24 + wide - 5, y + 34, INK_HUE, 256U);
        int end = 24 + wide - 14;
        if (row.star) ink_icon(end - 9, y + 17, XI_STAR, 18, tone), end -= 24;
        if (row.value[0]) end = fk_text_r(&lark_note, end, y + 17, row.value, tone, wide / 2) - 10;
        else if (row.leads) end = fk_text_r(&lark_text, end, y + 17, ">", tone, 20) - 8;
        (void)ink_text(&lark_text, 38, y + 17, row.name, tone, end - 38);
    }
    /* The right side: the picture and what is known, or what is inside. */
    int x = FW - 24 - 320 > 24 + wide + 8 ? FW - 24 - 320 : 24 + wide + 8, side = FW - 24 - x;
    la_bevel(x, 64, side, 208, LA_SHADE, 1);
    if (!fk_art(x + 6, 70, side - 12, 196)) {
        fk_row(s->sel, &row);
        u32 inside = row.game ? 0U : fk_behind(s->sel, behind, 6U);
        if (!inside) ink_icon(x + side / 2, 168, row.icon, 96, LA_LIGHT);
        for (u32 i = 0U; i < inside; i++)
            (void)ink_text(&lark_text, x + 20, 88 + (int)i * 32, behind[i], LA_LIGHT, side - 40);
    }
    if (fk_game(&game)) {
        const char *about[][2] = {{"name", game.name},   {"system", game.system},
                                  {"year", game.year},   {"kind", game.genre},
                                  {"players", game.players}};
        int y = 292;
        for (u32 i = 0U; i < 5U; i++)
            if (about[i][1][0]) la_field(y, about[i][0], about[i][1]), y += 31;
    } else if (fk_row(s->sel, &row)) {
        la_field(292, "name", row.name);
        la_field(325, "set to", row.value);
    }
}

static void lk_draw(const struct fk *s) {
    if (s->home) la_home(s);
    else la_list(s);
}

static void lk_start(void) {
    la_back();
    la_bevel(12, LA_DOCK - 4, FW - 24, FH - LA_DOCK, LA_FACE, 0);
}
