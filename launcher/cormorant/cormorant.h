/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Cormorant: the menu as a see-through pocket player (apps/cormorant/README.md).
 * A blue shell, a green-grey segment screen in big dot letters and a jog wheel
 * that turns one notch with each press. A menu is the list on that screen; a
 * list of games shows one track at a time, its picture on the disc below.
 * Nothing moves at rest. */

#define INK_PAPER 0xa9bd9aU
#define INK_TEXT 0x1d2a1aU
#define INK_SOFT 0x4a5d42U
#define INK_BACK 0xc9d6c0U
#define INK_HUE 0x2f6a94U
#define LK_MS 100U
#define LK_RADIUS 8
/* The hints stand on the shell itself. */
#define INK_OWN_FOOT
#define FOOT_WORD 0xf2faffU
#define FOOT_DISC 0xeaf6ffU
#define FOOT_LETTER 0x17405fU
#define FOOT_TEXT 0xf2faffU
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "assets.generated.h"

#define CO_GLASS 0xa9bd9aU
#define CO_DIM 0x5d7153U
#define CO_RULE 0x2c3b28U
#define CO_WHITE 0xeaf6ffU

/* A disc or a ring with a soft edge, `share` of 256 of `tone`. */
static void co_ring(int cx, int cy, int out, int in, u32 tone, u32 share) {
    for (int y = cy - out - 1; y <= cy + out + 1; y++) {
        if (y < ink_top || y >= ink_end || y < 0) continue;
        for (int x = cx - out - 1; x <= cx + out + 1; x++) {
            if (x < 0 || x >= ink_w) continue;
            float dx = (float)(x - cx), dy = (float)(y - cy);
            float d = ink_sqrt(dx * dx + dy * dy);
            float c = (float)out + 0.5f - d, i = d - (float)in + 0.5f;
            if (in && i < c) c = i;
            if (c <= 0.0f) continue;
            u32 *at = ink_to + y * ink_w + x;
            *at = ink_mix(*at, tone, (u32)((float)share * (c > 1.0f ? 1.0f : c)));
        }
    }
}

/* The shell's slanted shade, for `rows` rows from the screen's `top`. */
static void co_shade(int top, int rows) {
    u32 step[257];
    for (int t = 0; t <= 256; t++)
        step[t] = 0xff000000U | (t < 115 ? ink_mix(0x7fb6d9U, 0x3f7faeU, (u32)(t * 256 / 115))
                                        : ink_mix(0x3f7faeU, 0x27567fU, (u32)((t - 115) * 256 / 141)));
    const long length = 720L * 720L + 480L * 480L;
    u32 across = (u32)(720L * 256 * 65536 / length), down = (u32)(480L * 256 * 65536 / length);
    for (int y = 0; y < rows; y++) {
        u32 at = (u32)(y + top) * down;
        for (int x = 0; x < FW; x++, at += across)
            ink_to[y * FW + x] = step[at >> 16 > 256U ? 256U : at >> 16];
    }
}

static void co_solid(int x, int y, int r, u32 tone) {
    ink_disc((float)x, (float)y, (float)r, tone);
}

/* The clear blue shell: the sketch's slanted shade, its gears faintly inside and
 * a gleam along the top. Painted once and kept. */
static void co_shell(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (painted) {
        for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
        return;
    }
    co_shade(0, FH);
    static const short gears[3][3] = {{615, 354, 90}, {90, 405, 42}, {180, 420, 27}};
    for (int i = 0; i < 3; i++) {
        int x = gears[i][0] - (720 - FW), y = gears[i][1], r = gears[i][2];
        if (i) x = gears[i][0];
        co_ring(x, y, r + 4, r - 5, 0xe8f6ffU, 64U);
        co_ring(x, y, r * 35 / 100, 0, 0xe8f6ffU, 64U);
    }
    ink_box(24, 9, FW - 24, 27, 9, ink_mix(0x77afd3U, 0xffffffU, 90U));
    /* The shell's round corners, dark beyond them. */
    for (int y = 0; y < 30; y++)
        for (int x = 0; x < 30; x++) {
            int d = (30 - x) * (30 - x) + (30 - y) * (30 - y);
            if (d <= 900) continue;
            ink_to[y * FW + x] = ink_to[y * FW + FW - 1 - x] = 0xff0d1c2aU;
        }
    /* The wheel's still parts; its dimples are drawn as it turns. */
    co_solid(FW - 114, 240, 78, 0xdfe8eeU);
    co_solid(FW - 114, 240, 63, 0xaebcc6U);
    co_solid(FW - 114, 240, 27, 0xeef4f8U);
    for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
    painted = 1;
}

