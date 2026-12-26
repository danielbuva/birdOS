/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Cormorant: the menu as a see-through pocket player (apps/cormorant/README.md).
 * A blue shell, a green-grey segment screen holding the list in big dot letters,
 * and a jog wheel that turns one notch with each press. Nothing moves at rest. */

#define INK_PAPER 0xa9bd9aU
#define INK_TEXT 0x1d2a1aU
#define INK_SOFT 0x4a5d42U
#define INK_BACK 0xc9d6c0U
#define INK_HUE 0x2f6a94U
#define LK_MS 100U
#define LK_RADIUS 8
/* The hints stand on the lower lip of the clear shell. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf2faffU
#define FOOT_DISC 0xeaf6ffU
#define FOOT_LETTER 0x17405fU
#define FOOT_TEXT 0xf2faffU
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"
#include "parts.generated.h" /* the jog wheel and the shell's screws */

#define CO_GLASS 0xa9bd9aU
#define CO_DIM 0x6d8162U
#define CO_WHITE 0xeaf6ffU
#define CO_PITCH 44

/* The clear shell: moulded blue plastic with the board faintly showing through,
 * its rounded edges catching the light, and a gleam across the top. It is painted
 * once and kept. */
static void co_paint_shell(void) {
    fk_gradient(0, 0, FW, FH, 0x6fa9ceU, 0x1f4a70U);
    /* The board behind: traces, pads, a chip and the gears of the drive. */
    for (int i = 0; i < 26; i++) {
        int x = (i * 211 + 40) % (FW - 120) + 20, y = (i * 97 + 30) % (FH - 90) + 30;
        int run = 40 + i * 37 % 120, drop = 16 + i * 23 % 50;
        ink_fill(x, y, x + run, y + 3, 0x8fc4e4U, 46U);
        fk_line(x + run, y + 1, x + run + drop, y + 1 + drop, 3, ink_mix(0x6fa9ceU, 0x8fc4e4U, 80U));
        ink_disc((float)(x + run + drop), (float)(y + 1 + drop), 5.0f, 0x6b9fc2U);
    }
    /* Small parts soldered to the board, each with its shade and its light. */
    for (int i = 0; i < 46; i++) {
        u32 n = fn_noise((u32)i, 9U), m = fn_noise((u32)i, 41U);
        int x = 24 + (int)(n * 13U % (u32)(FW - 60)), y = 16 + (int)(m * 7U % (u32)(FH - 44));
        int w = 8 + (int)(n % 12U), h = 5 + (int)(m % 6U);
        if (i & 1) w = h, h = 8 + (int)(n % 10U);
        ink_fill(x + 3, y + 4, x + w + 3, y + h + 4, 0x08243cU, 60U);
        ink_fill(x, y, x + w, y + h, i % 3 ? 0x34648aU : 0x7f9c86U, 170U);
        ink_fill(x, y, x + w, y + 1, 0xd8f0ffU, 110U);
        ink_fill(x - 2, y + 1, x, y + h - 1, 0xc6dceaU, 150U);
        ink_fill(x + w, y + 1, x + w + 2, y + h - 1, 0xc6dceaU, 150U);
    }
    ink_box(560, 320, 660, 400, 4, 0x2b5576U);
    for (int k = 0; k < 8; k++) {
        ink_fill(550, 328 + k * 9, 560, 332 + k * 9, 0x9cbfd6U, 160U);
        ink_fill(660, 328 + k * 9, 670, 332 + k * 9, 0x9cbfd6U, 160U);
    }
    static const int gears[3][3] = {{636, 368, 40}, {96, 414, 26}, {188, 430, 16}};
    for (int i = 0; i < 3; i++) {
        float x = (float)gears[i][0], y = (float)gears[i][1], r = (float)gears[i][2];
        for (int t = 0; t < 14; t++) {
            int a = t * 65536 / 14;
            ink_disc(x + (float)fk_cos(a) * r / 32768.0f, y + (float)fk_sin(a) * r / 32768.0f, r / 7.0f,
                     0x6c9ec0U);
        }
        ink_disc(x, y, r, 0x6c9ec0U);
        ink_disc(x, y, r * 0.7f, 0x3f739aU);
        ink_disc(x, y, r * 0.22f, 0xc6dceaU);
    }
    /* The plastic over it all: frosted, and thicker toward the foot. */
    for (int y = 0; y < FH; y++) ink_fill(0, y, FW, y + 1, 0x7fbbe0U, 30U + (u32)(y * 26 / FH));
    fn_grain(0, 0, FW, FH, 4);
    int glint[4][2] = {{FW - 250, 0}, {FW - 190, 0}, {FW - 330, FH}, {FW - 390, FH}};
    fk_poly(glint, 4, 0xffffffU, 14U);
    int glint2[4][2] = {{FW - 170, 0}, {FW - 150, 0}, {FW - 290, FH}, {FW - 310, FH}};
    fk_poly(glint2, 4, 0xffffffU, 11U);
    /* The moulded edge. */
    for (int k = 0; k < 10; k++) {
        u32 share = (u32)(10 - k) * 16U;
        ink_fill(k, k, FW - k, k + 1, 0xffffffU, share);
        ink_fill(k, k, k + 1, FH - k, 0xffffffU, share * 3U / 4U);
        ink_fill(k, FH - 1 - k, FW - k, FH - k, 0x001828U, share);
        ink_fill(FW - 1 - k, k, FW - k, FH - k, 0x001828U, share);
    }
    /* The gleam of the plastic. */
    for (int y = 10; y < 46; y++) ink_fill(40, y, FW - 40, y + 1, 0xffffffU, (u32)(46 - y) * 2U);
    fk_part(12, 12, co_screw, CO_SCREW, CO_SCREW);
    fk_part(FW - 30, 12, co_screw, CO_SCREW, CO_SCREW);
    fk_part(12, FH - 30, co_screw, CO_SCREW, CO_SCREW);
    fk_part(FW - 30, FH - 30, co_screw, CO_SCREW, CO_SCREW);
}

