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
/* The hints stand on the panel's own strip: a groove, a grip and screws. */
#define INK_OWN_FOOT
#define FOOT_WORD 0x101418U
#define FOOT_DISC 0x3d5a6cU
#define FOOT_LETTER 0xf2f6f8U
#define FOOT_TEXT 0x101418U
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"

#define LA_FACE 0xaeb8c0U
#define LA_LIGHT 0xe8eef2U
#define LA_SHADE 0x4a5560U
#define LA_COPPER 0xc78b6cU
#define LA_DOCK 362          /* the top of the dock */
#define LA_ROWS 10

/* A raised (or, `sunk`, a lowered) face with its edges: a dark line outside a
 * raised one, two lit and shaded steps, and the face a touch brighter at the top. */
static void la_bevel(int x, int y, int w, int h, u32 face, int sunk) {
    u32 high = sunk ? LA_SHADE : LA_LIGHT, low = sunk ? LA_LIGHT : LA_SHADE;
    ink_fill(x, y, x + w, y + h, face, 256U);
    if (h > 12) {
        ink_fill(x, y + 3, x + w, y + h / 3, 0xffffffU, sunk ? 0U : 22U);
        ink_fill(x, y + h * 2 / 3, x + w, y + h - 3, 0x000000U, sunk ? 0U : 12U);
    }
    fn_bevel(x, y, x + w, y + h, 3, high, low, 256U);
    if (!sunk) {
        ink_fill(x + w, y + 1, x + w + 1, y + h + 1, 0x222a30U, 256U);
        ink_fill(x + 1, y + h, x + w, y + h + 1, 0x222a30U, 256U);
    } else
        ink_fill(x + 3, y + 3, x + w - 3, y + 6, 0x000000U, 36U); /* the lip's shade */
}

/* A title bar's grip: fine ridges, each a lit line over a dark one. */
static void la_grip(int x0, int y0, int x1, int y1) {
    for (int y = y0; y + 1 < y1; y += 4) {
        ink_fill(x0, y, x1, y + 1, 0xffffffU, 130U);
        ink_fill(x0 + 1, y + 1, x1 + 1, y + 2, 0x000000U, 90U);
    }
}

/* The little square buttons of a window's corner. */
static void la_knob(int x, int y, int kind) {
    la_bevel(x, y, 22, 22, LA_FACE, 0);
    if (kind == 0) la_bevel(x + 8, y + 8, 6, 6, LA_FACE, 0);
    else if (kind == 1) la_bevel(x + 5, y + 9, 12, 5, LA_FACE, 0);
    else la_bevel(x + 5, y + 5, 13, 13, LA_FACE, 0);
}

static void la_back(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (painted) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    fk_gradient(0, 0, FW, FH, 0x588489U, 0x3d656eU);
    /* The workstation's weave: a dot and its light, on a half-step grid. */
    for (int y = 0; y < FH; y += 8)
        for (int x = y % 16 ? 4 : 0; x < FW; x += 8) {
            ink_fill(x, y, x + 2, y + 2, 0x000000U, 52U);
            ink_fill(x + 2, y + 2, x + 3, y + 3, 0xffffffU, 34U);
        }
    fn_grain(0, 0, FW, FH, 4);
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = 1;
}

static u32 la_tint(u32 row) {
    static const u32 tints[] = {0xc78b6cU, 0x8fae8bU, 0xd9c27aU, 0x8aa1c9U, 0xb98fb5U, 0x9aa4adU};
    return tints[row % 6U];
}

static void la_status(void) {
    fn_shadow(FW - 238, 12, FW - 16, 56, 6, 8, 90U);
    la_bevel(FW - 238, 12, 222, 44, LA_FACE, 0);
    la_bevel(FW - 232, 18, 32, 32, LA_LIGHT, 1);
    struct ink_date now = ink_now();
    float cx = (float)(FW - 216), cy = 34.0f;
    ink_disc(cx, cy, 13.0f, 0xf4f7f9U);
    int hour = (int)((now.hour % 12U) * 60U + now.minute) * 65536 / 720;
    int minute = (int)now.minute * 65536 / 60;
    ink_segment(cx, cy, cx + (float)(fk_sin(hour) * 7) / 32768.0f,
                cy - (float)(fk_cos(hour) * 7) / 32768.0f, 1.3f, INK_TEXT);
    ink_segment(cx, cy, cx + (float)(fk_sin(minute) * 11) / 32768.0f,
                cy - (float)(fk_cos(minute) * 11) / 32768.0f, 0.8f, INK_HUE);
    (void)ink_status(FW - 28, 34, INK_TEXT);
}

