/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pipit: the menu as a little game store walked in first person
 * (apps/pipit/README.md). Home is the shop floor, where each part of the menu
 * has its own corner; a page is an aisle, its rows cases on two shelves.
 * Everything is drawn here, at 240 x 160: there are no picture files.
 * Nothing moves unless a button is held or something is on its way. Part of
 * bird-launcher.c. */
#include "raster.h"

#define PP_MS 16U            /* a frame while something moves */
#define PP_ENTER_MS 180U     /* coming into a place */
#define PP_SCROLL_MS 140U    /* along an aisle */
#define PP_GLIDE_MS 260U     /* L1 and R1 */
#define PP_TAP_MS 140U       /* what one tap walks */
#define PP_WALK 2.8f         /* units a second */
#define PP_TURN 2.0f         /* radians a second */
#define PP_EYE 1.5f
#define PP_HALF 5.5f         /* the shop: -5.5..5.5 by 0..8.5, 3 high */
#define PP_DEEP 8.5f
#define PP_STATIONS 18U
#define PP_VSYNC 0x40044620UL
#define PP_STICK 500

enum {
    PK_SHELF, PK_RECORDS, PK_MAGS, PK_TV, PK_BENCH, PK_TOOLS, PK_BIN, PK_COUNTER, PK_DOOR, PK_KINDS
};

#define PP_WHITE 0xf4f1e4U
#define PP_INK 0x16122aU
#define PP_GOLD 0xffd23fU
#define PP_DIM 0x9a93b8U
#define PP_BAR 0x241c40U
#define PP_HOLE 0xff000000U

/* ---- letters: the menu's own blocky ones, at one texel a dot ---- */

#define PP_LINE 16
static u32 pp_letters[RG34XX_FB_WIDTH * PP_LINE];

/* At most `limit` letters into a picture `wide` x `high`; two dots where a name
 * goes on. `top` is where the letters' top row goes. upper: a name from the
 * card, whose small letters these capitals don't have. */
static void pp_write(u32 *to, int wide, int high, int x, int top, const char *text, u32 tone,
                     u32 limit, int upper) {
    char line[48];
    u32 n = 0U;
    volatile u8 *display = fb;
    if (limit > sizeof(line) - 1U) limit = sizeof(line) - 1U;
    for (; text[n] && n < limit; n++) {
        char c = text[n];
        line[n] = upper && c >= 'a' && c <= 'z' ? (char)(c - 32) : c;
    }
    if (text[n] && n > 2U) line[n - 1U] = line[n - 2U] = '.';
    line[n] = 0;
    if (!n) return;
    for (u32 i = 0U; i < (u32)RG34XX_FB_WIDTH * PP_LINE; i++) pp_letters[i] = 0U;
    fb = (volatile u8 *)pp_letters;
    draw_text_limited(0, 4, line, 1, 0xffffffU, n);
    fb = display;
    for (int row = 0; row < PP_LINE; row++) {
        int y = top + row - 4;
        if (y < 0 || y >= high) continue;
        for (int column = 0; column < (int)n * 6; column++) {
            if (x + column < 0 || x + column >= wide) continue;
            if (pp_letters[row * (int)RG34XX_FB_WIDTH + column]) to[y * wide + x + column] = tone;
        }
    }
}

static u32 pp_length(const char *text, u32 limit) {
    u32 n = 0U;
    while (text[n] && n < limit) n++;
    return n;
}

static void pp_text(int x, int y, const char *text, u32 tone, u32 limit, int upper) {
    pp_write(pp_screen, PP_W, PP_H, x, y, text, tone, limit, upper);
}

/* ---- what a row is called ---- */

static int pp_is_name(u32 item) { /* from the card, not one of the menu's words */
    return item < ITEM_NODE || item >= ITEM_SYSTEM;
}

static const char *pp_name(u32 item) {
    const char *name = item == ITEM_NONE ? 0 : item_name(item);
    return name ? name : "";
}

static u32 pp_item(u32 row) {
    return row < current_count() ? item_on_row(row) : ITEM_NONE;
}

/* A setting or a fact: its name, and its value in *value. */
static const char *pp_value(u32 item, char *name, u32 room, const char **value) {
    const char *full = pp_name(item);
    const struct menu_node *node;
    const char *text;
    u32 n = 0U;
    *value = 0;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return full;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return full;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return full;
    text += string_length(node->label) < string_length(text) ? string_length(node->label) : 0U;
    while (*text == ' ' || *text == ':') text++;
    *value = text;
    for (; node->label[n] && n + 1U < room; n++) name[n] = node->label[n];
    name[n] = 0;
    return name;
}

/* ---- textures, all made here ---- */

#define PP_TEX(name, width, height) \
    static u32 name##_px[(width) * (height)]; \
    static const struct pp_tex name = {name##_px, width, height}

PP_TEX(pp_wall_tex, 16, 48);
PP_TEX(pp_floor_tex, 16, 16);
PP_TEX(pp_ceil_tex, 16, 16);
PP_TEX(pp_light_tex, 8, 8);
PP_TEX(pp_wood_tex, 16, 16);
PP_TEX(pp_aisle_tex, 32, 48);
PP_TEX(pp_board_tex, 8, 8);
PP_TEX(pp_logo_tex, 80, 15);
PP_TEX(pp_poster_a, 24, 32);
PP_TEX(pp_poster_b, 24, 32);

static u32 pp_front_px[PK_KINDS][48 * 40];
static struct pp_tex pp_front[PK_KINDS];
static u32 pp_over_px[PK_KINDS][48 * 16];
static struct pp_tex pp_over[PK_KINDS];

#define PP_SIGN_W 100
#define PP_SIGN_H 13
static u32 pp_sign_px[PP_STATIONS][PP_SIGN_W * PP_SIGN_H];
static struct pp_tex pp_sign[PP_STATIONS];
static int pp_sign_wide[PP_STATIONS];

static const u32 pp_hues[10] = {
    0xd8453cU, 0x2f7fd8U, 0x2fa65aU, 0xe98a1cU, 0x8b56c9U, 0x1ca3a0U, 0xd2448cU, 0x6a7188U,
    0xc9a21cU, 0x4a55b8U,
};

static void pp_box2d(u32 *to, int wide, int x0, int y0, int x1, int y1, u32 tone) {
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) to[y * wide + x] = tone;
}

/* A number that looks like chance and is the same every time. */
static u32 pp_chance(u32 n) {
    n = (n ^ 61U) ^ (n >> 16);
    n *= 9U;
    n ^= n >> 4;
    n *= 0x27d4eb2dU;
    return n ^ (n >> 15);
}

/* A game case seen from the front, small: a spine, a label and a picture. */
static void pp_little_case(u32 *to, int wide, int x, int y, int w, int h, u32 seed) {
    u32 tone = pp_hues[pp_chance(seed) % 10U];
    pp_box2d(to, wide, x, y, x + w, y + h, tone);
    pp_box2d(to, wide, x, y, x + 1, y + h, pp_lit(tone, 160U));
    pp_box2d(to, wide, x + 2, y + 2, x + w - 1, y + 4, PP_WHITE);
    pp_box2d(to, wide, x + 2, y + h / 2, x + w - 1, y + h - 2, pp_lit(tone, 320U));
}

static void pp_poster(u32 *to, u32 back, u32 figure) {
    pp_box2d(to, 24, 0, 0, 24, 32, PP_WHITE);
    pp_box2d(to, 24, 2, 2, 22, 30, back);
    pp_box2d(to, 24, 9, 8, 15, 14, figure);       /* a little hero */
    pp_box2d(to, 24, 7, 14, 17, 21, figure);
    pp_box2d(to, 24, 8, 21, 11, 26, figure);
    pp_box2d(to, 24, 13, 21, 16, 26, figure);
    pp_box2d(to, 24, 10, 10, 11, 12, PP_INK);
    pp_box2d(to, 24, 13, 10, 14, 12, PP_INK);
    pp_box2d(to, 24, 4, 27, 20, 28, PP_WHITE);
}

