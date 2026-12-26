/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Merlin: the menu as a patch panel (apps/merlin/README.md). Home is a board of
 * sockets and one orange cable, which swings to the socket the D-pad names. A
 * list is a sequencer: a lamp for each row, the cable from the lit one to a
 * green screen with what is known. Nothing moves at rest. */

#define INK_PAPER 0xc9c6beU
#define INK_TEXT 0x222222U
#define INK_SOFT 0x55524aU
#define INK_BACK 0xece8ddU
#define INK_HUE 0xc9500fU
#define LK_MS 170U
#define LK_RADIUS 6
#include "../flock/kit.h"
#include "assets.generated.h"
#include "parts.generated.h" /* jacks, knob, screws, plug and lamps */
#include "../bird-level-draw.h"

#define ME_CABLE 0xf26a1bU
#define ME_LCD 0x1c2b1cU
#define ME_GREEN 0x7dff8aU
#define ME_DARK 0x2b2b2bU
#define ME_ROWS 10
#define ME_LEFT 172          /* the sockets' module starts here */

static u32 me_columns_for(u32 count) {
    return count <= 4U ? 2U : count <= 9U ? 3U : count <= 16U ? 4U : 5U;
}

static u32 lk_columns(void) {
    return view == VIEW_MENU && !menu_page ? me_columns_for(current_count()) : 0U;
}

/* A part drawn by parts.py, its middle at (cx,cy). */
static void me_part(int cx, int cy, const u32 *part, int size) {
    fk_part(cx - size / 2, cy - size / 2, part, size, size);
}

static u32 me_noise(u32 x, u32 y) {
    u32 h = x * 73856093U ^ y * 19349663U;
    h = (h ^ h >> 13) * 0x5bd1e995U;
    return h >> 24;
}

/* What years of a screwdriver leave: a ring rubbed dull under the head and a
 * few bright nicks around it. */
static void me_worn(int cx, int cy, int black) {
    for (int dy = -15; dy <= 15; dy++)
        for (int dx = -15; dx <= 15; dx++) {
            int d = dx * dx + dy * dy, px = cx + dx, py = cy + dy;
            if (d > 225 || d < 64 || px < 0 || px >= ink_w || py < ink_top || py >= ink_end) continue;
            u32 n = me_noise((u32)px * 3U, (u32)py * 5U);
            u32 *out = ink_to + py * ink_w + px;
            if (n < 150U) *out = ink_mix(*out, 0x000000U, (black ? 40U : 20U) * (225U - (u32)d) / 161U);
        }
    for (int k = 0; k < 6; k++) {
        u32 n = me_noise((u32)(cx + k * 19), (u32)(cy + k * 7));
        int a = (int)n * 257 + k * 9000, r = 11 + (int)(n % 7U);
        int x = cx + fk_cos(a) * r / 32768, y = cy + fk_sin(a) * r / 32768;
        fk_line(x, y, x + fk_cos(a + 17000) * (3 + (int)(n % 5U)) / 32768,
                y + fk_sin(a + 17000) * (3 + (int)(n % 5U)) / 32768, 1,
                black ? 0x8a8a8aU : k % 2 ? 0xf8f6f0U : 0x8a867dU);
    }
}

/* One module of the rack: brushed aluminium (or, `black`, a powder coat) with a
 * lit top and left edge, a shaded bottom and right, and a screw in each corner. */