static void la_home(const struct fk *s) {
    char behind[8][48], words[96];
    struct fk_row row;
    la_back();
    la_status();
    fn_shadow(16, 12, 236, 56, 6, 8, 90U);
    la_bevel(16, 12, 220, 44, LA_FACE, 0);
    la_knob(24, 23, 0);
    (void)ink_text(&lark_title, 58, 34, ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)),
                   INK_TEXT, 108);
    la_grip(172, 24, 224, 46);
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
        fn_shadow(x, y, x + width, y + full, 8, 12, 110U);
        la_bevel(x, y, width, full, LA_FACE, 0);
        la_bevel(x + 8, y + 8, width - 16, 44, LA_COPPER, 0);
        la_knob(x + 17, y + 19, 0);
        la_knob(x + width - 39, y + 19, 2);
        (void)fk_text_c(&lark_title, x + width / 2, y + 30, row.name, INK_TEXT, width - 108);
        for (u32 i = 0U; i < inside; i++) {
            la_bevel(x + 8, y + 58 + (int)i * 36, width - 16, 34, 0xc3ccd3U, 0);
            la_bevel(x + 16, y + 69 + (int)i * 36, 12, 12, la_tint(s->sel), 0);
            (void)ink_text(&lark_text, x + 40, y + 75 + (int)i * 36, behind[i], INK_TEXT, width - 58);
        }
        ink_end = FH;
    }
    fn_shadow(x0 - 8, LA_DOCK - 4, x0 + n * wide + 8, FH - 4, 6, 10, 100U);
    la_bevel(x0 - 8, LA_DOCK - 4, n * wide + 16, FH - LA_DOCK, LA_FACE, 0);
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int x = x0 + i * wide, on = i == (int)s->sel, cx = x + wide / 2;
        int square = wide > 52 ? 40 : wide - 10, named = wide >= 70;
        la_bevel(x + 1, LA_DOCK + 2, wide - 2, FH - LA_DOCK - 10, on ? 0xd5dde3U : LA_FACE, on);
        int cy = named ? LA_DOCK + 28 : LA_DOCK + 35;
        la_bevel(cx - square / 2, cy - square / 2, square, square, la_tint((u32)i), 0);
        ink_icon(cx + 1, cy + 1, row.icon, square * 7 / 10, 0xf2f6f8U);
        ink_icon(cx, cy, row.icon, square * 7 / 10, INK_TEXT);
        /* The lamp of the drawer that is open. */
        if (on) ink_fill(cx - 9, LA_DOCK - 1, cx + 9, LA_DOCK + 2, 0xf2b04aU, 256U);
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
    fn_shadow(12, 8, FW - 12, FH - 8, 7, 10, 120U);
    la_bevel(12, 8, FW - 24, FH - 16, LA_FACE, 0);
    la_bevel(20, 16, FW - 40, 40, LA_COPPER, 0);
    la_knob(28, 25, 0);
    const char *place = ink_place(s->root, words, sizeof(words));
    (void)ink_text(&lark_title, 62, 36, place, INK_TEXT, 320);
    int grip = 62 + (ink_width(&lark_title, place) < 320 ? ink_width(&lark_title, place) : 320) + 14;
    if (grip < FW - 320) la_grip(grip, 26, FW - 320, 48);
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
    for (int k = 1; k < LA_ROWS; k += 2)
        ink_fill(29, 70 + k * 34, 24 + wide - 20, 104 + k * 34, 0x000000U, 10U);
    if (!s->count) return;
    int first = (int)s->sel - LA_ROWS / 2;
    if (first > (int)s->count - LA_ROWS) first = (int)s->count - LA_ROWS;
    if (first < 0) first = 0;
    /* The scroll bar: where these rows stand among them all. */
    int bar = 24 + wide - 18, track = LA_ROWS * 34;
    la_bevel(bar, 70, 14, track, 0x8d99a3U, 1);
    int size = (int)s->count > LA_ROWS ? track * LA_ROWS / (int)s->count : track;
    if (size < 24) size = 24;
    int from = (int)s->count > LA_ROWS ? (track - size) * first / ((int)s->count - LA_ROWS) : 0;
    la_bevel(bar + 1, 71 + from, 12, size - 2, LA_FACE, 0);
    for (int k = 0; k < LA_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 70 + k * 34, on = first + k == (int)s->sel;
        u32 tone = on ? 0xffffffU : row.muted ? INK_SOFT : INK_TEXT;
        if (on) {
            fk_gradient(29, y, bar - 2, y + 34, 0x52778cU, INK_HUE);
            fn_bevel(29, y, bar - 2, y + 34, 2, 0x8fb0c2U, 0x1f3542U, 256U);
        }
        int end = bar - 10;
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

static void ink_own_foot(void) {
    int h = INK_SH - INK_FOOT;
    fk_gradient(0, 0, INK_SW, h, 0xc2ccd3U, 0x98a3acU);
    fn_grain(0, 0, INK_SW, h, 4);
    fn_bevel(0, 0, INK_SW, h, 3, LA_LIGHT, LA_SHADE, 256U);
    ink_fill(0, 0, INK_SW, 1, 0x222a30U, 256U);
    for (int k = 0; k < 2; k++) { /* two screws */
        float x = k ? 40.0f : 18.0f;
        ink_disc(x, 20.0f, 6.0f, 0x58646eU);
        ink_disc(x - 0.6f, 19.4f, 4.6f, 0xcdd6dcU);
        ink_segment(x - 3.0f, 22.0f, x + 3.0f, 17.0f, 0.9f, 0x3c4650U);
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