static void pp_make_fronts(void) {
    u32 *to;
    /* Shelves of games. */
    to = pp_front_px[PK_SHELF];
    pp_box2d(to, 48, 0, 0, 48, 40, 0x6b4226U);
    for (u32 shelf = 0U; shelf < 3U; shelf++) {
        int y = 2 + (int)shelf * 13;
        pp_box2d(to, 48, 2, y, 46, y + 11, 0x3a2316U);
        for (u32 i = 0U; i < 6U; i++)
            pp_little_case(to, 48, 3 + (int)i * 7, y + 1, 6, 10, shelf * 7U + i);
    }
    /* Record bins. */
    to = pp_front_px[PK_RECORDS];
    pp_box2d(to, 48, 0, 0, 48, 40, 0x46506eU);
    for (u32 i = 0U; i < 8U; i++) {
        int x = 3 + (int)i * 5;
        pp_box2d(to, 48, x, 3, x + 4, 18, pp_hues[pp_chance(i + 40U) % 10U]);
        pp_box2d(to, 48, x + 1, 6, x + 3, 9, PP_INK);
    }
    pp_box2d(to, 48, 0, 18, 48, 22, 0x8a93b0U);
    pp_box2d(to, 48, 6, 26, 42, 36, 0x313a55U);
    /* Magazines. */
    to = pp_front_px[PK_MAGS];
    pp_box2d(to, 48, 0, 0, 48, 40, 0x5b4a3aU);
    for (u32 row = 0U; row < 3U; row++)
        for (u32 i = 0U; i < 5U; i++) {
            int x = 2 + (int)i * 9, y = 2 + (int)row * 13;
            pp_box2d(to, 48, x, y, x + 8, y + 11, pp_hues[pp_chance(row * 5U + i + 80U) % 10U]);
            pp_box2d(to, 48, x + 1, y + 1, x + 7, y + 3, PP_WHITE);
            pp_box2d(to, 48, x + 2, y + 5, x + 6, y + 9, PP_INK);
        }
    /* A screen showing a game, on a cabinet. */
    to = pp_front_px[PK_TV];
    pp_box2d(to, 48, 0, 0, 48, 40, 0x2a2540U);
    pp_box2d(to, 48, 3, 3, 45, 27, 0x0d0b18U);
    pp_box2d(to, 48, 6, 5, 42, 25, 0x58c4f0U);
    pp_box2d(to, 48, 6, 19, 42, 25, 0x4cb648U);
    pp_box2d(to, 48, 10, 8, 16, 11, PP_WHITE);
    pp_box2d(to, 48, 22, 13, 27, 19, 0xd8453cU);
    pp_box2d(to, 48, 23, 10, 26, 13, 0xf2c79aU);
    pp_box2d(to, 48, 33, 12, 37, 16, PP_GOLD);
    pp_box2d(to, 48, 20, 30, 28, 33, 0x58e06aU);
    pp_box2d(to, 48, 6, 30, 16, 36, 0x46406aU);
    pp_box2d(to, 48, 32, 30, 42, 36, 0x46406aU);
    /* A table for making things. */
    to = pp_front_px[PK_BENCH];
    pp_box2d(to, 48, 0, 0, 48, 40, 0xb07a45U);
    pp_box2d(to, 48, 0, 0, 48, 6, 0xd19a5eU);
    pp_box2d(to, 48, 4, 10, 44, 36, 0x8a5c33U);
    for (u32 i = 0U; i < 5U; i++) {
        int x = 6 + (int)i * 8;
        pp_box2d(to, 48, x, 14, x + 6, 22, pp_hues[i]);
        pp_box2d(to, 48, x + 2, 9, x + 4, 14, PP_WHITE);
    }
    /* Tools on a board. */
    to = pp_front_px[PK_TOOLS];
    pp_box2d(to, 48, 0, 0, 48, 40, 0xc9a574U);
    for (u32 y = 3U; y < 40U; y += 5U)
        for (u32 x = 3U; x < 48U; x += 5U) to[y * 48U + x] = 0x7a5c38U;
    pp_box2d(to, 48, 7, 6, 10, 28, 0x55607aU);
    pp_box2d(to, 48, 4, 6, 13, 12, 0x55607aU);
    pp_box2d(to, 48, 20, 8, 23, 20, 0xd8453cU);
    pp_box2d(to, 48, 21, 20, 22, 30, 0xb9c2d4U);
    pp_box2d(to, 48, 31, 7, 43, 19, 0x2f7fd8U);
    pp_box2d(to, 48, 34, 10, 40, 16, PP_WHITE);
    pp_box2d(to, 48, 30, 26, 44, 34, 0x3a4058U);
    /* A crate of returns. */
    to = pp_front_px[PK_BIN];
    pp_box2d(to, 48, 0, 0, 48, 40, 0x2f7fd8U);
    pp_box2d(to, 48, 0, 0, 48, 5, 0x7fb4f0U);
    for (u32 i = 0U; i < 6U; i++)
        pp_little_case(to, 48, 4 + (int)i * 7, 6 + (int)(pp_chance(i + 7U) % 4U), 6, 9, i + 130U);
    pp_box2d(to, 48, 4, 17, 44, 36, 0x2566b0U);
    pp_write(to, 48, 40, 6, 23, "BACK", PP_WHITE, 4U, 0);
    pp_write(to, 48, 40, 31, 23, "<", PP_WHITE, 1U, 0);
    /* The counter. */
    to = pp_front_px[PK_COUNTER];
    pp_box2d(to, 48, 0, 0, 48, 40, 0x8b56c9U);
    pp_box2d(to, 48, 0, 0, 48, 7, 0xe8e2f2U);
    pp_box2d(to, 48, 3, 11, 45, 37, 0x744bacU);
    for (u32 i = 0U; i < 5U; i++)
        pp_box2d(to, 48, 6 + (int)i * 8, 15, 11 + (int)i * 8, 33, 0x9b6cd6U);
    /* The way out. */
    to = pp_front_px[PK_DOOR];
    pp_box2d(to, 48, 0, 0, 48, 40, 0xb9c2d4U);
    pp_box2d(to, 48, 3, 2, 23, 40, 0x27426aU);
    pp_box2d(to, 48, 25, 2, 45, 40, 0x27426aU);
    pp_box2d(to, 48, 6, 4, 12, 30, 0x35608cU);
    pp_box2d(to, 48, 34, 9, 37, 11, PP_WHITE);     /* the moon outside */
    pp_box2d(to, 48, 20, 22, 22, 28, PP_GOLD);
    pp_box2d(to, 48, 26, 22, 28, 28, PP_GOLD);
    for (u32 i = 0U; i < PK_KINDS; i++) pp_front[i] = (struct pp_tex){pp_front_px[i], 48, 40};
}