static void me_module(int x0, int y0, int x1, int y1, int black) {
    /* What depends on the column alone is worked out once, and the brush's
     * runs once a line, so that the plate's own loop holds only sums the
     * compiler can do several pixels at a time. */
    static int aslant[FW], run[FW];
    int w = x1 - x0;
    for (int i = 0; i < w; i++) aslant[i] = i * 20 / w - 6;
    for (int y = y0; y < y1; y++) {
        u32 *out = ink_to + y * ink_w + x0;
        int down = (y - y0) * 34 / (y1 - y0);
        if (black) {
            for (int i = 0; i < w; i++) {
                /* The light comes from the top left and falls away. */
                int tone = 46 - (down + aslant[i]) / 2 +
                           (int)(me_noise((u32)(x0 + i) / 2U, (u32)y / 2U) % 15U) - 7;
                out[i] = (u32)tone * 0x010101U;
            }
            continue;
        }
        /* The brush's long strokes: one tone for a line, broken along it. */
        int line = (int)(me_noise(7U, (u32)y) % 13U) - 6;
        for (int i = 0; i < w;) {
            u32 at = (u32)(x0 + i + y * 37), stroke = at / 23U;
            int tone = (int)(me_noise(stroke, (u32)y) % 9U) - 4;
            for (u32 left = 23U - at % 23U; left && i < w; left--) run[i++] = tone;
        }
        for (int i = 0; i < w; i++) {
            u32 grain = me_noise((u32)(x0 + i), (u32)y);
            /* For this 0..255 noise, grain * 373 >> 12 is exactly grain / 11. */
            u32 rest = grain - (grain * 373U >> 12) * 11U;
            int tone = 220 - down - aslant[i] + line + run[i] + (int)rest - 5;
            out[i] = (u32)tone << 16 | (u32)(tone - 2) << 8 | (u32)(tone - 7);
        }
    }
    u32 high = black ? 0x6a6a6aU : 0xf4f2ecU, low = black ? 0x0c0c0cU : 0x76726aU;
    ink_fill(x0, y0, x1, y0 + 2, high, 256U), ink_fill(x0, y0, x0 + 2, y1, high, 256U);
    ink_fill(x0, y1 - 3, x1, y1, low, 256U), ink_fill(x1 - 3, y0, x1, y1, low, 256U);
    for (int k = 0; k < 4; k++) {
        int sx = k & 1 ? x1 - 18 : x0 + 17, sy = k & 2 ? y1 - 18 : y0 + 17;
        me_worn(sx, sy, black);
        me_part(sx, sy, me_screw, ME_SCREW);
    }
}

/* A screen let into the panel: its bezel, the glass and the shade under its lip. */
static void me_screen(int x0, int y0, int x1, int y1) {
    ink_box(x0 - 7, y0 - 7, x1 + 7, y1 + 7, 9, 0x8d8a82U);
    ink_box(x0 - 7, y0 - 5, x1 + 7, y1 + 7, 9, 0xe9e7e0U);
    ink_box(x0 - 5, y0 - 5, x1 + 5, y1 + 5, 8, 0x17181aU);
    ink_fill(x0, y0, x1, y1, ME_LCD, 256U);
    ink_fill(x0, y0, x1, y0 + 4, 0x0a120aU, 200U);
    ink_fill(x0, y0, x0 + 3, y1, 0x0a120aU, 160U);
    for (int y = y0 + 5; y < y1; y += 3) ink_fill(x0 + 3, y, x1, y + 1, 0x000000U, 34U);
}

/* The panel itself never moves: painted once for each of its two layouts and
 * kept, so that a frame only copies it. */
static void me_panel(int list) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted = -1;
    if (painted == list) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    if (list) {
        me_module(0, 0, 352, FH, 1);
        me_module(352, 0, FW, FH, 0);
    } else {
        me_module(0, 0, ME_LEFT - 2, FH, 0);
        me_module(ME_LEFT - 2, 0, FW, FH, 0);
    }
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = list;
}

/* A patch cable from (x0,y0) to a plug at (x1,y1), `sag` pixels of slack: its
 * soft shadow on the panel, a dark edge, the sleeve and the light along it. */
