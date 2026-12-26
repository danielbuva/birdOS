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
/* The hints stand on the workstation's own weave. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf2f6f8U
#define FOOT_DISC 0xaeb8c0U
#define FOOT_LETTER 0x101418U
#define FOOT_TEXT 0xf2f6f8U
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"

#define LA_FACE 0xaeb8c0U
#define LA_LIGHT 0xe8eef2U
#define LA_SHADE 0x4a5560U
#define LA_COPPER 0xc78b6cU
#define LA_ROW 0xc3ccd3U
#define LA_PICKED 0x3d5a6cU
#define LA_TEAL 0x4f7a80U
#define LA_DOT 0x456c72U
#define LA_INK 0x111111U
#define LA_DOCK 340          /* the top of the dock */
#define LA_ROWS 8

/* A raised (or, `sunk`, a lowered) face: flat, lit on two sides. */
static void la_bevel(int x, int y, int w, int h, u32 face, int sunk) {
    ink_fill(x, y, x + w, y + h, face, 256U);
    fn_bevel(x, y, x + w, y + h, 4, sunk ? LA_SHADE : LA_LIGHT, sunk ? LA_LIGHT : LA_SHADE, 256U);
}

/* The workstation's weave, from screen row `from` of the picture being drawn. */
static void la_weave(int w, int h, int from) {
    ink_fill(0, 0, w, h, LA_TEAL, 256U);
    for (int y = -(from % 12); y < h; y += 12)
        for (int x = (y + from) % 24 ? 6 : 0; x < w; x += 12)
            ink_fill(x, y, x + 5, y + 5, LA_DOT, 256U);
}

static void la_back(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (painted) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    la_weave(FW, FH, 0);
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = 1;
}

static u32 la_tint(u32 row) {
    static const u32 tints[] = {0xc78b6cU, 0x8fae8bU, 0xd9c27aU, 0x8aa1c9U, 0xb98fb5U, 0x9aa4adU};
    return tints[row % 6U];
}

BAR_PUT(lark_mark_put, ink_fill(x, y, x + 1, y + 1, colour, share))

/* The clock panel: the time large, the battery under it. */
static void la_clock(void) {
    char text[32];
    struct ink_date now = ink_now();
    u32 hour = now.hour, length;
    if (ink_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    text[length] = 0;
    la_bevel(24, 24, 216, 84, LA_FACE, 0);
    int known = battery_percent >= 0 && battery_percent <= 100 && bar_battery();
    if (bar_clock()) (void)fk_text_c(&lark_clock, 132, known ? 57 : 66, text, LA_INK, 200);
    (void)draw_bar_smooth(lark_mark_put, 232, 28, LA_INK, BAR_REGULAR);
    if (!known) return;
    length = 0U;
    for (const char *word = charging_state == 1 ? "charging " : "battery "; *word; word++)
        text[length++] = *word;
    length = append_number(text, length, (u32)battery_percent);
    text[length++] = '%';
    text[length] = 0;
    (void)fk_text_c(&lark_note, 132, bar_clock() ? 90 : 66, text, LA_INK, 200);
}

/* The panel writes its own names in capitals; accented ones stay as they are. */
static const char *la_upper(const char *from, char *to, u32 room) {
    u32 n = 0U;
    for (; from[n] && n + 1U < room; n++)
        to[n] = from[n] >= 'a' && from[n] <= 'z' ? (char)(from[n] - 32) : from[n];
    to[n] = 0;
    return to;
}

static void la_home(const struct fk *s) {
    char behind[8][48];
    struct fk_row row;
    la_back();
    la_clock();
    if (!s->count) return;
    int n = (int)s->count;
    int wide = n * 102 > FW - 24 ? (FW - 24) / n : 102;
    int x0 = (FW - n * wide) / 2;
    /* The drawer of the chosen button, rising out of the dock. */
    if (fk_row(s->sel, &row)) {
        u32 inside = fk_behind(s->sel, behind, 6U);
        /* Rows close up when a long drawer would otherwise hide the clock. */
        int step = inside > 4U ? 31 : 39;
        int width = 270, full = 51 + (int)inside * step + (inside ? 6 : 3);
        char name[96];
        int x = x0 + (int)s->sel * wide + wide / 2 - width / 2;
        x = x < 12 ? 12 : x + width > FW - 12 ? FW - 12 - width : x;
        int up = s->t < s->enter ? s->t : s->enter;
        int y = LA_DOCK - 6 - full * up / 256;
        ink_end = LA_DOCK - 6;
        la_bevel(x, y, width, full, LA_FACE, 0);
        la_bevel(x + 9, y + 9, width - 18, 33, LA_COPPER, 0);
        (void)fk_text_c(&lark_text, x + width / 2, y + 26, la_upper(row.name, name, sizeof(name)), LA_INK,
                        width - 30);
        for (u32 i = 0U; i < inside; i++) {
            la_bevel(x + 9, y + 51 + (int)i * step, width - 18, step - 3, LA_ROW, 0);
            (void)ink_text(&lark_text, x + 27, y + 51 + (int)i * step + (step - 3) / 2, behind[i],
                           LA_INK, width - 48);
        }
        ink_end = FH;
    }
    look_chosen(LA_DOCK, LA_DOCK + 96);
    la_bevel(x0 - 12, LA_DOCK, n * wide + 24, 96, LA_FACE, 0);
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int x = x0 + i * wide, on = i == (int)s->sel, cx = x + wide / 2;
        /* With many tiles a name has no room: the sign alone, and the drawer
         * names the chosen one. */
        int named = wide >= 60;
        int square = wide > 50 ? 42 : wide - 8, down = named ? 0 : 10;
        la_bevel(x + 3, LA_DOCK + 9, wide - 6, 78, on ? 0xd5dde3U : LA_FACE, on);
        la_bevel(cx - square / 2, LA_DOCK + 18 + down, square, 39, la_tint((u32)i), 0);
        /* The square holds the name's first letter, whole even when accented. */
        char letter[8];
        u32 m = 0U;
        do letter[m] = row.name[m], m++;
        while (m < 4U && (row.name[m] & 0xc0) == 0x80);
        letter[m] = 0;
        (void)fk_text_c(&lark_title, cx, LA_DOCK + 38 + down, letter, LA_INK, square);
        if (!named) continue;
        char name[96];
        la_upper(row.name, name, sizeof(name));
        const struct ink_font *font =
            ink_width(&lark_note, name) <= wide - 10 ? &lark_note : &lark_tiny;
        (void)fk_text_c(font, cx, LA_DOCK + 73, name, LA_INK, wide - 8);
    }
}