/* What hangs on the wall over a low fixture. */
static void pp_make_over(void) {
    static const u8 disc[10] = {3, 5, 6, 7, 7, 7, 7, 6, 5, 3}; /* half a record, line by line */
    u32 *to;
    for (u32 i = 0U; i < PK_KINDS; i++) {
        for (u32 n = 0U; n < 48U * 16U; n++) pp_over_px[i][n] = PP_HOLE;
        pp_over[i] = (struct pp_tex){pp_over_px[i], 48, 16};
    }
    to = pp_over_px[PK_RECORDS];
    for (u32 i = 0U; i < 3U; i++) {
        int cx = 8 + (int)i * 16;
        for (int y = 0; y < 10; y++) pp_box2d(to, 48, cx - disc[y], 3 + y, cx + disc[y], 4 + y, PP_INK);
        pp_box2d(to, 48, cx - 2, 6, cx + 2, 10, pp_hues[i * 2U]);
    }
    to = pp_over_px[PK_BENCH];                                   /* two pictures */
    for (u32 i = 0U; i < 2U; i++) {
        int x = 4 + (int)i * 24;
        pp_box2d(to, 48, x, 0, x + 18, 16, 0xd19a5eU);
        pp_box2d(to, 48, x + 2, 2, x + 16, 14, i ? 0x58c4f0U : 0xf2c79aU);
        pp_box2d(to, 48, x + 2, 10, x + 16, 14, i ? 0x4cb648U : 0x8b56c9U);
        pp_box2d(to, 48, x + 5, 5, x + 9, 9, PP_GOLD);
    }
    to = pp_over_px[PK_BIN];
    pp_box2d(to, 48, 6, 2, 42, 14, PP_WHITE);
    for (int i = 0; i < 4; i++) pp_box2d(to, 48, 15 + i, 8 - i, 16 + i, 9 + i, 0x2566b0U);
    pp_box2d(to, 48, 19, 7, 33, 10, 0x2566b0U);
    pp_box2d(to, 48, 30, 4, 33, 7, 0x2566b0U);
    to = pp_over_px[PK_COUNTER];                                 /* consoles for sale */
    pp_box2d(to, 48, 0, 13, 48, 15, 0x8c5b35U);
    for (u32 i = 0U; i < 3U; i++) {
        int x = 3 + (int)i * 16;
        pp_box2d(to, 48, x, 5, x + 11, 13, i == 1U ? 0x55607aU : 0xc9ced9U);
        pp_box2d(to, 48, x + 3, 6, x + 8, 9, 0x4cb648U);
        pp_box2d(to, 48, x + 2, 11, x + 4, 12, PP_INK);
        pp_box2d(to, 48, x + 7, 11, x + 9, 12, 0xd8453cU);
    }
}

static void pp_make_textures(void) {
    static u8 made;
    if (made) return;
    made = 1U;
    for (u32 y = 0U; y < 48U; y++)
        for (u32 x = 0U; x < 16U; x++) {
            u32 tone = y < 27U ? (x & 7U) < 4U ? 0x4d5f9eU : 0x536aaaU
                       : y < 29U ? PP_GOLD
                       : y < 45U ? (x % 8U ? 0x2f2a58U : 0x26214aU) : 0x17132eU;
            pp_wall_tex_px[y * 16U + x] = tone;
        }
    for (u32 i = 0U; i < 256U; i++) {
        u32 n = pp_chance(i + 500U), tone = n & 1U ? 0x2c2d52U : 0x31325aU;
        if (n % 37U == 0U) tone = 0x4fc3c0U;
        if (n % 41U == 0U) tone = 0xd2588cU;
        if (n % 53U == 0U) tone = PP_GOLD;
        pp_floor_tex_px[i] = tone;
    }
    for (u32 y = 0U; y < 16U; y++)
        for (u32 x = 0U; x < 16U; x++)
            pp_ceil_tex_px[y * 16U + x] = x && y ? 0x3b3760U : 0x2a2748U;
    for (u32 i = 0U; i < 64U; i++) pp_light_tex_px[i] = 0xfff6d0U;
    for (u32 y = 0U; y < 16U; y++)
        for (u32 x = 0U; x < 16U; x++)
            pp_wood_tex_px[y * 16U + x] = y % 4U == 0U ? 0x54341fU
                                          : pp_chance(y * 5U + x / 3U) & 1U ? 0x80522fU : 0x8c5b35U;
    for (u32 y = 0U; y < 48U; y++)
        for (u32 x = 0U; x < 32U; x++)
            pp_aisle_tex_px[y * 32U + x] = x % 16U == 0U ? 0x2b2450U
                                           : y % 4U == 0U ? 0x3a3268U : 0x433a75U;
    for (u32 i = 0U; i < 64U; i++) pp_board_tex_px[i] = i < 8U ? 0xf0c98aU : i < 48U ? 0xb98550U : 0x6b4226U;
    pp_box2d(pp_logo_tex_px, 80, 0, 0, 80, 15, PP_GOLD);
    pp_box2d(pp_logo_tex_px, 80, 2, 2, 78, 13, 0x7a2846U);
    pp_write(pp_logo_tex_px, 80, 15, 7, 4, "PIPIT GAMES", PP_WHITE, 11U, 0);
    pp_poster(pp_poster_a_px, 0xd8453cU, PP_GOLD);
    pp_poster(pp_poster_b_px, 0x1ca3a0U, 0x2b2450U);
    pp_make_fronts();
    pp_make_over();
}

/* ---- the shop floor: one station for each row of Home ---- */

static struct pp_station {
    float x, z;              /* the middle of its back, on a wall */
    float nx, nz;            /* out into the room */
    float wide;
    u8 kind;
} pp_station[PP_STATIONS];
static u32 pp_stations;

static u32 pp_kind(u32 item) {
    u32 node = item & ITEM_INDEX;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return PK_SHELF;
    switch (node) {
    case MENU_NODE_LISTEN: return PK_RECORDS;
    case MENU_NODE_READ: return PK_MAGS;
    case MENU_NODE_WATCH: return PK_TV;
    case MENU_NODE_CREATE: return PK_BENCH;
    case MENU_NODE_TOOLS: return PK_TOOLS;
    case MENU_NODE_RECENT: return PK_BIN;
    case MENU_NODE_MANAGE: return PK_COUNTER;
    case MENU_NODE_QUIT: return PK_DOOR;
    default: return PK_SHELF;
    }
}

static void pp_make_sign(u32 i, u32 item, int lit) {
    u32 *to = pp_sign_px[i];
    const char *name = pp_name(item);
    u32 letters = pp_length(name, 16U);
    int wide = (int)letters * 6 + 8;
    if (wide < 36) wide = 36;
    for (u32 n = 0U; n < PP_SIGN_W * PP_SIGN_H; n++) to[n] = PP_HOLE;
    pp_box2d(to, PP_SIGN_W, 0, 0, wide, PP_SIGN_H, lit ? PP_WHITE : PP_DIM);
    pp_box2d(to, PP_SIGN_W, 1, 1, wide - 1, PP_SIGN_H - 1, lit ? PP_GOLD : PP_BAR);
    pp_write(to, PP_SIGN_W, PP_SIGN_H, (wide - (int)letters * 6) / 2 + 1, 3, name,
             lit ? PP_INK : PP_WHITE, 16U, pp_is_name(item));
    pp_sign[i] = (struct pp_tex){to, PP_SIGN_W, PP_SIGN_H};
    pp_sign_wide[i] = wide;
}

/* Home's first row is straight ahead on the back wall; the others go round to
 * the right, and the way out (QUIT) is the door one came in by. */
static void pp_lay_out(void) {
    u32 count = current_count(), others = 0U, at[PP_STATIONS], door = PP_STATIONS;
    u32 back, right, left, k;
    if (count > PP_STATIONS) count = PP_STATIONS;
    pp_stations = count;
    for (u32 i = 0U; i < count; i++) {
        if (pp_kind(pp_item(i)) == PK_DOOR && door == PP_STATIONS) door = i;
        else at[others++] = i;
    }
    back = (others + 2U) / 3U;
    right = (others - back + 1U) / 2U;
    left = others - back - right;
    k = 0U;
    for (u32 n = 0U; n < back; n++) {
        /* The middle first, then to its right, and last what is left of it. */
        u32 slot = (back / 2U + n) % back;
        struct pp_station *s;
        if (slot < back / 2U) continue;
        s = &pp_station[at[k++]];
        *s = (struct pp_station){-5.0f + ((float)slot + 0.5f) * 10.0f / (float)back, PP_DEEP,
                                 0.0f, -1.0f, 10.0f / (float)back - 0.3f, 0U};
    }
    for (u32 n = 0U; n < right; n++)
        pp_station[at[k++]] = (struct pp_station){
            PP_HALF, 7.7f - ((float)n + 0.5f) * 6.8f / (float)right, -1.0f, 0.0f,
            6.8f / (float)right - 0.25f, 0U};
    for (u32 n = 0U; n < left; n++)
        pp_station[at[k++]] = (struct pp_station){
            -PP_HALF, 0.9f + ((float)n + 0.5f) * 6.8f / (float)left, 1.0f, 0.0f,
            6.8f / (float)left - 0.25f, 0U};
    for (u32 slot = 0U; slot < back / 2U; slot++)
        pp_station[at[k++]] = (struct pp_station){
            -5.0f + ((float)slot + 0.5f) * 10.0f / (float)back, PP_DEEP, 0.0f, -1.0f,
            10.0f / (float)back - 0.3f, 0U};
    if (door < PP_STATIONS)
        pp_station[door] = (struct pp_station){0.0f, 0.0f, 0.0f, 1.0f, 1.8f, 0U};
    for (u32 i = 0U; i < count; i++) {
        pp_station[i].kind = (u8)pp_kind(pp_item(i));
        if (pp_station[i].wide > 2.2f) pp_station[i].wide = 2.2f;
    }
}

