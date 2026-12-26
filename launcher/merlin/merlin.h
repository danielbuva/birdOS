/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Merlin: the menu as a patch panel (apps/merlin/README.md). Home is a board of
 * sockets and one orange cable, which swings to the socket the D-pad names. A
 * list is a sequencer: a lamp for each row, the cable from the lit one to a
 * green screen with what is known. Nothing moves at rest. */

#define INK_PAPER 0xd9d4c7U
#define INK_TEXT 0x222222U
#define INK_SOFT 0x55524aU
#define INK_BACK 0xece8ddU
#define INK_HUE 0xc9500fU
#define LK_MS 170U
#define LK_RADIUS 6
#include "../flock/kit.h"
#include "assets.generated.h"

#define ME_CABLE 0xf26a1bU
#define ME_LCD 0x1c2b1cU
#define ME_GREEN 0x7dff8aU
#define ME_DARK 0x2b2b2bU
#define ME_ROWS 10
#define ME_LEFT 172          /* the sockets' board starts here */

static u32 me_columns_for(u32 count) {
    return count <= 4U ? 2U : count <= 9U ? 3U : count <= 16U ? 4U : 5U;
}

static u32 lk_columns(void) {
    return view == VIEW_MENU && !menu_page ? me_columns_for(current_count()) : 0U;
}

static void me_screw(int x, int y) {
    ink_disc((float)x, (float)y, 7.0f, 0x8d877aU);
    fk_line(x - 4, y - 4, x + 4, y + 4, 3, 0x555048U);
}

static void me_panel(void) {
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    me_screw(14, 14), me_screw(FW - 14, 14), me_screw(14, FH - 14), me_screw(FW - 14, FH - 14);
}

static void me_socket(int x, int y, int r) {
    ink_disc((float)x, (float)y, (float)r, 0x9a958aU);
    ink_disc((float)x, (float)y, (float)(r * 2 / 3), 0x1c1c1cU);
}

/* A hanging cable from (x0,y0) to a plug at (x1,y1), `sag` pixels of slack. */
static void me_cable(int x0, int y0, int x1, int y1, int sag) {
    int low = (y0 > y1 ? y0 : y1) + sag;
    int c[4][2] = {{x0, y0}, {x0, low}, {x1 - 30, low}, {x1, y1}};
    int px = x0, py = y0;
    int at[25][2];
    for (int k = 0; k <= 24; k++) {
        long u = k * 256 / 24, v = 256 - u;
        long w[4] = {v * v * v, 3 * v * v * u, 3 * v * u * u, u * u * u}; /* together 256 cubed */
        for (int a = 0; a < 2; a++)
            at[k][a] = (int)((c[0][a] * w[0] + c[1][a] * w[1] + c[2][a] * w[2] + c[3][a] * w[3] +
                              (1L << 23)) >> 24);
    }
    at[24][0] = x1, at[24][1] = y1;
    for (int k = 1; k <= 24; k++) {
        fk_line(px + 4, py + 6, at[k][0] + 4, at[k][1] + 6, 9, 0xb3ad9fU);
        px = at[k][0], py = at[k][1];
    }
    px = x0, py = y0;
    for (int k = 1; k <= 24; k++) {
        fk_line(px, py, at[k][0], at[k][1], 9, ME_CABLE);
        px = at[k][0], py = at[k][1];
    }
    ink_disc((float)x1, (float)y1, 13.0f, 0x222222U);
    ink_disc((float)x1, (float)y1, 6.0f, ME_CABLE);
}

static void me_knob(int x, int y, int turn, const char *label) {
    ink_disc((float)x, (float)y, 30.0f, 0x222222U);
    ink_disc((float)x, (float)y, 23.0f, 0x3b3b3bU);
    fk_line(x, y, x + fk_cos(turn) * 25 / 32768, y + fk_sin(turn) * 25 / 32768, 4, 0xffffffU);
    (void)fk_text_c(&merlin_note, x, y + 46, label, INK_SOFT, 130);
}

static void me_home(const struct fk *s) {
    char words[96];
    struct fk_row row;
    me_panel();
    int right = ink_status(FW - 34, 34, INK_TEXT);
    (void)ink_text(&merlin_title, 36, 34, ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)),
                   INK_TEXT, right - 60);
    if (!s->count) return;
    int n = (int)s->count, cols = (int)me_columns_for(s->count), rows = (n + cols - 1) / cols;
    int cw = (FW - 20 - ME_LEFT) / cols, rh = (FH - 74) / rows;
    int r = rh >= 90 ? 24 : rh >= 70 ? 19 : 14;
    const struct ink_font *font = cols >= 4 || rows >= 4 ? &merlin_note : &merlin_text;