/* The screen in its pale rim. */
static void co_glass(int x, int y, int w, int h) {
    fn_shadow(x - 12, y - 12, x + w + 12, y + h + 12, 6, 10, 80U);
    ink_box(x - 12, y - 12, x + w + 12, y + h + 12, 15, 0xc9d6deU);
    ink_box(x, y, x + w, y + h, 6, CO_GLASS);
    ink_fill(x + 4, y, x + w - 4, y + 3, 0x243020U, 46U);
}

static void co_wheel(const struct fk *s) {
    int x = FW - 114, y = 240;
    int turn = ((int)s->sel * 256 - s->off) * 5215 / 256; /* half a radian a press */
    for (int k = 0; k < 12; k++) {
        int a = turn + k * 65536 / 12;
        co_solid(x + fk_cos(a) * 48 / 32768, y + fk_sin(a) * 48 / 32768, 5, 0x7b8b97U);
    }
    (void)fk_text_c(&cormorant_note, x, 345, "JOG", CO_WHITE, 80);
}

static void co_plate(void) {
    (void)ink_text(&cormorant_note, 42, 420, "PLAY BIRD  MZ-34", CO_WHITE, 320);
}

/* A menu: the rows on the glass, the chosen one in the middle and large. */
static void co_menu(const struct fk *s) {
    char words[160], behind[9][48];
    struct fk_row row;
    int x = 42, y = 66, w = FW - 270;
    co_glass(x, y, w, 312);
    const char *head = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                               : ink_place(s->root, words, sizeof(words));
    (void)ink_text(&cormorant_note, x + 12, 86, head, CO_RULE, w - 190);
    (void)ink_status(x + w - 10, 86, CO_RULE);
    ink_fill(x + 12, 102, x + w - 12, 104, CO_RULE, 256U);
    ink_fill(x + 12, 345, x + w - 12, 347, CO_RULE, 256U);
    co_wheel(s);
    co_plate();
    if (!s->count) return;
    int n = (int)s->count;
    /* Use the LCD rows themselves as the target. Both mask glyphs and the
     * menu's coded glyphs then share the same physical clip. */
    u32 *screen = ink_to;
    int screen_width = ink_w, screen_height = ink_h;
    ink_into(screen + 108 * screen_width, screen_width, 342 - 108);
    for (int k = -3; k <= 3; k++) {
        int i = (int)s->sel + k;
        if (s->home && n >= 7) i = ((i % n) + n) % n;
        else if (i < 0 || i >= n) continue;
        if (!fk_row((u32)i, &row)) continue;
        int at = 224 - 108 + k * 57 - s->off * 57 / 256;
        u32 tone = !k ? INK_TEXT : CO_DIM;
        int end = x + w - 14;
        if (row.star) ink_icon(end - 9, at, XI_STAR, 20, tone), end -= 28;
        if (row.value[0]) end = fk_text_r(&cormorant_note, end, at, row.value, tone, w / 2 - 30) - 10;
        if (!k) {
            int p[3][2] = {{x + 10, at - 10}, {x + 23, at}, {x + 10, at + 10}};
            fk_poly(p, 3, INK_TEXT, 256U);
        }
        (void)ink_text(!k ? &cormorant_big : &cormorant_text, x + 30, at, row.name, tone, end - x - 30);
    }
    ink_into(screen, screen_width, screen_height);
    if (!fk_row(s->sel, &row)) return;
    u32 found = fk_behind(s->sel, behind, 9U), length = 0U;
    for (u32 i = 0U; i < found; i++) {
        if (length && length + 3U < sizeof(words)) words[length++] = ',', words[length++] = ' ';
        for (u32 j = 0U; behind[i][j] && length + 1U < sizeof(words); j++) words[length++] = behind[i][j];
    }
    words[length] = 0;
    (void)ink_text(&cormorant_note, x + 12, 364, words, CO_RULE, w - 24);
}