/* ---- where the player is ---- */

struct pp_pose { float x, z, yaw; };

static struct {
    struct pp_pose me, from, to;
    u64 next, walked, glide, enter, scroll, until[4];
    float cam, cam_from, cam_to;  /* along an aisle */
    int target;                    /* the station looked at, -1: none */
    int stick_x, stick_y;
    int placed, room;
    u32 view, page, place, count;
} pp;

static const struct pp_pose pp_door_step = {0.0f, 1.5f, 0.0f};

static float pp_clamp(float v, float low, float high) { return v < low ? low : v > high ? high : v; }

/* 0 where nobody can stand. */
static int pp_free(float x, float z) {
    if (x < -4.55f || x > 4.55f || z < 0.55f || z > PP_DEEP - 0.9f) return 0;
    if (pp_abs(pp_abs(x) - 2.2f) < 0.65f && z > 2.6f && z < 5.7f) return 0; /* the two islands */
    return 1;
}

static struct pp_pose pp_before(u32 i) {
    const struct pp_station *s = &pp_station[i];
    struct pp_pose at;
    at.x = pp_clamp(s->x + s->nx * 3.3f, -4.55f, 4.55f);
    at.z = pp_clamp(s->z + s->nz * 3.3f, 0.55f, PP_DEEP - 0.9f);
    at.yaw = s->nz < -0.5f ? 0.0f : s->nz > 0.5f ? 3.14159265f
             : s->nx < 0.0f ? 1.57079633f : -1.57079633f;
    return at;
}

/* The station in front of the eyes. */
static int pp_target(const struct pp_pose *me) {
    float sin = pp_sin(me->yaw), cos = pp_sin(me->yaw + 1.5707963f), best = 0.0f;
    int found = -1;
    for (u32 i = 0U; i < pp_stations; i++) {
        float dx = pp_station[i].x - me->x, dz = pp_station[i].z - me->z;
        float ahead = dx * sin + dz * cos, side = pp_abs(dx * cos - dz * sin), mark;
        if (ahead < 0.3f || ahead > 9.0f || side > ahead * 0.5f) continue;
        mark = 2.0f - side / ahead * 3.0f - ahead * 0.05f;
        if (mark > best) best = mark, found = (int)i;
    }
    return found;
}

/* ---- drawing the shop ---- */

static void pp_block(float x0, float x1, float z0, float z1, float y0, float y1,
                     const struct pp_tex *front, const struct pp_tex *side,
                     const struct pp_tex *top, u32 light) {
    /* Each face from left to right as it is seen from outside: the back ones
     * drop out by themselves. */
    pp_wall(x0, z0, x1, z0, y0, y1, front, 0.0f, (float)front->w, light);
    pp_wall(x1, z1, x0, z1, y0, y1, front, 0.0f, (float)front->w, light);
    pp_wall(x0, z1, x0, z0, y0, y1, side, 0.0f, (float)side->w, light * 13U >> 4);
    pp_wall(x1, z0, x1, z1, y0, y1, side, 0.0f, (float)side->w, light * 13U >> 4);
    if (y1 < pp_cam.y) pp_flat(x0, z0, x1, z1, y1, top, 8.0f, light * 18U >> 4);
}

/* A face flat against a station's wall, `out` into the room from it. */
static void pp_facing(const struct pp_station *s, float out, float wide, float y0, float y1,
                      const struct pp_tex *tex, float texels, u32 light) {
    /* Its right hand, for someone facing it. */
    float tx = -s->nz, tz = s->nx;
    float cx = s->x + s->nx * out, cz = s->z + s->nz * out, half = wide * 0.5f;
    pp_wall(cx - tx * half, cz - tz * half, cx + tx * half, cz + tz * half, y0, y1, tex, 0.0f,
            texels, light);
}

static void pp_draw_station(u32 i, int lit) {
    static const struct { float high, depth; } shape[PK_KINDS] = {
        {1.95f, 0.45f}, {1.05f, 0.6f}, {1.55f, 0.4f}, {1.75f, 0.5f}, {1.05f, 0.7f},
        {1.9f, 0.12f}, {0.85f, 0.7f}, {1.1f, 0.75f}, {2.15f, 0.02f},
    };
    const struct pp_station *s = &pp_station[i];
    float high = shape[s->kind].high, deep = shape[s->kind].depth, wide = s->wide;
    u32 light = lit ? 280U : 242U, sides = s->nz != 0.0f ? 256U : 216U;
    float tx = -s->nz, tz = s->nx, half = wide * 0.5f;
    light = light * sides >> 8;
    pp_facing(s, deep, wide, 0.0f, high, &pp_front[s->kind], 48.0f, light);
    if (s->kind != PK_DOOR && deep > 0.2f) {
        float ax = s->x - tx * half, az = s->z - tz * half;
        float bx = s->x + tx * half, bz = s->z + tz * half;
        float fx = s->nx * deep, fz = s->nz * deep;
        pp_wall(ax, az, ax + fx, az + fz, 0.0f, high, &pp_wood_tex, 0.0f, deep * 16.0f, light * 3U >> 2);
        pp_wall(bx + fx, bz + fz, bx, bz, 0.0f, high, &pp_wood_tex, 0.0f, deep * 16.0f, light * 3U >> 2);
        if (high < PP_EYE) {
            float x0 = ax < bx + fx ? ax : bx + fx, x1 = ax < bx + fx ? bx + fx : ax;
            float z0 = az < bz + fz ? az : bz + fz, z1 = az < bz + fz ? bz + fz : az;
            pp_flat(x0, z0, x1, z1, high, &pp_board_tex, 8.0f, light * 3U >> 2);
        }
    }
    if (high < 1.3f) pp_facing(s, 0.03f, 1.5f < wide ? 1.5f : wide, 1.35f, 1.85f, &pp_over[s->kind], 48.0f, light);
    pp_label(s->x + s->nx * deep, s->kind == PK_DOOR ? 2.45f : 2.25f, s->z + s->nz * deep,
             &pp_sign[i], pp_sign_wide[i], 0.3f);
}

static void pp_draw_room(int target) {
    pp_clear(PP_INK);
    pp_flat(-PP_HALF, 0.0f, PP_HALF, PP_DEEP, 0.0f, &pp_floor_tex, 12.0f, 256U);
    pp_flat(-PP_HALF, 0.0f, PP_HALF, PP_DEEP, 3.0f, &pp_ceil_tex, 16.0f, 256U);
    for (u32 i = 0U; i < 4U; i++) {
        float x = i & 1U ? 2.2f : -3.2f, z = i & 2U ? 5.6f : 2.2f;
        pp_flat(x, z, x + 1.0f, z + 0.5f, 2.99f, &pp_light_tex, 8.0f, 300U);
    }
    pp_wall(-PP_HALF, PP_DEEP, PP_HALF, PP_DEEP, 0.0f, 3.0f, &pp_wall_tex, 0.0f, 176.0f, 256U);
    pp_wall(PP_HALF, PP_DEEP, PP_HALF, 0.0f, 0.0f, 3.0f, &pp_wall_tex, 0.0f, 136.0f, 216U);
    pp_wall(PP_HALF, 0.0f, -PP_HALF, 0.0f, 0.0f, 3.0f, &pp_wall_tex, 0.0f, 176.0f, 236U);
    pp_wall(-PP_HALF, 0.0f, -PP_HALF, PP_DEEP, 0.0f, 3.0f, &pp_wall_tex, 0.0f, 136.0f, 216U);
    pp_wall(-2.1f, PP_DEEP - 0.02f, 2.1f, PP_DEEP - 0.02f, 2.5f, 2.98f, &pp_logo_tex, 0.0f, 80.0f, 270U);
    pp_wall(-2.0f, 0.02f, -2.9f, 0.02f, 0.9f, 2.1f, &pp_poster_a, 0.0f, 24.0f, 256U);
    pp_wall(2.9f, 0.02f, 2.0f, 0.02f, 0.9f, 2.1f, &pp_poster_b, 0.0f, 24.0f, 256U);
    for (u32 side = 0U; side < 2U; side++) {
        float x = side ? 2.2f : -2.2f;
        const struct pp_tex *cases = &pp_front[PK_SHELF];
        pp_block(x - 0.35f, x + 0.35f, 2.9f, 5.4f, 0.0f, 0.95f, cases, cases, &pp_board_tex, 250U);
    }
    for (u32 i = 0U; i < pp_stations; i++) pp_draw_station(i, (int)i == target);
}