static void co_shell(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (!painted) {
        co_paint_shell();
        for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
        painted = 1;
        return;
    }
    for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
}

static void co_glass(int x, int y, int w, int h) {
    fn_shadow(x - 11, y - 11, x + w + 11, y + h + 11, 8, 12, 130U);
    ink_box(x - 11, y - 11, x + w + 11, y + h + 11, 15, 0x8ea2b2U);
    ink_box(x - 10, y - 10, x + w + 10, y + h + 8, 14, 0xf4f8fbU);
    ink_box(x - 8, y - 8, x + w + 8, y + h + 8, 12, 0xc3d1dcU);
    ink_box(x - 3, y - 3, x + w + 3, y + h + 3, 8, 0x42524aU);
    ink_box(x, y, x + w, y + h, 6, CO_GLASS);
    /* The backlight, brighter in the middle, and the dots that are off. */
    for (int k = 0; k < 6; k++)
        ink_fill(x + 14 + k * 16, y + 14 + k * 12, x + w - 14 - k * 16, y + h - 14 - k * 12, 0xe4f4c8U, 9U);
    for (int py = y + 4; py < y + h - 3; py += 4)
        for (int px = x + 4; px < x + w - 3; px += 4) ink_fill(px, py, px + 3, py + 3, 0x5a6e50U, 13U);
    ink_fill(x + 2, y + 1, x + w - 2, y + 7, 0x243020U, 70U);
    ink_fill(x + 1, y + 2, x + 6, y + h - 2, 0x243020U, 50U);
    ink_fill(x + 6, y + h - 3, x + w - 6, y + h - 1, 0xeef8e0U, 150U);
}

/* The window over a screen catches the light in two slanted bands. */
static void co_glare(int x, int y, int w, int h) {
    int a[4][2] = {{x + w - 120, y}, {x + w - 70, y}, {x + w - 180, y + h}, {x + w - 230, y + h}};
    fk_poly(a, 4, 0xffffffU, 20U);
    int b[4][2] = {{x + w - 54, y}, {x + w - 42, y}, {x + w - 152, y + h}, {x + w - 164, y + h}};
    fk_poly(b, 4, 0xffffffU, 26U);
}