static void me_cable(int x0, int y0, int x1, int y1, int sag) {
    int low = (y0 > y1 ? y0 : y1) + sag;
    int c[4][2] = {{x0, y0}, {x0, low}, {x1 - 30, low}, {x1, y1}};
    int at[25][2];
    for (int k = 0; k <= 24; k++) {
        long u = k * 256 / 24, v = 256 - u;
        long w[4] = {v * v * v, 3 * v * v * u, 3 * v * u * u, u * u * u}; /* together 256 cubed */
        for (int a = 0; a < 2; a++)
            at[k][a] = (int)((c[0][a] * w[0] + c[1][a] * w[1] + c[2][a] * w[2] + c[3][a] * w[3] +
                              (1L << 23)) >> 24);
    }
    at[24][0] = x1, at[24][1] = y1;
    /* The shadow darkens whatever it lies on, so each pixel only once. */
    for (int k = 1; k <= 24; k++) {
        int bx = at[k][0] + 9, by = at[k][1] + 13, ax = at[k - 1][0] + 9, ay = at[k - 1][1] + 13;
        int steps = (bx > ax ? bx - ax : ax - bx) / 3 + (by > ay ? by - ay : ay - by) / 3 + 1;
        for (int n = 0; n < steps; n++) {
            int x = ax + (bx - ax) * n / steps, y = ay + (by - ay) * n / steps;
            for (int dy = -6; dy <= 6; dy++)
                for (int dx = -6; dx <= 6; dx++) {
                    int px = x + dx, py = y + dy;
                    if (dx * dx + dy * dy > 36 || px < 0 || px >= ink_w || py < ink_top || py >= ink_end)
                        continue;
                    u32 *out = ink_to + py * ink_w + px;
                    if (*out >> 24) continue;
                    *out = 0x01000000U | ink_mix(*out, 0x000000U, 62U);
                }
        }
    }
    static const struct { int off, thick; u32 tone; } coat[3] = {
        {0, 13, 0x7a2e04U}, {0, 9, ME_CABLE}, {-2, 3, 0xffb27aU}};
    for (int n = 0; n < 3; n++)
        for (int k = 1; k <= 24; k++)
            fk_line(at[k - 1][0] + coat[n].off, at[k - 1][1] + coat[n].off, at[k][0] + coat[n].off,
                    at[k][1] + coat[n].off, coat[n].thick, coat[n].tone);
    me_part(x1, y1, me_plug, ME_PLUG);
}

/* The knob's cap is one picture; only its white line turns. */
static void me_dial(int x, int y, int turn, const char *label) {
    for (int k = 0; k <= 10; k++) { /* the printed scale */
        int a = 24576 + k * 4915;
        fk_line(x + fk_cos(a) * 47 / 32768, y + fk_sin(a) * 47 / 32768, x + fk_cos(a) * 53 / 32768,
                y + fk_sin(a) * 53 / 32768, 2, 0x2a2a2aU);
    }
    me_part(x, y, me_knob, ME_KNOB);
    fk_line(x + fk_cos(turn) * 8 / 32768, y + fk_sin(turn) * 8 / 32768,
            x + fk_cos(turn) * 25 / 32768, y + fk_sin(turn) * 25 / 32768, 4, 0xfaf8f0U);
    (void)fk_text_c(&merlin_note, x, y + 64, label, INK_TEXT, 130);
}

/* A strip of printed label stuck to the panel, its middle at (cx,cy). */
static void me_label(const struct ink_font *font, int cx, int cy, const char *name, int on, int max) {
    int width = ink_width(font, name);
    if (width > max) width = max;
    int x0 = cx - width / 2 - 6, x1 = cx + (width + 1) / 2 + 6;
    ink_box(x0 + 1, cy - 9, x1 + 2, cy + 13, 3, 0x76726aU);
    ink_box(x0, cy - 11, x1, cy + 11, 3, on ? INK_TEXT : 0xedeae0U);
    (void)ink_text(font, cx - width / 2, cy, name, on ? 0xf6f4eeU : INK_TEXT, max);
}

static void me_home(const struct fk *s) {
    char words[96];
    struct fk_row row;
    me_panel(0);
    int right = ink_status(FW - 40, 34, INK_TEXT);
    (void)ink_text(&merlin_title, ME_LEFT + 34, 34,
                   ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)), INK_TEXT,
                   right - ME_LEFT - 60);
    ink_fill(ME_LEFT + 32, 52, FW - 40, 54, INK_TEXT, 256U);
    if (!s->count) return;
    int n = (int)s->count, cols = (int)me_columns_for(s->count), rows = (n + cols - 1) / cols;
    int cw = (FW - 30 - ME_LEFT) / cols, rh = (FH - 82) / rows;
    int big = rh >= 90;
    int r = big ? 27 : 19;
    const struct ink_font *font = cols >= 4 || rows >= 4 ? &merlin_note : &merlin_text;