/* ---- an aisle: a page's rows as cases on two shelves ---- */

#define PP_CASE_W 48         /* eight letters across */
#define PP_CASE_H 52
/* At 3.4 units away a case 0.96 wide is 48 dots, one to each of its texture. */
#define PP_SHELF_Z 3.4f
#define PP_PITCH 1.12f       /* 56 dots from case to case, four columns, on whole dots */
#define PP_AISLE_EYE 1.45f
#define PP_COVERS 24U

static struct {
    u32 item, key, used;
    u8 art;
    u32 px[PP_CASE_W * PP_CASE_H];
} pp_cover[PP_COVERS];
static u32 pp_clock_tick;
static u32 pp_art_px[288 * 272];

/* A name over several lines of eight letters, words kept whole where they fit. */
static void pp_wrap(u32 *to, const char *name, u32 tone, int top, int lines, int upper) {
    for (int line = 0; line < lines && *name; line++) {
        u32 n = 0U, cut;
        while (*name == ' ' || *name == '-' || *name == ':') name++;
        while (name[n] && n < 9U) n++;
        cut = n;
        if (n > 8U) {
            cut = 8U;
            for (u32 i = 8U; i > 2U; i--)
                if (name[i] == ' ') { cut = i; break; }
        }
        {
            char piece[10];
            u32 m = 0U;
            for (; m < cut && name[m]; m++) piece[m] = name[m];
            while (m && piece[m - 1U] == ' ') m--;
            piece[m] = 0;
            if (line == lines - 1 && name[cut] && m > 2U) piece[m - 1U] = piece[m - 2U] = '.';
            pp_write(to, PP_CASE_W, PP_CASE_H, (PP_CASE_W - (int)m * 6) / 2 + 1, top + line * 9,
                     piece, tone, 8U, upper);
        }
        name += cut;
    }
}

/* What stands on the shelf for a row: a case for a game, a sleeve for a song,
 * a box with a lid for anything that opens further. */
static void pp_paint_cover(u32 *to, u32 item) {
    char words[64];
    const char *value, *name = pp_value(item, words, sizeof(words), &value);
    u32 index = item & ITEM_INDEX, tone;
    int upper = pp_is_name(item);
    if (item < ITEM_MEDIA) {
        /* A colour of its own, and the console's on the spine. */
        tone = pp_lit(pp_hues[pp_chance(index + 21U) % 10U], 220U);
        pp_box2d(to, PP_CASE_W, 0, 0, PP_CASE_W, PP_CASE_H, tone);
        pp_box2d(to, PP_CASE_W, 0, 0, 3, PP_CASE_H, pp_hues[catalog_entry_system(index) % 10U]);
        pp_box2d(to, PP_CASE_W, 2, 0, PP_CASE_W, 6, PP_INK);
        pp_box2d(to, PP_CASE_W, 4, 2, 14, 4, PP_WHITE);
        pp_wrap(to, name, PP_WHITE, 9, 4, upper);
        /* A little scene at the foot, another for each game. */
        u32 seed = pp_chance(index + 9U);
        pp_box2d(to, PP_CASE_W, 4, 45, PP_CASE_W - 2, 49, pp_lit(tone, 170U));
        if (pp_length(name, 25U) < 25U)          /* where a long name doesn't reach */
            pp_box2d(to, PP_CASE_W, 6 + (int)(seed % 32U), 41, 12 + (int)(seed % 32U), 45, PP_GOLD);
    } else if (item < ITEM_NODE) {
        tone = pp_hues[pp_chance(index / 12U + 3U) % 10U];
        pp_box2d(to, PP_CASE_W, 0, 0, PP_CASE_W, PP_CASE_H, pp_lit(tone, 170U));
        pp_box2d(to, PP_CASE_W, 2, 2, PP_CASE_W - 2, PP_CASE_H - 2, tone);
        pp_box2d(to, PP_CASE_W, 18, 40, 30, 48, PP_INK);
        pp_box2d(to, PP_CASE_W, 22, 43, 26, 45, PP_WHITE);
        pp_wrap(to, name, PP_WHITE, 5, 4, upper);
    } else {
        tone = item < ITEM_SYSTEM ? pp_hues[index % 10U] : pp_hues[pp_chance(index + 1U) % 10U];
        pp_box2d(to, PP_CASE_W, 0, 0, PP_CASE_W, PP_CASE_H, 0xd9c7a2U);
        pp_box2d(to, PP_CASE_W, 0, 0, PP_CASE_W, 10, tone);
        pp_box2d(to, PP_CASE_W, 0, 10, PP_CASE_W, 12, 0x9c8a66U);
        pp_box2d(to, PP_CASE_W, 18, 3, 30, 6, PP_WHITE);
        pp_wrap(to, name, PP_INK, value ? 16 : 20, value ? 2 : 3, upper);
        if (value) {
            pp_box2d(to, PP_CASE_W, 2, 37, PP_CASE_W - 2, 49, PP_BAR);
            u32 m = pp_length(value, 7U);
            pp_write(to, PP_CASE_W, PP_CASE_H, (PP_CASE_W - (int)m * 6) / 2 + 1, 40, value, PP_GOLD, 7U, 0);
        }
    }
}

/* The box art of the chosen game over its case. */
static void pp_paint_art(u32 *to) {
    u32 w = picture_width, h = picture_height;
    int wide = PP_CASE_W, high;
    if (!w || !h || w > 288U || h > 272U) return;
    high = (int)(h * PP_CASE_W / w);
    if (high > PP_CASE_H) high = PP_CASE_H, wide = (int)(w * PP_CASE_H / h);
    if (wide < 1 || high < 1) return;
    art_draw(pp_art_px, w, picture_blocks, w, h);
    pp_box2d(to, PP_CASE_W, 0, 0, PP_CASE_W, PP_CASE_H, PP_INK);
    for (int y = 0; y < high; y++)
        for (int x = 0; x < wide; x++) {
            /* The mean of the dots under this one. */
            u32 u0 = (u32)x * w / (u32)wide, u1 = (u32)(x + 1) * w / (u32)wide;
            u32 v0 = (u32)y * h / (u32)high, v1 = (u32)(y + 1) * h / (u32)high;
            u32 r = 0U, g = 0U, b = 0U, n = 0U;
            for (u32 v = v0; v < v1 || v == v0; v++)
                for (u32 u = u0; u < u1 || u == u0; u++) {
                    u32 tone = pp_art_px[v * w + u];
                    r += tone >> 16 & 255U, g += tone >> 8 & 255U, b += tone & 255U, n++;
                }
            to[((PP_CASE_H - high) / 2 + y) * PP_CASE_W + (PP_CASE_W - wide) / 2 + x] =
                (r / n) << 16 | (g / n) << 8 | b / n;
        }
}