#define ME_AT_X(i) (ME_LEFT + (i) % cols * cw + cw / 2)
#define ME_AT_Y(i) (62 + (i) / cols * rh + rh / 2 - 14)
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        me_socket(ME_AT_X(i), ME_AT_Y(i), r);
    }
    /* The cable's end goes straight from where it was last drawn to the chosen
     * socket, with no spring: however fast the presses come, it only follows. */
    static int end_x, end_y, from_x, from_y;
    static u64 moving;
    int to_x = ME_AT_X((int)s->sel), to_y = ME_AT_Y((int)s->sel);
    int p = s->t < 256 ? s->t : 256;
    if (fk_at.started != moving) {
        moving = fk_at.started;
        from_x = end_x, from_y = end_y;
    }
    if (p >= 256 || !moving) end_x = to_x, end_y = to_y;
    else end_x = from_x + (to_x - from_x) * p / 256, end_y = from_y + (to_y - from_y) * p / 256;
    int x = end_x, y = end_y;
    me_cable(84, 322, x, y, 46);
    me_socket(84, 322, 24);
    (void)fk_text_c(&merlin_note, 84, 362, "SOURCE", INK_SOFT, 120);
    me_knob(84, 112, -40000 + (int)s->sel * 5200 - s->off * 20, "SELECT");
    ink_box(52, 186, 118, 226, 5, ME_LCD);
    char number[8];
    fk_number(number, s->sel + 1U, 1);
    (void)fk_text_c(&merlin_lcd, 85, 206, number, ME_GREEN, 60);
    /* Names last, on their own plates, so that the cable never hides one. */
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int width = ink_width(font, row.name), max = cw - 10;
        if (width > max) width = max;
        int cx = ME_AT_X(i), cy = ME_AT_Y(i) + r + 15, on = i == (int)s->sel;
        ink_box(cx - width / 2 - 6, cy - 12, cx + width / 2 + 6, cy + 12, 4, on ? INK_TEXT : INK_BACK);
        (void)ink_text(font, cx - width / 2, cy, row.name, on ? 0xffffffU : INK_TEXT, max);
    }
#undef ME_AT_X
#undef ME_AT_Y
}

static void me_list(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    int is_game = 0;
    me_panel();
    int right = ink_status(FW - 34, 34, INK_TEXT);
    (void)ink_text(&merlin_title, 36, 34, ink_place(s->root, words, sizeof(words)), INK_TEXT, right - 60);
    ink_box(18, 60, 334, 424, 10, ME_DARK);
    if (!s->count) return;
    int first = (int)s->sel - ME_ROWS / 2;
    if (first > (int)s->count - ME_ROWS) first = (int)s->count - ME_ROWS;
    if (first < 0) first = 0;
    int lit = 0;
    for (int k = 0; k < ME_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 82 + k * 35, on = first + k == (int)s->sel;
        u32 tone = on ? 0xffffffU : 0xb4b0a6U;
        if (on) ink_box(26, y - 16, 326, y + 17, 6, 0x4a4a4aU), lit = y;
        ink_disc(42.0f, (float)y, 7.0f, on ? 0xff5a36U : 0x555555U);
        int end = 316;
        if (row.star) ink_icon(end - 8, y, XI_STAR, 17, tone), end -= 24;
        if (row.value[0]) end = fk_text_r(&merlin_note, end, y, row.value, tone, 130) - 8;
        else if (row.leads) end = fk_text_r(&merlin_text, end, y, ">", tone, 20) - 6;
        (void)ink_text(&merlin_text, 60, y, row.name, tone, end - 60);
    }
    if (!fk_row(s->sel, &row)) return;
    int x = 390, w = FW - x - 24;
    ink_box(x, 60, x + w, 312, 10, ME_LCD);
    int shown = fk_art(x + 14, 72, w - 28, 132);
    int y = shown ? 224 : 88, room = w - 32;
    (void)ink_text(&merlin_lcd, x + 16, y, row.name, ME_GREEN, room);
    if ((is_game = fk_game(&game))) {
        char line[64];
        (void)ink_text(&merlin_text, x + 16, y += 30,
                       join_facts(line, sizeof(line), game.system, " ", game.year), ME_GREEN, room);
        if (game.genre[0]) (void)ink_text(&merlin_text, x + 16, y += 26, game.genre, ME_GREEN, room);
        if (game.maker[0] && y < 270)
            (void)ink_text(&merlin_text, x + 16, y += 26, game.maker, ME_GREEN, room);
    } else if (row.value[0]) {
        (void)ink_text(&merlin_lcd, x + 16, y + 44, row.value, ME_GREEN, room);
    } else {
        u32 n = fk_behind(s->sel, behind, 7U);
        for (u32 i = 0U; i < n; i++)
            (void)ink_text(&merlin_text, x + 16, y += 28, behind[i], ME_GREEN, room);
    }
    me_knob(x + 50, 358, -40000 + (int)s->sel * 5200 - s->off * 20, "ROW");
    u32 length = 0U;
    length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    ink_box(x + 94, 338, x + 188, 378, 5, ME_LCD);
    (void)fk_text_c(&merlin_text, x + 141, 358, words, ME_GREEN, 90);
    if (is_game && game.players[0]) { /* its own row: a narrow screen has no room beside */
        ink_box(x + 94, 386, x + w, 420, 5, ME_LCD);
        (void)fk_text_c(&merlin_note, x + 94 + (w - 94) / 2, 403,
                        ink_note(game.players, words, sizeof(words)), ME_GREEN, w - 106);
    }
    if (lit) me_cable(334, lit, x + 4, 290, 36);
}

static void lk_draw(const struct fk *s) {
    if (s->home) me_home(s);
    else me_list(s);
}

static void lk_start(void) {
    me_panel();
    me_socket(84, 322, 24);
}