#define ME_AT_X(i) (ME_LEFT + (i) % cols * cw + cw / 2)
#define ME_AT_Y(i) (62 + (i) / cols * rh + rh / 2 + (rows >= 5 ? 8 : 12)) /* names above */
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        me_part(ME_AT_X(i), ME_AT_Y(i), big ? me_jack : me_jack_small, big ? ME_JACK : ME_JACK_SMALL);
        me_part(ME_AT_X(i) - r - 8, ME_AT_Y(i) - r + 2, i == (int)s->sel ? me_lamp_on : me_lamp_off, ME_LAMP_ON);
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
    me_part(84, 322, me_jack, ME_JACK);
    me_dial(84, 112, -40000 + (int)s->sel * 5200 - s->off * 20, "SELECT");
    me_screen(52, 194, 118, 228);
    char number[8];
    fk_number(number, s->sel + 1U, 1);
    (void)fk_text_c(&merlin_lcd, 85, 211, number, ME_GREEN, 60);
    me_cable(84, 322, x, y, 46);
    /* The names after the cable, each on its own label strip: the cable passes
     * under them and never hides one. */
    me_label(&merlin_note, 84, 392, "SOURCE", 0, 120);
    for (int i = 0; i < n; i++) {
        if (!fk_row((u32)i, &row)) continue;
        int width = ink_width(font, row.name), max = cw - 10;
        if (width > max) width = max;
        int cx = ME_AT_X(i), cy = ME_AT_Y(i) - r - (big ? 17 : 13), on = i == (int)s->sel;
        me_label(font, cx, cy, row.name, on, max);
    }
#undef ME_AT_X
#undef ME_AT_Y
}

static void me_list(const struct fk *s) {
    char words[96], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    int is_game = 0;
    me_panel(1);
    int right = ink_status(FW - 40, 34, INK_TEXT);
    const char *place = ink_place(s->root, words, sizeof(words));
    (void)ink_text(ink_width(&merlin_title, place) > right - 396 ? &merlin_note : &merlin_title, 386, 34,
                   place, INK_TEXT, right - 392);
    if (!s->count) return;
    int first = (int)s->sel - ME_ROWS / 2;
    if (first > (int)s->count - ME_ROWS) first = (int)s->count - ME_ROWS;
    if (first < 0) first = 0;
    int lit = 0;
    for (int k = 0; k < ME_ROWS && first + k < (int)s->count; k++) {
        if (!fk_row((u32)(first + k), &row)) continue;
        int y = 50 + k * 36, on = first + k == (int)s->sel;
        u32 tone = on ? 0xffffffU : 0xb4b0a6U;
        if (on) ink_box(52, y - 16, 322, y + 17, 4, 0x55524cU), look_chosen(y - 16, y + 17), lit = y;
        me_part(38, y, on ? me_lamp_on : me_lamp_off, ME_LAMP_ON);
        int end = 312;
        if (row.star) ink_icon(end - 8, y, XI_STAR, 17, tone), end -= 24;
        if (row.value[0]) end = fk_text_r(&merlin_note, end, y, row.value, tone, 130) - 8;
        else if (row.leads) end = fk_text_r(&merlin_text, end, y, ">", tone, 20) - 6;
        (void)ink_text(&merlin_text, 62, y, row.name, tone, end - 62);
    }
    if (!fk_row(s->sel, &row)) return;
    int x = 392, w = FW - x - 34;
    me_screen(x, 66, x + w, 306);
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
    me_dial(x + 46, 362, -40000 + (int)s->sel * 5200 - s->off * 20, "ROW");
    u32 length = 0U;
    length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    me_screen(x + 112, 334, x + w - 2, 364);
    (void)fk_text_c(&merlin_text, x + 112 + (w - 114) / 2, 349, words, ME_GREEN, 90);
    if (is_game && game.players[0]) { /* its own row: a narrow screen has no room beside */
        me_screen(x + 112, 382, x + w - 2, 408);
        (void)fk_text_c(&merlin_note, x + 112 + (w - 114) / 2, 395,
                        ink_note(game.players, words, sizeof(words)), ME_GREEN, w - 106);
    }
    if (lit) {
        me_part(338, lit, me_jack_small, ME_JACK_SMALL);
        me_cable(338, lit, x - 2, 298, 36);
    }
}