static u32 pp_cover_key(u32 item) {
    char words[64];
    const char *value, *name = pp_value(item, words, sizeof(words), &value);
    u32 key = 2166136261U;
    for (; *name; name++) key = (key ^ (u8)*name) * 16777619U;
    for (; value && *value; value++) key = (key ^ (u8)*value) * 16777619U;
    return key;
}

static const u32 *pp_cover_of(u32 item, int chosen) {
    u32 key = pp_cover_key(item), slot = 0U;
    for (u32 i = 0U; i < PP_COVERS; i++) {
        if (pp_cover[i].used && pp_cover[i].item == item && pp_cover[i].key == key) {
            slot = i;
            goto found;
        }
        if (pp_cover[i].used < pp_cover[slot].used) slot = i;
    }
    pp_cover[slot].item = item, pp_cover[slot].key = key, pp_cover[slot].art = 0U;
    pp_paint_cover(pp_cover[slot].px, item);
found:
    pp_cover[slot].used = ++pp_clock_tick;
    if (chosen && !pp_cover[slot].art && item < ITEM_MEDIA && (picture_width && picture_item == item && view_takes_pictures())) {
        pp_paint_art(pp_cover[slot].px);
        pp_cover[slot].art = 1U;
    }
    return pp_cover[slot].px;
}

static void pp_draw_aisle(float back) {
    u32 count = current_count(), sel = selection < count ? selection : 0U;
    float cam = pp.cam, wall = 4.0f;
    pp_clear(PP_INK);
    pp_look_from(cam, PP_AISLE_EYE, -back, 0.0f);
    pp_flat(cam - 6.0f, -2.0f, cam + 6.0f, wall, 0.0f, &pp_floor_tex, 12.0f, 256U);
    pp_wall(cam - 5.0f, wall, cam + 5.0f, wall, 0.0f, 3.4f, &pp_aisle_tex,
            (cam - 5.0f) * 16.0f + 640.0f, (cam + 5.0f) * 16.0f + 640.0f, 256U);
    for (u32 row = 0U; row < 2U; row++) {
        float y = row ? 0.31f : 1.53f;
        pp_wall(cam - 5.0f, PP_SHELF_Z - 0.02f, cam + 5.0f, PP_SHELF_Z - 0.02f, y - 0.1f, y,
                &pp_board_tex, 0.0f, 80.0f, 256U);
        pp_flat(cam - 5.0f, PP_SHELF_Z - 0.02f, cam + 5.0f, wall, y, &pp_board_tex, 8.0f, 220U);
    }
    if (!count) return;
    int first = pp_floor(cam / PP_PITCH) - 3, last = first + 7;
    for (int column = first < 0 ? 0 : first; column <= last; column++)
        for (u32 row = 0U; row < 2U; row++) {
            u32 i = (u32)column * 2U + row;
            if (i >= count) continue;
            int chosen = i == sel;
            float x = (float)column * PP_PITCH, y = (row ? 0.31f : 1.53f) + (chosen ? 0.04f : 0.0f);
            u32 *px = (u32 *)pp_cover_of(pp_item(i), chosen);
            struct pp_tex tex = {px, PP_CASE_W, PP_CASE_H};
            static u32 glow_px = PP_GOLD;
            static const struct pp_tex glow = {&glow_px, 1, 1};
            if (chosen)
                pp_wall(x - 0.52f, PP_SHELF_Z + 0.01f, x + 0.52f, PP_SHELF_Z + 0.01f, y - 0.04f,
                        y + 1.08f, &glow, 0.0f, 1.0f, 256U);
            pp_wall(x - 0.48f, PP_SHELF_Z, x + 0.48f, PP_SHELF_Z, y, y + 1.04f, &tex, 0.0f,
                    (float)PP_CASE_W, chosen ? 290U : 256U);
        }
}

static float pp_aisle_stop(void) {
    u32 count = current_count(), columns = (count + 1U) / 2U;
    float at = (float)((selection < count ? selection : 0U) / 2U);
    if (columns <= 4U) return columns ? (float)(columns - 1U) * 0.5f * PP_PITCH : 0.0f;
    return pp_clamp(at, 1.5f, (float)columns - 2.5f) * PP_PITCH;
}

/* ---- words over the picture ---- */

static const char *pp_place(char *out, u32 room) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    const char *name;
    u32 n = 0U;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        name = catalog_system_name(active_system);
    else if (view == VIEW_COLLECTION)
        name = open_name;
    else if (view == VIEW_MEDIA_ENTRIES)
        name = pp_name(ITEM_CATEGORY | active_media_category);
    else
        return menu_node[node].label;
    for (; name[n] && n + 1U < room; n++)
        out[n] = name[n] >= 'a' && name[n] <= 'z' ? (char)(name[n] - 32) : name[n];
    out[n] = 0;
    return out;
}

static void pp_battery(int y) {
    char text[8];
    u32 n;
    if (battery_percent < 0) return;
    n = append_number(text, 0U, (u32)battery_percent);
    text[n++] = '%', text[n] = 0;
    pp_text(PP_W - 3 - (int)n * 6, y, text, charging_state > 0 ? 0x58e06aU : PP_WHITE, 7U, 0);
}

/* A button's letter in a small box, then what it does. Returns where it ends. */
static int pp_hint(int x, const char *button, const char *word) {
    int w = (int)pp_length(button, 3U) * 6, limit = (PP_W - x - w - 8) / 6;
    if (limit < 2) return x;
    pp_fill(x, 150, x + w + 3, 160, PP_GOLD);
    pp_text(x + 2, 151, button, PP_INK, 3U, 0);
    x += w + 6;
    pp_text(x, 151, word, PP_DIM, (u32)limit, 0);
    return x + (int)pp_length(word, (u32)limit) * 6 + 6;
}

static void pp_hints(int room) {
    const char *action;
    int x = 2;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = pp_hint(x, "A", menu_word[WORD_REPLACE]);
        (void)pp_hint(x, "B", menu_word[WORD_KEEP]);
        return;
    }
    action = selected_action();
    if (action && (!room || pp.target >= 0)) x = pp_hint(x, "A", action);
    if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || view != VIEW_MENU || menu_page)
        x = pp_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length && selection == SEARCH_KEYS
                                          ? WORD_ERASE : WORD_BACK]);
    if (room) {
        (void)pp_hint(x, "L R", "NEXT");
        return;
    }
    if (selected_can_be_favorite())
        x = pp_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
    if (random_scope() != RANDOM_NONE) (void)pp_hint(x, "X", menu_word[WORD_RANDOM]);
}

/* The two lines at the foot: what is chosen, and what the buttons do. */
static void pp_foot(int room) {
    char words[64], line[96];
    const char *value = 0, *name = 0, *note = selected_note();
    u32 item = pp_item(selection), tone = PP_WHITE;
    int upper = 0;
    pp_fill(0, 138, PP_W, PP_H, PP_BAR);
    pp_fill(0, 138, PP_W, 139, PP_GOLD);
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        name = pending_launch_name(&pending_launch), tone = PP_GOLD, upper = 1;
    } else if (room && pp.target < 0) {
        name = "WALK WITH THE D-PAD", tone = PP_DIM;
    } else if (item != ITEM_NONE) {
        name = pp_value(item, words, sizeof(words), &value);
        upper = pp_is_name(item);
    }
    if (note) name = note, value = 0, tone = PP_GOLD, upper = 0;
    if (name && value) {
        u32 n = 0U;
        while (name[n] && n < 60U) line[n] = name[n], n++;
        line[n++] = ':', line[n++] = ' ';
        while (*value && n < sizeof(line) - 1U) line[n++] = *value++;
        line[n] = 0, name = line;
    }
    if (name) pp_text(3, 141, name, tone, 39U, upper);
    pp_hints(room);
}