static void la_field(int y, const char *label, const char *value) {
    if (!value[0]) return;
    int split = FW * 468 / 720;
    (void)fk_text_r(&lark_note, split, y, label, 0x333333U, 80);
    la_bevel(split + 10, y - 15, FW - 36 - split - 10, 30, INK_BACK, 1);
    (void)ink_text(&lark_note, split + 20, y, value, LA_INK, FW - 66 - split);
}

static void la_list(const struct fk *s) {
    char words[96], line[96], behind[6][48];
    struct fk_row row;
    struct fk_game game;
    la_back();
    la_bevel(18, 6, FW - 36, FH - 12, LA_FACE, 0);
    la_bevel(27, 15, FW - 54, 39, LA_COPPER, 0);
    (void)fk_text_c(&lark_title, FW / 2, 35, ink_place(s->root, words, sizeof(words)), LA_INK,
                    FW - 90);
    int wide = FW * 330 / 720;
    la_bevel(36, 66, wide, LA_ROWS * 42 + 24, INK_BACK, 1);
    if (!s->count) return;
    int first = (int)s->sel - LA_ROWS / 2;
    if (first > (int)s->count - LA_ROWS) first = (int)s->count - LA_ROWS;
    if (first < 0) first = 0;
    for (int k = 0; k < LA_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 78 + k * 42, on = first + k == (int)s->sel;
        u32 tone = on ? 0xffffffU : row.muted ? INK_SOFT : LA_INK;
        if (on) look_chosen(y, y + 39);
        if (on) ink_fill(42, y, 36 + wide - 6, y + 39, LA_PICKED, 256U);
        int end = 36 + wide - 14;
        if (row.star) ink_icon(end - 9, y + 20, XI_STAR, 18, tone), end -= 24;
        if (row.value[0]) end = fk_text_r(&lark_note, end, y + 20, row.value, tone, wide / 2) - 8;
        (void)ink_text(&lark_text, 54, y + 20, row.name, tone, end - 54);
    }
    /* The right side: the picture and what is known, or what is inside. */
    int x = 36 + wide + 18, side = FW - 36 - x;
    la_bevel(x, 66, side, 186, LA_SHADE, 1);
    if (!fk_art(x + 9, 75, side - 18, 168)) {
        fk_row(s->sel, &row);
        u32 inside = row.game ? 0U : fk_behind(s->sel, behind, 5U);
        if (!inside) ink_icon(x + side / 2, 159, row.icon, 90, LA_LIGHT);
        for (u32 i = 0U; i < inside; i++)
            (void)ink_text(&lark_text, x + 20, 92 + (int)i * 33, behind[i], LA_LIGHT, side - 36);
    }
    if (fk_game(&game)) {
        const char *players = ink_note(game.players, words, sizeof(words));
        const char *about[][2] = {
            {"name", game.name},
            {"system", join_facts(line, sizeof(line), game.system, " \xc2\xb7 ", game.year)},
            {"kind", game.genre},
            {"players", game.players[0] ? players : ""},
            {"maker", game.maker}};
        int y = 276;
        for (u32 i = 0U; i < 5U; i++)
            if (about[i][1][0]) la_field(y, about[i][0], about[i][1]), y += 33;
    } else if (fk_row(s->sel, &row)) {
        la_field(276, "name", row.name);
        la_field(309, "set to", row.value);
    }
}

static void ink_own_foot(void) {
    la_weave(INK_SW, INK_SH - INK_FOOT, INK_FOOT);
}

static void lk_draw(const struct fk *s) {
    if (s->home) la_home(s);
    else la_list(s);
}

static void lk_start(void) {
    la_back();
}