/* The disc, with the chosen game's picture set square on it, or the row's icon. */
static void co_disc(int cx, int cy, u32 icon) {
    co_solid(cx, cy, 68, 0xdfe8eeU);
    if (!fk_art(cx - 40, cy - 40, 80, 80)) ink_icon(cx, cy, icon, 72, 0x27567fU);
    co_solid(cx, cy, 14, 0xdfe8eeU);
}

static void co_triangle(int x, int y) {
    int p[3][2] = {{x, y - 12}, {x + 19, y}, {x, y + 12}};
    fk_poly(p, 3, 0xffffffU, 256U);
}

/* One track at a time: a game. */
static void co_track(const struct fk *s) {
    char words[96], line[96];
    struct fk_row row;
    struct fk_game game;
    int x = 42, y = 48, w = FW - 270, room = w - 24;
    co_glass(x, y, w, 246);
    co_wheel(s);
    if (!fk_row(s->sel, &row)) return;
    u32 length = 0U;
    for (const char *t = "TRACK "; *t; t++) words[length++] = *t;
    if (s->sel + 1U < 10U) words[length++] = '0';
    length = append_number(words, length, s->sel + 1U);
    words[length++] = '/';
    length = append_number(words, length, s->count);
    words[length] = 0;
    (void)ink_text(&cormorant_note, x + 12, 70, words, CO_RULE, w - 190);
    (void)ink_status(x + w - 10, 70, CO_RULE);
    (void)ink_text(&cormorant_name, x + 12, 118, row.name, INK_TEXT, room);
    if (fk_game(&game)) {
        (void)ink_text(&cormorant_text, x + 12, 163,
                       join_facts(line, sizeof(line), game.system, "  ", game.year), INK_TEXT, room);
        const char *players = game.players[0] ? ink_note(game.players, words, sizeof(words)) : "";
        (void)ink_text(&cormorant_note, x + 12, 197,
                       join_facts(line, sizeof(line), game.genre, "  ", players), INK_TEXT, room);
        (void)ink_text(&cormorant_text, x + 12, 236, game.maker, INK_TEXT, room);
    }
    if (row.star) {
        ink_icon(x + 20, 273, XI_STAR, 18, CO_RULE);
    }
    co_disc(180, 368, row.icon);
    int tx = 276;
    ink_box(tx, 332, tx + 216, 404, 12, 0x6296bcU);
    co_triangle(tx + 36, 368);
    ink_fill(tx + 92, 358, tx + 112, 378, 0xffffffU, 256U);
    co_triangle(tx + 150, 368);
    co_triangle(tx + 169, 368);
}

static void ink_own_foot(void) {
    co_shade(INK_FOOT, INK_SH - INK_FOOT);
    for (int y = 10; y < INK_SH - INK_FOOT; y++)
        for (int x = 0; x < 30; x++) {
            int d = (30 - x) * (30 - x) + (y - 9) * (y - 9);
            if (d > 900) ink_to[y * INK_SW + x] = ink_to[y * INK_SW + INK_SW - 1 - x] = 0xff0d1c2aU;
        }
}

static void lk_draw(const struct fk *s) {
    struct fk_row first;
    co_shell();
    if (!s->home && s->count && fk_row(0U, &first) && first.game) co_track(s);
    else co_menu(s);
}

static void lk_start(void) {
    co_shell();
    co_glass(42, 66, FW - 270, 312);
}