static void pp_top(void) {
    char place[48], at[24];
    u32 count = current_count(), n;
    pp_fill(0, 0, PP_W, 11, PP_BAR);
    pp_fill(0, 11, PP_W, 12, PP_GOLD);
    pp_text(3, 2, pp_place(place, sizeof(place)), PP_GOLD, 22U, 0);
    if (count) {
        n = append_number(at, 0U, (selection < count ? selection : 0U) + 1U);
        at[n++] = '/';
        n = append_number(at, n, count);
        at[n] = 0;
        pp_text(PP_W - 34 - (int)n * 6, 2, at, PP_DIM, 11U, 0);
    }
    pp_battery(2);
}

/* ---- "Add to", the Start page and Search ---- */

static void pp_sheet(const char *title, int upper) {
    pp_fill(8, 14, PP_W - 8, 136, PP_GOLD);
    pp_fill(9, 15, PP_W - 9, 135, PP_INK);
    pp_text(14, 19, title, PP_GOLD, 35U, upper);
}

static void pp_row_line(int y, const char *text, int lit, u32 tone, int upper) {
    if (lit) pp_fill(12, y - 2, PP_W - 12, y + 9, 0x4a3f7aU);
    pp_text(24, y, text, tone, 33U, upper);
}

static void pp_draw_add(void) {
    u32 count = add_rows(), first = selection > 5U ? selection - 5U : 0U;
    pp_sheet(pp_name(add_item), pp_is_name(add_item));
    for (u32 i = first; i < count && i < first + 8U; i++) {
        u32 item = item_on_row(i);
        int y = 34 + (int)(i - first) * 12;
        pp_row_line(y, pp_name(item), i == selection, PP_WHITE, pp_is_name(item));
        if (add_row_is_member(i)) pp_text(15, y, "*", PP_GOLD, 1U, 0);
    }
}

static void pp_draw_choices(void) {
    pp_sheet(menu_word[WORD_EMULATOR], 0);
    for (u32 row = 0U; row < CHOICES_ROWS; row++) {
        const char *value = row ? choices_power_text() : choices_core_text();
        int y = 46 + (int)row * 34;
        pp_text(14, y - 12, menu_word[row ? WORD_POWER : WORD_EMULATOR], PP_DIM, 30U, 0);
        pp_row_line(y, value, row == selection, row || choices.emulators ? PP_WHITE : PP_DIM, 0);
        if (row || choices.emulators)
            pp_text(15, y, "<", PP_GOLD, 1U, 0), pp_text(PP_W - 20, y, ">", PP_GOLD, 1U, 0);
    }
    if (choices_note()) pp_text(14, 112, choices_note(), PP_DIM, 35U, 0);
}

static void pp_draw_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    pp_sheet(text, 1);
    pp_fill(14 + (int)length * 6, 19, 16 + (int)length * 6, 27, PP_WHITE);    /* the cursor */
    for (u32 i = 0U; i < SEARCH_ROWS && i < 6U && first + i < search_count; i++) {
        u32 row = first + i, item = item_on_row(row);
        pp_row_line(31 + (int)i * 10, pp_name(item), row == selection, PP_WHITE, 1);
    }
    if (search_length && !search_count) pp_text(24, 31, menu_word[WORD_NO_MATCH], PP_DIM, 30U, 0);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int x = 20 + (int)search_key_column(key) * 20, y = 93 + (int)search_key_row(key) * 11;
        int wide = key >= SEARCH_LETTERS;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *label = !wide ? letter
                            : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        int lit = selection == SEARCH_KEYS && key == search_key;
        pp_fill(x, y - 1, x + (wide ? 38 : 18), y + 9, lit ? PP_GOLD : PP_BAR);
        pp_text(x + (wide ? 2 : 6), y, label, lit ? PP_INK : PP_WHITE, wide ? 6U : 1U, 0);
    }
}

/* ---- a frame ---- */

static float pp_ease(u64 from, u64 now, u32 span) {
    float t = from && now < from + span ? (float)(u32)(now - from) / (float)span : 1.0f;
    return 1.0f - (1.0f - t) * (1.0f - t);
}

static int pp_in_room(void) { return view == VIEW_MENU && !menu_page; }

static __attribute__((noinline)) void pp_compose(u64 now) {
    float enter = pp_ease(pp.enter, now, PP_ENTER_MS);
    pp_make_textures();
    if (pp_in_room()) {
        struct pp_pose at = pp.me;
        float back = (1.0f - enter) * 0.5f;
        pp_lay_out();
        for (u32 i = 0U; i < pp_stations; i++) pp_make_sign(i, pp_item(i), (int)i == pp.target);
        pp_look_from(at.x + pp_sin(at.yaw) * back, PP_EYE, at.z + pp_sin(at.yaw + 1.5707963f) * back,
                     at.yaw);
        pp_draw_room(pp.target);
        pp_fill(PP_MID_X - 1, PP_HORIZON - 1, PP_MID_X + 1, PP_HORIZON + 1, PP_WHITE);
        pp_foot(1);
        pp_battery(141);
    } else {
        pp.cam = pp.cam_from + (pp.cam_to - pp.cam_from) * pp_ease(pp.scroll, now, PP_SCROLL_MS);
        pp_draw_aisle((1.0f - enter) * 0.7f);
        pp_top();
        if (!current_count() && view != VIEW_SEARCH)
            pp_text(84, 70, menu_word[WORD_LOADING], PP_WHITE, 20U, 0);
        pp_foot(0);
        if (view == VIEW_ADD) pp_draw_add();
        else if (view == VIEW_CHOICES) pp_draw_choices();
        else if (view == VIEW_SEARCH) pp_draw_search();
    }
}

static void pp_frame(u64 now) {
    pp_compose(now);
    pp_present();
}

/* Where to stand when a place is shown that wasn't a moment ago. */
static void pp_arrive(u64 now, int may) {
    pp.room = pp_in_room();
    pp.glide = 0U;
    pp.until[0] = pp.until[1] = pp.until[2] = pp.until[3] = 0U;
    if (pp.room) {
        pp_lay_out();
        if (!pp.placed && selection && selection < pp_stations) pp.me = pp_before(selection);
        else if (!pp.placed) pp.me = pp_door_step;
        pp.placed = 1;
        pp.target = pp_target(&pp.me);
        /* Back from a page: its own corner is in front of you. */
        if (selection < pp_stations && pp.target != (int)selection) {
            pp.me = selection ? pp_before(selection) : pp_door_step;
            pp.target = (int)selection;
        }
    } else {
        pp.scroll = 0U;
        pp.cam = pp.cam_from = pp.cam_to = pp_aisle_stop();
    }
    pp.enter = may ? now - PP_MS : 0U;
}

static int pp_shown_once;

static int look_frame(void) {
    u64 now = boot_ms();
    u32 place = view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    int may, same;
    if (!look_screen()) return 0;
    may = pp_shown_once && look_may_animate() && !saver && !menu_dim_level;
    same = pp_shown_once && view == pp.view && menu_page == pp.page && place == pp.place;
    /* A sheet over a list keeps the aisle where it was. */
    if (!same && (view == VIEW_ADD || view == VIEW_CHOICES)) {
        pp.enter = 0U;
    } else if (!same || (pp.room && pp.count != current_count())) {
        pp_arrive(now, may);
    } else if (!pp.room && view != VIEW_ADD) {
        float stop = pp_aisle_stop();
        if (stop != pp.cam_to) {
            float far = pp_abs(stop - pp.cam);
            pp.cam_from = may && far < 6.0f ? pp.cam : stop;
            pp.cam_to = stop;
            pp.scroll = may && far < 6.0f ? now - PP_MS : 0U;
        }
    }
    pp.view = view, pp.page = menu_page, pp.place = place, pp.count = current_count();
    pp_frame(now);
    pp_shown_once = 1;
    pp.next = now + PP_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    pp.me = pp_door_step;
    pp.target = (int)selection;
    pp.room = 1;
    pp_frame(boot_ms());
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* ---- walking ---- */

static const u32 pp_pad[4] = {BTN_DPAD_UP, BTN_DPAD_DOWN, BTN_DPAD_LEFT, BTN_DPAD_RIGHT};

/* How hard each way is asked for: forward, and turning right, -1..1. */
static void pp_wishes(u64 now, float *ahead, float *turn) {
    u64 held[12] = {0};
    int down[4];
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) < 0)
        for (u32 i = 0U; i < 12U; i++) held[i] = 0U;
    for (u32 i = 0U; i < 4U; i++)
        down[i] = (held[pp_pad[i] / 64U] >> (pp_pad[i] % 64U) & 1U) || now < pp.until[i];
    *ahead = (float)(down[0] - down[1]);
    *turn = (float)(down[3] - down[2]);
    if (*ahead == 0.0f && (pp.stick_y > PP_STICK || pp.stick_y < -PP_STICK))
        *ahead = pp_clamp((float)-pp.stick_y / 1700.0f, -1.0f, 1.0f);
    if (*turn == 0.0f && (pp.stick_x > PP_STICK || pp.stick_x < -PP_STICK))
        *turn = pp_clamp((float)pp.stick_x / 1700.0f, -1.0f, 1.0f);
}