/* The well a wheel sits in, and the blue light round it. */
static void co_well(int x, int y, int r) {
    int size = r > 60 ? CO_WHEEL : CO_WHEEL_SMALL;
    for (int k = 0; k < 4; k++)
        ink_disc((float)x, (float)y, (float)(size / 2 + 10 - k * 2), ink_mix(0x4a86b0U, 0x8fe0ffU, (u32)k * 50U));
    ink_disc((float)x, (float)y + 2.0f, (float)(size / 2), 0x14334fU);
}

/* The wheel: chrome drawn at build time, and twelve dimples that stand where the
 * presses have left them. */
static void co_wheel(const struct fk *s, int x, int y, int r) {
    int big = r > 60, size = big ? CO_WHEEL : CO_WHEEL_SMALL;
    fk_part(x - size / 2 + 3, y - size / 2 + 3, big ? co_wheel_face : co_wheel_small_face, size, size);
    int turn = ((int)s->sel * 256 - s->off) * 65536 / (12 * 256);
    for (int k = 0; k < 12; k++) {
        int a = turn + k * 65536 / 12;
        fk_part(x + fk_cos(a) * (r * 2 / 3) / 32768 - CO_DIMPLE / 2,
                y + fk_sin(a) * (r * 2 / 3) / 32768 - CO_DIMPLE / 2, k ? co_dimple : co_dimple_lit,
                CO_DIMPLE, CO_DIMPLE);
    }
    if (big) (void)fk_text_c(&cormorant_note, x, y + r + 24, "JOG", CO_WHITE, 80);
}

static void co_status_glass(int x, int y) {
    fn_shadow(x, y, x + 180, y + 36, 5, 8, 100U);
    ink_box(x - 3, y - 3, x + 183, y + 39, 10, 0xc3d1dcU);
    ink_box(x, y, x + 180, y + 36, 8, CO_GLASS);
    ink_fill(x + 4, y + 1, x + 176, y + 4, 0x243020U, 60U);
}

/* Everything that stays where it is on Home, or in a list: the shell, its
 * screens and the well of the wheel. Painted once for each and kept. */
static void co_back(int list) {
    static u32 kept[2][FW * FH] __attribute__((aligned(16)));
    static int painted[2];
    if (painted[list]) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[list][i];
        return;
    }
    co_shell();
    if (list) {
        co_glass(30, 56, 400, 340);
        co_glass(460, 66, FW - 490, 236);
        co_status_glass(FW - 210, 16);
        co_well(460 + (FW - 490) / 2, 372, 50);
    } else {
        co_glass(36, 56, 456, 340);
        co_status_glass(FW - 210, 40);
        co_well(FW - 120, 210, 74);
    }
    for (int i = 0; i < FW * FH; i++) kept[list][i] = ink_to[i];
    painted[list] = 1;
}

static void co_status(int x, int y) { (void)ink_status(x + 170, y + 18, INK_TEXT); }

/* The rows on the glass, the chosen one in the middle and large. */
static void co_rows(const struct fk *s, int x, int y, int w, int bottom) {
    int n = (int)s->count, middle = y + 3 * CO_PITCH - 6;
    ink_top = y, ink_end = bottom;
    for (int k = -3; k <= 3; k++) {
        struct fk_row row;
        int i = (int)s->sel + k;
        if (s->home && n >= 7) i = ((i % n) + n) % n;
        else if (i < 0 || i >= n) continue;
        if (!fk_row((u32)i, &row)) continue;
        int at = middle + k * CO_PITCH - s->off * CO_PITCH / 256;
        if (k < 0) at -= 8;
        else if (k > 0) at += 8;
        u32 tone = !k ? INK_TEXT : CO_DIM;
        int end = x + w - 14;
        if (row.star) ink_icon(end - 9, at, XI_STAR, 18, tone), end -= 26;
        if (row.value[0]) end = fk_text_r(&cormorant_note, end, at, row.value, tone, w / 2 - 30) - 8;
        else if (row.leads && !k) end = fk_text_r(&cormorant_note, end, at, ">", tone, 40) - 8;
        if (!k) {
            int p[3][2] = {{x + 12, at - 10}, {x + 26, at}, {x + 12, at + 10}};
            fk_poly(p, 3, INK_TEXT, 256U);
        }
        (void)ink_text(!k ? &cormorant_big : &cormorant_text, x + 36, at, row.name,
                       row.muted && k ? CO_DIM : tone, end - x - 36);
    }
    ink_top = 0, ink_end = FH;
}