/* The knob a screen has, told by a few pixels of its cap that the white line
 * never crosses: anything else there (search, the details page) has none. */
static int me_knob_at(const u32 *under, int cx, int cy) {
    static const signed char at[4][2] = {{0, 0}, {0, -34}, {0, 34}, {-34, 0}};
    for (int k = 0; k < 4; k++) {
        u32 part = me_knob[(ME_KNOB / 2 + at[k][1]) * ME_KNOB + ME_KNOB / 2 + at[k][0]];
        u32 seen = under[(cy + at[k][1]) * (int)RG34XX_FB_WIDTH + INK_SX + cx + at[k][0]];
        if ((part >> 24) != 255U || ((part ^ seen) & 0xffffffU)) return 0;
    }
    return 1;
}

static void me_rect(void *to, int x, int y, int w, int h, unsigned colour) {
    (void)to;
    rectangle(x, y, w, h, colour);
}

/* A volume or brightness press turns the knob to the new level, renames its
 * label and writes the number on the green screen beside it, straight onto the
 * screen; the launcher puts the screen back after about a second. */
static struct quick_rect look_level(const struct level_view *v) {
    int list = me_knob_at(v->under, 438, 362);
    if (!list && !me_knob_at(v->under, 84, 112)) {
        static const struct bird_level_colours plain = {INK_BACK, INK_TEXT, INK_HUE, INK_PAPER, INK_TEXT};
        struct quick_rect bar = {((int)RG34XX_FB_WIDTH - BIRD_LEVEL_W) / 2, BIRD_LEVEL_TOP,
                                 ((int)RG34XX_FB_WIDTH + BIRD_LEVEL_W) / 2,
                                 BIRD_LEVEL_TOP + BIRD_LEVEL_H};
        bird_level_draw(me_rect, 0, bar.x0, bar.y0, v->kind, v->percent, &plain);
        return bar;
    }
    ink_into((u32 *)(void *)fb, (int)RG34XX_FB_WIDTH, FH);
    int cx = INK_SX + (list ? 438 : 84), cy = list ? 362 : 112;
    int turn = 24576 + 49150 * (int)v->percent / 100; /* the printed scale's ends */
    me_dial(cx, cy, turn, "");
    for (int k = 0; k <= 10; k++) { /* the scale fills up to the level */
        if (k * 10 > (int)v->percent) break;
        int a = 24576 + k * 4915;
        fk_line(cx + fk_cos(a) * 47 / 32768, cy + fk_sin(a) * 47 / 32768,
                cx + fk_cos(a) * 54 / 32768, cy + fk_sin(a) * 54 / 32768, 3, ME_CABLE);
    }
    char words[96];
    me_label(&merlin_note, cx, cy + 64,
             ink_note(v->kind ? "BRIGHTNESS" : "VOLUME", words, sizeof(words)), 1, 130);
    char number[8];
    fk_number(number, v->percent, 1);
    if (list) { /* the row counter's screen reads the level meanwhile */
        int x = INK_SX + 392 + 112, right = INK_SX + FW - 36;
        me_screen(x, 334, right, 364);
        (void)fk_text_c(&merlin_lcd, (x + right) / 2, 349, number, ME_GREEN, right - x);
        return (struct quick_rect){cx - 60, 304, right + 8, FH};
    }
    me_screen(INK_SX + 52, 194, INK_SX + 118, 228);
    (void)fk_text_c(&merlin_lcd, INK_SX + 85, 211, number, ME_GREEN, 60);
    return (struct quick_rect){cx - 68, cy - 58, cx + 68, 236};
}

static void lk_draw(const struct fk *s) {
    if (s->home) me_home(s);
    else me_list(s);
}

static void lk_start(void) {
    me_panel(0);
    me_part(84, 322, me_jack, ME_JACK);
}