/* The corner in front becomes the chosen row, so that A opens it. */
static void pp_choose(void) {
    if (pp.target < 0 || (u32)pp.target == selection) return;
    selection = (u32)pp.target;
    preserve_early_handoff_state();
}

static void pp_move(u64 now) {
    float ahead, turn, dt;
    if (pp.glide) {
        float t = pp_ease(pp.glide, now, PP_GLIDE_MS);
        float way = pp.to.yaw - pp.from.yaw;
        while (way > 3.14159265f) way -= 6.2831853f;
        while (way < -3.14159265f) way += 6.2831853f;
        pp.me.x = pp.from.x + (pp.to.x - pp.from.x) * t;
        pp.me.z = pp.from.z + (pp.to.z - pp.from.z) * t;
        pp.me.yaw = pp.from.yaw + way * t;
        if (now >= pp.glide + PP_GLIDE_MS) pp.glide = 0U, pp.me = pp.to;
        return;
    }
    if (!pp.walked) return;
    pp_wishes(now, &ahead, &turn);
    dt = (float)(u32)(now - pp.walked < 40U ? now - pp.walked : 40U) * 0.001f;
    if (ahead == 0.0f && turn == 0.0f) {
        pp.walked = 0U;
        return;
    }
    pp.walked = now;
    pp.me.yaw += turn * PP_TURN * dt;
    if (pp.me.yaw > 3.14159265f) pp.me.yaw -= 6.2831853f;
    if (pp.me.yaw < -3.14159265f) pp.me.yaw += 6.2831853f;
    if (ahead != 0.0f) {
        float far = ahead * PP_WALK * dt;
        float x = pp.me.x + pp_sin(pp.me.yaw) * far;
        float z = pp.me.z + pp_sin(pp.me.yaw + 1.5707963f) * far;
        /* One way at a time, so that one slides along what one walks into. */
        if (pp_free(x, pp.me.z)) pp.me.x = x;
        if (pp_free(pp.me.x, z)) pp.me.z = z;
    }
    pp.target = pp_target(&pp.me);
    pp_choose();
}

static void pp_start_walking(u64 now) {
    if (!pp.walked) pp.walked = now - PP_MS;
    pp.next = now;
}

static int look_stick(const struct input_event *event) {
    if (event->type != 3U || event->code > 1U) return 0;
    *(event->code ? &pp.stick_y : &pp.stick_x) = event->value;
    if (pp_in_room() && !saver && !menu_dim_level &&
        (event->value > PP_STICK || event->value < -PP_STICK))
        pp_start_walking(boot_ms());
    return 0;
}

static int look_press(u32 code, int *redraw) {
    u64 now = boot_ms();
    *redraw = 0;
    if (!pp_in_room() || !pp_shown_once) return 0;
    for (u32 i = 0U; i < 4U; i++) {
        if (code != pp_pad[i]) continue;
        pp.glide = 0U;
        pp.until[i] = now + PP_TAP_MS;
        pp_start_walking(now);
        return 1;
    }
    /* Facing no corner, A has nothing to open. */
    return code == BTN_EAST && pp.target < 0;
}

/* L1 and R1 in the shop: to the corner before or after. */
static void pp_next_corner(u32 code) {
    u64 now = boot_ms();
    if (pp_stations) {
        u32 at = selection < pp_stations ? selection : 0U;
        /* From between two corners, the first press goes to the chosen one. */
        if (pp.target >= 0)
            at = (at + (code == H700_BTN_TR ? 1U : pp_stations - 1U)) % pp_stations;
        pp.from = pp.me;
        pp.to = pp_before(at);
        pp.target = (int)at;
        pp.walked = 0U;
        pp.glide = look_may_animate() ? now - PP_MS : 1U;
        pp.next = now;
        pp_choose();
    }
}

static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), at = selection, target = at;
    if (!look_screen() || view == VIEW_ADD) return 0;
    if (pp_in_room()) {
        if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN && code != BTN_DPAD_LEFT &&
            code != BTN_DPAD_RIGHT && code != H700_BTN_TL && code != H700_BTN_TR)
            return 0;
        *direction = 0, *steps = 0U;
        /* The menu only passes on to look_press what may open something. */
        if ((code == H700_BTN_TL || code == H700_BTN_TR) && pp_shown_once) pp_next_corner(code);
        return 1;
    }
    if (!count) return 0;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        u32 item = pp_item(at);
        if (view == VIEW_MENU && item >= ITEM_NODE && item < ITEM_SYSTEM &&
            menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING)
            return 0;                     /* they change its value */
        if (code == BTN_DPAD_LEFT) target = at >= 2U ? at - 2U : at;
        else target = at + 2U < count ? at + 2U : at / 2U < (count - 1U) / 2U ? count - 1U : at;
    } else if (code == BTN_DPAD_UP) {
        target = at ? at - 1U : count - 1U;
    } else if (code == BTN_DPAD_DOWN) {
        target = at + 1U < count ? at + 1U : 0U;
    } else if (code == H700_BTN_TL || code == H700_BTN_TR) {
        if (code == H700_BTN_TL) target = at > 8U ? at - 8U : 0U;
        else target = at + 8U < count ? at + 8U : count - 1U;
    } else {
        return 0;
    }
    *direction = target > at ? 1 : target < at ? -1 : 0;
    *steps = target > at ? target - at : at - target;
    return 1;
}

static void look_input(void) {}

static int pp_moving(u64 now) {
    if (saver || menu_dim_level || !pp_shown_once) return 0;
    if (pp.enter && now < pp.enter + PP_ENTER_MS + PP_MS) return 1;
    if (pp_in_room()) return pp.glide || pp.walked;
    return pp.scroll && now < pp.scroll + PP_SCROLL_MS + PP_MS;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!pp_moving(now)) return timeout_ms;
    wait = pp.next > now ? pp.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now);
    if (!pp_moving(now) || now < pp.next) return;
    pp.next = now + PP_MS;
    if (pp_in_room()) pp_move(now);
    (void)sys_ioctl(fb_fd, PP_VSYNC, &unused);
    pp_frame(now);
}

#ifdef LOOK_PANEL
/* The quick panel in the store's colours, in the menu's own letters. */
static void look_panel(struct quick_style *s) {
    s->back = PP_INK, s->edge = PP_GOLD, s->title_bar = PP_BAR, s->title = PP_GOLD;
    s->line = PP_GOLD, s->text = PP_WHITE, s->lit = 0x4a3f7aU, s->lit_ink = PP_WHITE;
    s->lit_bar = PP_GOLD, s->quiet = PP_DIM, s->badge = PP_GOLD, s->badge_ink = PP_INK;
    s->radius = 0, s->row_radius = 0;
}
static int look_panel_glyph(int small, u8 c, struct quick_glyph *g) {
    (void)small, (void)c, (void)g;
    return 0;
}
#endif

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_screen()) return;
    pp_clear(PP_INK);
    pp_text(PP_MID_X - (int)pp_length(goodbye_word, 39U) * 3, 72, goodbye_word, PP_GOLD, 39U, 0);
    pp_present();
    framebuffer_barrier();
}
#endif