static void co_home(const struct fk *s) {
    char words[96], behind[9][48];
    int x = 36, y = 56, w = 456;
    co_back(0);
    (void)ink_text(&cormorant_note, x + 12, y + 20,
                   ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)), INK_TEXT, 200);
    ink_fill(x + 10, y + 36, x + w - 10, y + 38, INK_TEXT, 256U);
    if (s->count) {
        co_rows(s, x, y + 42, w, y + 282);
        u32 n = fk_behind(s->sel, behind, 9U), length = 0U;
        for (u32 i = 0U; i < n; i++) {
            if (length && length + 3U < sizeof(words)) words[length++] = ' ', words[length++] = ' ';
            for (u32 j = 0U; behind[i][j] && length + 1U < sizeof(words); j++)
                words[length++] = behind[i][j];
        }
        words[length] = 0;
        ink_fill(x + 10, y + 308, x + w - 10, y + 310, INK_TEXT, 256U);
        (void)ink_text(&cormorant_note, x + 12, y + 325, words, INK_SOFT, w - 24);
    }
    co_glare(x, y, w, 340);
    co_status(FW - 210, 40);
    co_wheel(s, FW - 120, 210, 74);
}

static void co_list(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    int x = 30, y = 56, w = 400;
    co_back(1);
    (void)ink_text(&cormorant_note, x + 12, y + 20, ink_place(s->root, words, sizeof(words)),
                   INK_TEXT, w - 150);
    u32 length = 0U;
    if (s->count) {
        length = append_number(words, 0U, s->sel + 1U);
        words[length++] = '/';
        length = append_number(words, length, s->count);
    }
    words[length] = 0;
    (void)fk_text_r(&cormorant_note, x + w - 12, y + 20, words, INK_TEXT, 130);
    ink_fill(x + 10, y + 36, x + w - 10, y + 38, INK_TEXT, 256U);
    co_status(FW - 210, 16);
    if (!s->count) return;
    co_rows(s, x, y + 40, w, y + 334);
    co_glare(x, y, w, 340);
    if (!fk_row(s->sel, &row)) return;
    /* The second glass: the picture and what is known. */
    int rx = 460, rw = FW - rx - 30;
    int is_game = fk_game(&game);
    int shown = fk_art(rx + 8, 72, rw - 16, 128);
    int ty = shown ? 216 : 86, room = rw - 20;
    if (is_game) {
        char line[64];
        (void)ink_text(&cormorant_note, rx + 10, ty,
                       join_facts(line, sizeof(line), game.year, " ", game.players), INK_TEXT, room);
        (void)ink_text(&cormorant_note, rx + 10, ty += 24, game.genre, INK_TEXT, room);
        (void)ink_text(&cormorant_note, rx + 10, ty += 24, game.maker, INK_SOFT, room);
        (void)ink_text(&cormorant_note, rx + 10, ty += 24, game.system, INK_SOFT, room);
    } else if (row.value[0]) {
        (void)ink_text(&cormorant_text, rx + 10, ty + 20, row.value, INK_TEXT, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 7U);
        for (u32 i = 0U; i < n; i++, ty += 28)
            (void)ink_text(&cormorant_note, rx + 10, ty, behind[i], INK_TEXT, room);
        if (!n) ink_icon(rx + rw / 2, 184, row.icon, 90, INK_TEXT);
    }
    co_wheel(s, rx + rw / 2, 372, 50);
}

static void ink_own_foot(void) {
    int h = INK_SH - INK_FOOT;
    fk_gradient(0, 0, INK_SW, h, 0x3f78a2U, 0x17405fU);
    ink_fill(0, 0, INK_SW, 2, 0x0d2a44U, 256U);
    ink_fill(0, 2, INK_SW, 4, 0xdaf2ffU, 200U);
    ink_fill(0, 4, INK_SW, 14, 0xffffffU, 20U);
    for (int k = 0; k < 9; k++) /* the grille moulded into the lip */
        ink_box(24 + k * 11, 12, 30 + k * 11, 30, 3, 0x123250U);
}

static void lk_draw(const struct fk *s) {
    if (s->home) co_home(s);
    else co_list(s);
}

static void lk_start(void) { co_back(0); }
