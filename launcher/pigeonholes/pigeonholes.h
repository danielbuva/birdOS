/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pigeonholes: a theme for the menu (apps/pigeonholes/README.md). The menu as a
 * wall of twelve compartments a page on striped white, a curved bar with round
 * buttons and a segment clock below, and a gloved hand that locks on to what
 * the D-pad chose. A page slides and what is opened grows to fill the screen. Part of bird-launcher.c, a look (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what the
 * D-pad, A and B mean. The screen is composed out of sight; the hand, the name
 * bubble and the page arrows are laid over it as rows are copied, so the hand
 * can move without anything being drawn again. A move inside a page draws two
 * compartments and the foot, not the wall. Nothing moves once a movement has
 * ended: an idle screen wakes once a minute, for the
 * clock, and not at all once dimmed. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h"
#include "../bird-date.h"

/* The card's file of what the first picture has no need of: the other scenes,
 * the largest letters and the small signs. Read a piece at a time
 * once the menu is up (pg_card_read). */
static u8 pg_card_store[PG_CARD_BYTES];
static u32 pg_card_got; /* PG_CARD_BYTES: all of it is here */

static int sc_loaded(void) { return pg_card_got == PG_CARD_BYTES; }

#define PW 720
#define PH 480
#define PG_COLS 4
#define PG_ROWS 3
#define PG_CELLS 12
#define PG_X 56
#define PG_Y 38
#define PG_TILE_W 144
#define PG_TILE_H 92
#define PG_GAP 10
#define PG_GAP_Y 10
#define PG_STEP (PG_TILE_W + PG_GAP)
#define PG_PAGE (PG_COLS * PG_STEP) /* how far a page slides */
#define PG_RADIUS 13
#define PG_GRID_TOP 30      /* a sliding page takes the rows between these */
#define PG_GRID_END 340
#define PG_PAPER 0xe9e9e9U
#define PG_STRIPE 0xe4e4e4U
#define PG_INK 0x3a4148U
#define PG_FAINT 0x808890U
#define PG_GREY 0x87888cU   /* the clock and the date */
#define PG_RING 0x37bae6U   /* our blue: what the hand is on, and the bar's line */
#define PG_BAR_TOP 0xdcdee2U
#define PG_BAR_END 0xc7c9cfU
#define PG_DATE_Y 423
#define PG_FRAME_MS 16U
#ifndef PIGEON_SLIDE_MS
#define PIGEON_SLIDE_MS 240U
#endif
#ifndef PIGEON_ZOOM_MS
#define PIGEON_ZOOM_MS 260U /* 0: what is opened is simply there */
#endif
#ifndef PIGEON_CURSOR_MS
#define PIGEON_CURSOR_MS 150U /* the hand's way to what was chosen; 0: at once */
#endif
#ifndef PIGEON_PREVIEW
#define PIGEON_PREVIEW 1    /* 0: A starts a game at once, as in our menu */
#endif
#define FBIO_WAIT_VSYNC 0x40044620UL
#ifndef PIGEON_SCENE_MS
#define PIGEON_SCENE_MS 1800U /* the chosen scene moves this long after a press; 0: never */
#endif
#define PG_SCENE_FRAME_MS 33U
#define PG_BUBBLE_H 26

enum { PG_STILL, PG_SLIDE, PG_ZOOM_IN, PG_ZOOM_OUT, PG_BESIDE };

struct pg_rect { int x, y, w, h; };

static u32 pg_back[PW * PH] __attribute__((aligned(4096))); /* the screen as it will be */
static u32 pg_from[PW * PH] __attribute__((aligned(4096))); /* as it was, while moving */
static u32 pg_over[PW * PG_BUBBLE_H];  /* the name bubble, laid over */
static u32 *pg_to = pg_back;           /* where shapes and letters go */
static int pg_to_h = PH;
static int pg_shown;        /* a frame is on the screen */
static int pg_open;         /* a compartment fills the screen */
static u32 pg_open_code, pg_open_row;

static struct {
    u32 code, depth, row, open, count;
    u32 kind, direction;
    u64 started;
    struct pg_rect rect;    /* the compartment a zoom leaves or ends in */
} pg_at = {.code = 0xffffffffU};

static struct { char zone[64]; u8 known, twelve; } pg_clock;
static u32 pg_minute = 99U;
static u64 pg_input_ms, pg_scene_next;
static u32 pg_scene_t; /* the chosen scene's own clock */
static int pg_again;   /* a moving frame: rims and shadows are already there */
static u32 pg_dock;    /* the hand is on a corner button, 1 to 3; 0: the wall */
static int pg_start = 1; /* an open compartment: the hand is on Start, not Back */
static int pg_dirty;   /* only the hand's place changed */
static int pg_wall_on; /* the wall is up: its arrows are laid over */
static int pg_follow;  /* L1 or R1 took the open channel to the one beside */
static u32 pg_pages;

/* The pointer: where its fingertip is and how it leans (in quarter degrees,
 * positive to the right), and the way it is going. */
static struct {
    int x, y, a;
    int from_x, from_y, from_a, to_x, to_y, to_a;
    u32 length, moves;
    int was_x, was_y; /* the place it was last sent to, before chance */
    u64 started, pushed;
    u8 moving, placed;
} pg_hand;
/* It as it stands turned, premultiplied, and where that lies from the tip. */
#define PG_SPRITE 176
static struct { int a, scale, left, top, w, h; u32 pixel[PG_SPRITE * PG_SPRITE]; } pg_sprite; /* scale 0: none yet */
/* The bubble with the chosen one's whole name. w 0: none. */
static struct { int x, y, w; } pg_bubble;

/* ---- pixels ---- */

static inline u32 pg_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static u32 pg_root(u32 value) {
    u32 r = 0U, bit = value ? 1U << ((31U - (u32)__builtin_clz(value)) & ~1U) : 0U;
    for (; bit; bit >>= 2) {
        if (value >= r + bit) value -= r + bit, r = (r >> 1) + bit;
        else r >>= 1;
    }
    return r;
}

/* How much of the pixel at (dx, dy) inside a corner of this radius is inside. */
static u32 pg_corner(int dx, int dy, int radius) {
    int x = radius * 16 - dx * 16 - 8, y = radius * 16 - dy * 16 - 8;
    u32 square = (u32)(x * x + y * y), edge = (u32)(radius * 16 + 8);
    if (square >= edge * edge) return 0U;
    if (radius > 0 && square < (edge - 15U) * (edge - 15U)) return 256U;
    int far = (int)edge - (int)pg_root(square);
    return far <= 0 ? 0U : far >= 16 ? 256U : (u32)far * 16U;
}

/* Common compartment corners, in sixteenths of coverage. These are the
 * exact pg_corner values divided by 16 at each (column, row). Other
 * radii (including a clipped or moving rim) keep the calculation above. */
static const u8 pg_corner_16[16 * 16] = {
     0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  1,  6, 10, 13, 15, 16,
     0,  0,  0,  0,  0,  0,  0,  0,  3, 10, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  0,  0,  0,  0,  9, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  0,  0,  3, 13, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  0,  4, 15, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  3, 15, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0, 13, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  9, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  3, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0, 10, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     1, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     6, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    10, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    13, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    15, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
};
static const u8 pg_corner_18[18 * 18] = {
     0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  3,  7, 11, 14, 15, 16,
     0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  7, 13, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  0,  0,  0,  0,  0,  6, 14, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  0,  0,  0,  0, 10, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  0,  0,  2, 13, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  0,  2, 14, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0,  0, 13, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  0, 10, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0,  6, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  0, 14, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0,  7, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     0, 13, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     3, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
     7, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    11, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    14, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    15, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
    16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16, 16,
};

/* A rounded rectangle, one colour fading into another from top to bottom. */
static inline void pg_run(u32 *out, int count, u32 tone, u32 alpha) {
    if (!alpha) return;
    if (alpha >= 256U) {
        for (int i = 0; i < count; i++) out[i] = tone;
        return;
    }
    u32 keep = 256U - alpha, rb = (tone & 0xff00ffU) * alpha, g = (tone & 0x00ff00U) * alpha;
    for (int i = 0; i < count; i++) {
        u32 under = out[i];
        out[i] = (((under & 0xff00ffU) * keep + rb) >> 8 & 0xff00ffU) |
                 (((under & 0x00ff00U) * keep + g) >> 8 & 0x00ff00U);
    }
}
static void pg_round(struct pg_rect at, int radius, u32 top, u32 bottom, u32 alpha) {
    if (at.w <= 0 || at.h <= 0 || !alpha) return;
    if (radius * 2 > at.w) radius = at.w / 2;
    if (radius * 2 > at.h) radius = at.h / 2;
    if (radius < 0) radius = 0;
    int left = at.x < 0 ? -at.x : 0, right = at.x + at.w > PW ? PW - at.x : at.w;
    int from = at.y < 0 ? -at.y : 0, to = at.y + at.h > pg_to_h ? pg_to_h - at.y : at.h;
    if (left >= right || from >= to) return;
    const u8 *corners = radius == 18 ? pg_corner_18 : radius == 16 ? pg_corner_16 : 0;
    for (int row = from; row < to; row++) {
        int dy = row < radius ? row : at.h - 1 - row < radius ? at.h - 1 - row : -1;
        u32 tone = top == bottom ? top : pg_mix(top, bottom, (u32)row * 256U / (u32)at.h);
        u32 *out = pg_to + (u32)(at.y + row) * PW;
        if (dy < 0) {
            pg_run(out + (at.x + left), right - left, tone, alpha);
            continue;
        }
        const u8 *corner = corners ? corners + dy * radius : 0;
        int first = left, end = right < radius ? right : radius;
        for (; first < end; first++) {
            u32 a = alpha * (corner ? (u32)corner[first] << 4 : pg_corner(first, dy, radius)) >> 8;
            if (a >= 256U) out[at.x + first] = tone;
            else if (a) out[at.x + first] = pg_mix(out[at.x + first], tone, a);
        }
        end = right < at.w - radius ? right : at.w - radius;
        if (first < end) {
            pg_run(out + (at.x + first), end - first, tone, alpha);
            first = end;
        }
        for (; first < right; first++) {
            u32 a = alpha * (corner ? (u32)corner[at.w - 1 - first] << 4 :
                             pg_corner(at.w - 1 - first, dy, radius)) >> 8;
            if (a >= 256U) out[at.x + first] = tone;
            else if (a) out[at.x + first] = pg_mix(out[at.x + first], tone, a);
        }
    }
}

/* A rounded bar or plate with smooth edges, one colour shading into another. */
static void pg_smooth(struct pg_rect at, int radius, u32 top, u32 bottom, u32 alpha) {
    if (radius * 2 > at.w) radius = at.w / 2;
    if (radius * 2 > at.h) radius = at.h / 2;
    for (int row = 0; row < at.h; row++) {
        int y = at.y + row, dy = radius * 16 - (row * 16 + 8);
        if (y < 0 || y >= pg_to_h) continue;
        if ((at.h - row) * 16 - 8 < radius * 16) dy = radius * 16 - ((at.h - row) * 16 - 8);
        u32 tone = top == bottom ? top : pg_mix(top, bottom, (u32)row * 256U / (u32)at.h);
        for (int column = 0; column < at.w; column++) {
            int x = at.x + column, dx = radius * 16 - (column * 16 + 8);
            u32 a = 256U;
            if (x < 0 || x >= PW) continue;
            if ((at.w - column) * 16 - 8 < radius * 16) dx = radius * 16 - ((at.w - column) * 16 - 8);
            if (dx > 0 && dy > 0) {
                int out = (int)pg_root((u32)(dx * dx + dy * dy)) - radius * 16 + 8;
                a = out <= 0 ? 256U : out >= 16 ? 0U : (u32)(16 - out) * 16U;
            }
            if (a) {
                u32 *to = pg_to + (u32)y * PW + x;
                *to = pg_mix(*to, tone, a * alpha >> 8);
            }
        }
    }
}

/* A rounded compartment: its shadow, a line round it and its inside. */
static void pg_card(struct pg_rect at, u32 top, u32 bottom, u32 line) {
    struct pg_rect shade = {at.x + 1, at.y + 3, at.w, at.h};
    struct pg_rect inner = {at.x + 2, at.y + 2, at.w - 4, at.h - 4};
    pg_round(shade, 18, 0U, 0U, 34U);
    pg_round(at, 18, line, line, 256U);
    pg_round(inner, 16, top, bottom, 256U);
}

/* A mask stretched to a size, in one colour. */
static void pg_mask(int x, int y, const u8 *mask, int mask_w, int mask_h, int w, int h,
                    u32 tone, u32 alpha) {
    if (w <= 0 || h <= 0 || !alpha) return;
    int left = x < 0 ? -x : 0, right = x + w > PW ? PW - x : w;
    int from = y < 0 ? -y : 0, to = y + h > PH ? PH - y : h;
    if (left >= right || from >= to) return;
    if (mask_w == w && mask_h == h) {
        for (int row = from; row < to; row++) {
            const u8 *in = mask + row * w;
            u32 *out = pg_back + (u32)(y + row) * PW;
            for (int column = left; column < right; column++) {
                u32 a = in[column];
                if (a) out[x + column] = pg_mix(out[x + column], tone, a * alpha >> 8);
            }
        }
        return;
    }
    u32 step_x = ((u32)mask_w << 16) / (u32)w;
    u32 step_y = ((u32)mask_h << 16) / (u32)h;
    for (int row = from; row < to; row++) {
        u32 v = (u32)row * step_y, fy = v >> 8 & 255U;
        const u8 *upper = mask + (v >> 16) * (u32)mask_w;
        const u8 *lower = (int)(v >> 16) + 1 < mask_h ? upper + mask_w : upper;
        u32 *out = pg_back + (u32)(y + row) * PW;
        u32 u = (u32)left * step_x;
        for (int column = left; column < right; column++, u += step_x) {
            u32 fx = u >> 8 & 255U, x0 = u >> 16, x1 = x0 + 1U < (u32)mask_w ? x0 + 1U : x0;
            u32 a = ((upper[x0] * (256U - fx) + upper[x1] * fx) * (256U - fy) +
                     (lower[x0] * (256U - fx) + lower[x1] * fx) * fy) >> 16;
            if (a) out[x + column] = pg_mix(out[x + column], tone, a * alpha >> 8);
        }
    }
}

static void pg_icon(int cx, int cy, u32 icon, int size, u32 tone, u32 alpha) {
    pg_mask(cx - size / 2, cy - size / 2, pg_card_store + 8 + PG_ICONS_AT + icon * (PG_ICON_SIZE * PG_ICON_SIZE),
            PG_ICON_SIZE, PG_ICON_SIZE, size, size, tone, alpha);
}

/* ---- letters ---- */

struct pg_font {
    const struct pg_glyph *glyphs;
    const u8 *bits;
    u32 count;
    int ascent, old_scale;
};

static const struct pg_font pg_huge = {pg_huge_glyphs, pg_card_store + 8 + PG_HUGE_BITS, PG_HUGE_COUNT, PG_HUGE_ASCENT, 4};
static const struct pg_font pg_big = {pg_big_glyphs, pg_big_bits, PG_BIG_COUNT, PG_BIG_ASCENT, 3};
static const struct pg_font pg_pill_font = {pg_pill_glyphs, pg_card_store + 8 + PG_PILL_BITS, PG_PILL_COUNT,
                                            PG_PILL_ASCENT, 2};
static const struct pg_font pg_mid = {pg_mid_glyphs, pg_mid_bits, PG_MID_COUNT, PG_MID_ASCENT, 2};
static const struct pg_font pg_name_font = {pg_tile_glyphs, pg_tile_bits, PG_TILE_COUNT,
                                            PG_TILE_ASCENT, 2};
/* The largest letters come with the card's file; the next size stands in. */
static const struct pg_font *pg_huge_now(void) { return sc_loaded() ? &pg_huge : &pg_big; }
static const struct pg_font *pg_pill_now(void) { return sc_loaded() ? &pg_pill_font : &pg_big; }
static const struct pg_font pg_small = {pg_small_glyphs, pg_small_bits, PG_SMALL_COUNT,
                                        PG_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int pg_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct pg_glyph *pg_next_glyph(const struct pg_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 code = more ? (u32)s[0] & (0x3fU >> more) : s[0], index;
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            more = 0, code = '?';
            break;
        }
        code = code << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    index = code >= 32U && code < 127U ? code - 32U
            : code >= 160U && code < 256U ? code - 160U + 95U
            : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index < font->count ? index : 0U];
}

static int pg_width(const struct pg_font *font, const char *text) {
    int width = 0;
    if (pg_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += pg_next_glyph(font, &text)->advance;
    return width;
}

/* Draws from x with the middle of the letters at y, cut with three dots at
 * limit. Returns where it ended. */
static int pg_text(const struct pg_font *font, int x, int y, const char *text, u32 tone,
                   int limit) {
    int top = y - font->ascent * 60 / 100 - 2, pen = x, end = x + limit, cut;
    if (pg_coded(text)) {
        volatile u8 *display = fb;
        fb = (volatile u8 *)pg_to;
        if (y >= 4 * font->old_scale && y + 4 * font->old_scale < pg_to_h)
            draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone,
                              (u32)(limit / (6 * font->old_scale)));
        fb = display;
        return x + (pg_width(font, text) < limit ? pg_width(font, text) : limit);
    }
    text = look_said(text);
    cut = pg_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct pg_glyph *g = pg_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        /* Native letter masks already have their final dimensions and
         * opacity. Keep the exact clip and blend, without a scaling call. */
        int x0 = pen + g->left, y0 = top + g->top;
        int from = x0 < 0 ? -x0 : 0;
        int to = x0 + g->width > PW ? PW - x0 : g->width;
        int first = y0 < 0 ? -y0 : 0;
        int last = y0 + g->height > pg_to_h ? pg_to_h - y0 : g->height;
        const u8 *bits = font->bits + g->at;
        if (from < to)
            for (int row = first; row < last; row++) {
                u32 *out = pg_to + (u32)(y0 + row) * PW;
                const u8 *in = bits + row * g->width;
                for (int column = from; column < to; column++) {
                    u32 a = in[column];
                    if (a) out[x0 + column] = pg_mix(out[x0 + column], tone, a);
                }
            }
        pen += g->advance;
    }
    if (cut) pen = pg_text(font, pen, y, "...", tone, limit);
    return pen;
}

static void pg_middle(const struct pg_font *font, int cx, int y, const char *text, u32 tone,
                      int limit) {
    int width = pg_width(font, text);
    if (width > limit) width = limit;
    (void)pg_text(font, cx - width / 2, y, text, tone, limit);
}

/* A name in at most two lines, broken at a space. Returns the lines used. */
static int pg_two_lines(const struct pg_font *font, int cx, int y, int step, const char *text,
                        u32 tone, int limit) {
    char first[96];
    u32 length = 0U, fit = 0U;
    if (pg_width(font, text) <= limit) {
        pg_middle(font, cx, y, text, tone, limit);
        return 1;
    }
    for (; text[length] && length + 1U < sizeof(first); length++) {
        if (text[length] == ' ') {
            first[length] = 0;
            if (pg_width(font, first) > limit) break;
            fit = length;
        }
        first[length] = text[length];
    }
    if (!fit) {
        pg_middle(font, cx, y, text, tone, limit);
        return 1;
    }
    first[fit] = 0;
    pg_middle(font, cx, y - step / 2, first, tone, limit);
    pg_middle(font, cx, y + step / 2, text + fit + 1U, tone, limit);
    return 2;
}

/* The menu's words are capitals; here they are written as a title is. */
static const char *pg_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (pg_coded(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = !sentence && (c == ' ' || c == '&' || c == '/');
        out[length++] = c;
    }
    out[length] = 0;
    for (u32 i = 0U; i < sizeof(kept) / sizeof(kept[0]); i++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[i][0][n] && out[at + n] == kept[i][0][n]) n++;
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') || (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

/* A game's or a song's name: the library keeps names in capitals. */
static const char *pg_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (pg_coded(name)) return name;
    for (const char *at = name; *at; at++)
        if (*at >= 'a' && *at <= 'z') return name;
    for (; name[length] && length + 1U < size; length++) out[length] = name[length];
    out[length] = 0;
    while (word < length) {
        u32 end = word;
        int roman = 1;
        while (end < length && out[end] != ' ') {
            if (out[end] != 'I' && out[end] != 'V' && out[end] != 'X') roman = 0;
            end++;
        }
        if (!roman)
            for (u32 i = word + 1U; i < end; i++)
                if (out[i] >= 'A' && out[i] <= 'Z' && out[i - 1U] != '-' && out[i - 1U] != '(')
                    out[i] = (char)(out[i] + 32);
        word = end + 1U;
    }
    return out;
}

static const char *pg_system(const char *name, char *out, u32 size) {
    return look_system_name(name, out, size);
}

static const char *pg_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return pg_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return pg_system(name, out, size);
    return pg_name(name, out, size);
}

/* ---- the time ---- */

struct pg_date { u32 year, month, day, hour, minute, weekday; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct pg_date pg_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct pg_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    date.weekday = (u32)((days + 4) % 7);
    return date;
}

static long pg_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long pg_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = pg_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? pg_days((long)year + 1, 1, 1) : pg_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long pg_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end, local;
    int summer;
    u32 year;
    for (const char *at = pg_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    local = utc + rule->std * 60L;
    year = pg_date_of(local).year;
    start = pg_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = pg_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void pg_read_clock(void) {
    char text[1024];
    long count;
    if (pg_clock.known || !look_may_animate()) return;
    pg_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(pg_clock.zone) && line[5 + n] > ' ') {
                pg_clock.zone[n] = line[5 + n];
                n++;
            }
            pg_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) pg_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static long pg_seconds(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    return (long)now.sec;
}

/* ---- what stands where ---- */

#include "scenes.h"

/* Which scene each part of the menu has, by its address. */
static const struct { const char *start; u8 scene; } pg_scenes[] = {
    {"menu-play-search", SC_SEARCH}, {"menu-play-systems", SC_SYSTEMS},
    {"menu-play-ports-portmaster", SC_UPDATES}, {"menu-play-ports", SC_PORTS},
    {"menu-play-together", SC_TOGETHER}, {"menu-play", SC_PLAY}, {"menu-listen", SC_LISTEN},
    {"menu-read", SC_READ}, {"menu-watch", SC_WATCH}, {"menu-create", SC_CREATE},
    {"menu-tools", SC_TOOLS}, {"menu-recent", SC_RECENT}, {"menu-manage-games-saves", SC_SAVES},
    {"menu-manage-games", SC_FOLDER}, {"menu-manage-system-storage", SC_STORAGE},
    {"menu-manage-system-updates", SC_UPDATES}, {"menu-manage-applications", SC_SOFTWARE},
    {"menu-manage-appearance-tiles", SC_SOFTWARE}, {"menu-manage-appearance", SC_LOOKS},
    {"menu-manage-screen", SC_DISPLAY}, {"menu-manage-controls-tester", SC_TESTER},
    {"menu-manage-battery", SC_BATTERY}, 
    {"menu-manage-controls", SC_HARDWARE}, {"menu-manage-network-wifi", SC_WIFI},
    {"menu-manage-network-bluetooth", SC_BLUETOOTH}, {"menu-manage-network", SC_NETWORK},
    {"menu-manage-players", SC_PLAYERS}, {"menu-manage-system-language", SC_LANGUAGE},
    {"menu-manage-system-menulock-mode", SC_LOCK}, {"menu-manage-system-menulock-code", SC_LOCK},
    {"menu-manage-system-about", SC_INFO}, {"menu-manage-system", SC_SYSTEM},
    {"menu-manage", SC_MANAGE}, {"menu-quit-sleep", SC_SLEEP}, {"menu-quit-restart", SC_RESTART},
    {"menu-quit-shutdown", SC_POWER}, {"menu-quit", SC_QUIT}, {"menu-favorites", SC_STAR},
    {"menu-collections", SC_STACK},
};

/* The scene of a row, and what varies it: a name of its own. */
static u32 pg_scene_of(u32 item, u32 *seed) {
    u32 index = item & ITEM_INDEX, hash = 2166136261U;
    const char *name = item_name(item);
    for (const char *at = name; at && *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    *seed = hash;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[index];
        const char *key = node->key;
        for (u32 i = 0U; key && i < sizeof(pg_scenes) / sizeof(pg_scenes[0]); i++)
            if (string_starts_with(key, pg_scenes[i].start)) return pg_scenes[i].scene;
        return SC_APP;
    }
    if (item < ITEM_MEDIA) return sc_of_system(catalog_system_name(catalog_entry_system(item)));
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? SC_LISTEN
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? SC_READ : SC_WATCH;
    }
    if (item < ITEM_CATEGORY) return sc_of_system(catalog_system_name(index));
    return item < ITEM_COLLECTION ? SC_FOLDER : SC_STACK;
}

/* A setting or a line of information: its name and what it says. */
static const char *pg_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    label = node->label;
    text += string_length(label) < string_length(text) ? string_length(label) : 0U;
    while (*text == ' ') text++;
    *name = label;
    return text;
}

/* The views that are a panel of their own and not the wall. */
static int pg_panel(void) { return view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD; }

/* Which page or list is on the screen, and how far in it is. */
static u32 pg_code(void) {
    return view << 24 | (view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                         : view == VIEW_MEDIA_ENTRIES ? active_media_category
                         : view == VIEW_MEDIA_CATEGORIES ? media_section : 0U);
}

static u32 pg_depth(void) {
    u32 at = view == VIEW_MENU ? menu_page : view_node(), depth = 0U;
    while (at) at = menu_parent(at), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    if (pg_panel()) depth += 8U;
    return depth * 2U + (pg_open ? 1U : 0U);
}

static struct pg_rect pg_cell(u32 row) {
    u32 cell = row % PG_CELLS;
    struct pg_rect at = {PG_X + (int)(cell % PG_COLS) * PG_STEP,
                         PG_Y + (int)(cell / PG_COLS) * (PG_TILE_H + PG_GAP_Y),
                         PG_TILE_W, PG_TILE_H};
    return at;
}

/* ---- covers ---- */

/* Every game compartment on the screen wears its box art, whole, over the art's
 * own colours, so a cover of any shape fits. They are read one at a time when no
 * press waits (LOOK_PICTURES 2), never on a press, and kept. */
#define PG_COVER_W PG_LIFT_W /* the raised compartment */
#define PG_COVER_H PG_LIFT_H
#define PG_COVERS 30U              /* a page, the columns beside and some back */

static struct pg_cover {
    u32 item, used; /* item + 1; 0: free */
    u8 has;         /* 0: the game has no picture */
    u32 pixel[PG_COVER_W * PG_COVER_H];
} pg_cover[PG_COVERS];
static u32 pg_cover_used, pg_cover_card;
/* The chosen game's picture at its own size, for the opened compartment. */
static struct { u32 item, w, h; u32 pixel[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT]; } pg_large;
/* Four by three of a picture's colours, run into each other behind it. */
struct pg_tones { u32 cell[3][4]; };

static void pg_tones_of(struct pg_tones *to, const u32 *from, u32 w, u32 h) {
    for (u32 j = 0U; j < 3U; j++)
        for (u32 i = 0U; i < 4U; i++) {
            u32 r = 0U, g = 0U, b = 0U;
            for (u32 y = 0U; y < 4U; y++)
                for (u32 x = 0U; x < 4U; x++) {
                    u32 pixel = from[(j * 4U + y) * h / 12U * w + (i * 4U + x) * w / 16U];
                    r += pixel >> 16 & 255U, g += pixel >> 8 & 255U, b += pixel & 255U;
                }
            to->cell[j][i] = pg_mix((r / 16U) << 16 | (g / 16U) << 8 | b / 16U, 0x101620U, 70U);
        }
}

static u32 pg_tone_at(const struct pg_tones *t, u32 x, u32 y, u32 w, u32 h) {
    u32 fx = x * 768U / w, fy = y * 512U / h, i = fx >> 8, j = fy >> 8;
    u32 i1 = i < 3U ? i + 1U : i, j1 = j < 2U ? j + 1U : j;
    return pg_mix(pg_mix(t->cell[j][i], t->cell[j][i1], fx & 255U),
                  pg_mix(t->cell[j1][i], t->cell[j1][i1], fx & 255U), fy & 255U);
}

/* A picture's pixel between its four neighbours; u and v in 256ths. */
static u32 pg_between(const u32 *from, u32 w, u32 h, u32 u, u32 v) {
    u32 x = u >> 8, y = v >> 8, x1 = x + 1U < w ? x + 1U : x, y1 = y + 1U < h ? y + 1U : y;
    if (x >= w) x = x1 = w - 1U;
    if (y >= h) y = y1 = h - 1U;
    return pg_mix(pg_mix(from[y * w + x], from[y * w + x1], u & 255U),
                  pg_mix(from[y1 * w + x], from[y1 * w + x1], u & 255U), v & 255U);
}

/* The strongest of a picture's colours, and how strong. */
static u32 pg_strongest(const struct pg_tones *tones) {
    u32 found = 0x2f9fe0U;
    int best = 40;
    for (u32 row = 0U; row < 3U; row++)
        for (u32 column = 0U; column < 4U; column++) {
            u32 tone = tones->cell[row][column];
            int r = tone >> 16 & 255, g = tone >> 8 & 255, b = tone & 255;
            int most = r > g ? r > b ? r : b : g > b ? g : b;
            int least = r < g ? r < b ? r : b : g < b ? g : b;
            if (most - least > best) best = most - least, found = tone;
        }
    return found;
}

/* A game's compartment: its cover's own picture from edge to edge, with the
 * box's spine (left, in thousandths) and a little all round cut off, the upper
 * part kept because the name is there. A light lies across the top of it. */
static void pg_cover_make(struct pg_cover *to, const u32 *from, u32 w, u32 h, u32 spine) {
    u32 x0 = w * (spine ? spine : 25U) / 1000U, wide = w - x0 - w * 15U / 1000U;
    u32 y0 = 0U;
    /* The compartment shows the middle of the buffer, so much of the cover. */
    u32 high = wide * PG_TILE_H / PG_TILE_W, most = h;
    if (high > most) x0 += (wide - most * PG_TILE_W / PG_TILE_H) / 2U, high = most,
                     wide = most * PG_TILE_W / PG_TILE_H;
    const int ox = (PG_COVER_W - PG_TILE_W) / 2, oy = (PG_COVER_H - PG_TILE_H) / 2;
    for (u32 y = 0U; y < PG_COVER_H; y++)
        for (u32 x = 0U; x < PG_COVER_W; x++) {
            int tx = (int)x - ox, ty = (int)y - oy;
            tx = tx < 0 ? 0 : tx >= PG_TILE_W ? PG_TILE_W - 1 : tx;
            ty = ty < 5 ? 0 : ty >= PG_TILE_H ? PG_TILE_H - 6 : ty - 5; /* room above the name */
            u32 r = 0U, g = 0U, b = 0U;
            for (u32 k = 0U; k < 4U; k++) {
                u32 u = x0 * 256U + ((u32)tx * 4U + (k & 1U ? 3U : 1U)) * wide * 64U / PG_TILE_W;
                u32 v = y0 * 256U + ((u32)ty * 4U + (k & 2U ? 3U : 1U)) * high * 64U / PG_TILE_H;
                u32 p = pg_between(from, w, h, u, v);
                r += p >> 16 & 255U, g += p >> 8 & 255U, b += p & 255U;
            }
            u32 tone = r / 4U << 16 | g / 4U << 8 | b / 4U;
            u32 gloss = PG_COVER_H * 3U / 8U;
            u32 edge = x * 24U / PG_COVER_W; /* the light's lower line leans */
            if (y + edge < gloss) tone = pg_mix(tone, 0xffffffU, 16U + (gloss - y - edge));
            to->pixel[y * PG_COVER_W + x] = tone;
        }
    if (spine != 185U) return;
    /* A handheld's seal sits by the right edge, under the name: that corner
     * goes down into shade. */
    for (u32 y = PG_COVER_H * 3U / 10U; y < PG_COVER_H; y++)
        for (u32 x = PG_COVER_W * 3U / 4U; x < PG_COVER_W; x++) {
            u32 across = (x - PG_COVER_W * 3U / 4U) * 256U / (PG_COVER_W / 6U);
            u32 down = (y - PG_COVER_H * 3U / 10U) * 256U / (PG_COVER_H / 8U);
            u32 share = (across > 256U ? 256U : across) * (down > 256U ? 256U : down) >> 8;
            u32 *out = to->pixel + y * PG_COVER_W + x;
            *out = pg_mix(*out, pg_mix(*out, 0x101828U, 210U), share);
        }
}

/* How much of a cover's left side is the box and not the picture. */
static u32 pg_spine(u32 item) {
    const char *name = catalog_system_name(catalog_entry_system(item));
    static const struct { const char *system; u16 spine; } boxes[5] = {
        {"GAME BOY ADVANCE", 120}, {"GAME BOY COLOR", 185}, {"GAME BOY", 185},
        {"MEGA DRIVE", 175}, {"PLAYSTATION", 130}};
    for (u32 n = 0U; n < 5U; n++) {
        u32 i = 0U;
        while (name[i] && name[i] == boxes[n].system[i]) i++;
        if (!name[i] && !boxes[n].system[i]) return boxes[n].spine;
    }
    return 0U;
}

static struct pg_cover *pg_cover_of(u32 item) {
    for (u32 i = 0U; i < PG_COVERS; i++)
        if (pg_cover[i].item == item + 1U) return &pg_cover[i];
    return 0;
}

static int pg_covers_shown(void) { return view_takes_pictures() && storage_ready; }

/* The next game on the screen whose cover has not been read, the chosen first. */
static u32 pg_cover_due(void) {
    u32 count = current_count(), first = selection / PG_CELLS * PG_CELLS;
    u32 pages = count ? (count - 1U) / PG_CELLS + 1U : 1U, page = selection / PG_CELLS;
    if (!count || !pg_covers_shown() || !pg_wall_on) return ITEM_NONE;
    if (pg_cover_card != (u32)catalog.id_a) { /* another catalogue: other games */
        pg_cover_card = (u32)catalog.id_a;
        for (u32 i = 0U; i < PG_COVERS; i++) pg_cover[i].item = 0U;
        pg_large.item = 0U;
    }
    for (u32 n = 0U; n <= PG_CELLS + 2U * PG_ROWS; n++) {
        u32 row;
        if (!n) row = selection;
        else if (n <= PG_CELLS) row = first + n - 1U;
        else if (pages < 2U) break;
        else if (n <= PG_CELLS + PG_ROWS)
            row = (page + pages - 1U) % pages * PG_CELLS + (n - PG_CELLS - 1U) * PG_COLS + PG_COLS - 1U;
        else row = (page + 1U) % pages * PG_CELLS + (n - PG_CELLS - PG_ROWS - 1U) * PG_COLS;
        if (row >= count) continue;
        u32 item = item_on_row(row);
        if (item >= ITEM_MEDIA) continue;
        struct pg_cover *c = pg_cover_of(item);
        if (!c) return item;
        c->used = ++pg_cover_used;
    }
    return ITEM_NONE;
}

static int pg_large_due(void) {
    u32 item = item_on_row(selection);
    return item < ITEM_MEDIA && pg_covers_shown() && !pg_panel() && pg_large.item != item + 1U;
}

/* Reads one picture: a compartment's, or the chosen one's at its own size. */
/* A picture of a game from a store beside the boxes': its logo (".logo": the
 * colours above, how solid each point is below) or a screenshot (".snap").
 * Decoded into `to`. 0: none. */
static __attribute__((noinline, minsize)) int pg_store_read(u32 item, const char *suffix, u32 *to,
                                                            u32 *width, u32 *height) {
    const char *path = item < ITEM_MEDIA ? catalog_entry_path(item) : "";
    char system[sizeof(current_art->name)];
    const struct art_entry *entry;
    if (!string_starts_with(path, CATALOG_GAME_ROOT "/") || !art_system_of(path, system))
        return 0;
    u64 length = string_length(system);
    if (length + 6U > sizeof(system)) return 0;
    (void)append_text(system, (u32)length, suffix);
    if (!open_art(system)) return 0;
    entry = art_find(current_art->table, art_hash(path));
    if (!entry || entry->width < 16U || entry->height < 16U || entry->width > PICTURE_MAX_WIDTH ||
        entry->height > PICTURE_MAX_HEIGHT ||
        read_exact(art_pix_fd, picture_blocks, art_bytes(entry->width, entry->height),
                   art_offset(entry, 0)))
        return 0;
    art_draw(to, entry->width, picture_blocks, entry->width, entry->height);
    *width = entry->width, *height = entry->height;
    return 1;
}

/* A game's logo and screenshot, unpacked: the chosen one's, or the one a
 * compartment is being made from. */
struct pg_pieces_of {
    u32 logo[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
    u32 *snap;
    u32 lw, lh, sw, sh; /* lh: of the colours alone; 0: none */
};
static struct pg_pieces_of pg_of_large, pg_of_tile;

static void pg_read_logo(u32 item, struct pg_pieces_of *to) {
    to->lh = to->sh = 0U;
    if (!pg_store_read(item, ".logo", to->logo, &to->lw, &to->lh)) return;
    if (to->lw < 32U) { /* kept as a blank: the project has no logo for it */
        to->lh = 0U;
        return;
    }
    to->lh /= 2U;
}

/* A colour made as strong as it can be without growing darker. */
static u32 pg_vivid(u32 tone) {
    int r = (int)(tone >> 16 & 255U), g = (int)(tone >> 8 & 255U), b = (int)(tone & 255U);
    int most = r > g ? r > b ? r : b : g > b ? g : b, least = r < g ? r < b ? r : b : g < b ? g : b;
    if (most - least < 12) return 0x38a8e8U; /* no colour of its own: the menu's */
    r = 40 + (r - least) * 200 / (most - least);
    g = 40 + (g - least) * 200 / (most - least);
    b = 40 + (b - least) * 200 / (most - least);
    return (u32)r << 16 | (u32)g << 8 | (u32)b;
}

/* One point of the ground behind a logo, at (x, y) of a w by h place: the
 * game's colour, lighter above, with its screenshot showing through. */
static u32 pg_ground(const struct pg_pieces_of *of, u32 tone, u32 x, u32 y, u32 w, u32 h) {
    u32 fill = pg_mix(0xffffffU, tone, y * 140U / h + 14U);
    if (!of->sh) return fill;
    /* A strip across the center of the screenshot, at its own aspect ratio. */
    u32 height = h * of->sw / w;
    if (height > of->sh) height = of->sh;
    u32 v = (of->sh - height) / 2U + y * height / h;
    u32 p = of->snap[v * of->sw + x * of->sw / w];
    return pg_mix(fill, p, 21U);
}

#define PG_LOGO_WIDE 520U
#define PG_LOGO_HIGH 232U
#define PG_LOGO_EDGE 6

/* A logo at the size it is drawn, with room round it for its edge: colour as
 * 0x00RRGGBB, and how solid each point is. Every point is the mean of the
 * source under it, so that no edge comes out in steps. */
static u32 pg_fit_tone[(PG_LOGO_WIDE + 2 * PG_LOGO_EDGE) * (PG_LOGO_HIGH + 2 * PG_LOGO_EDGE)];
static u8 pg_fit_solid[sizeof(pg_fit_tone) / sizeof(pg_fit_tone[0])];

static void pg_logo_fit(const struct pg_pieces_of *of, u32 w, u32 h) {
    u32 pitch = w + 2U * PG_LOGO_EDGE, rows = h + 2U * PG_LOGO_EDGE;
    u32 step = of->lw * 256U / w, parts = step > 256U ? 3U : 2U;
    for (u32 i = 0U; i < pitch * rows; i++) pg_fit_tone[i] = 0U, pg_fit_solid[i] = 0U;
    for (u32 y = 0U; y < h; y++)
        for (u32 x = 0U; x < w; x++) {
            u32 r = 0U, g = 0U, b = 0U, a = 0U;
            for (u32 k = 0U; k < parts * parts; k++) {
                u32 u = x * step + (k % parts * 2U + 1U) * step / (2U * parts);
                u32 v = y * step + (k / parts * 2U + 1U) * step / (2U * parts);
                if (v >= of->lh * 256U) v = of->lh * 256U - 1U;
                u32 here = pg_between(of->logo + of->lw * of->lh, of->lw, of->lh, u, v) >> 8 & 255U;
                if (!here) continue;
                u32 p = pg_between(of->logo, of->lw, of->lh, u, v);
                r += (p >> 16 & 255U) * here, g += (p >> 8 & 255U) * here, b += (p & 255U) * here;
                a += here;
            }
            if (!a) continue;
            u32 at = (y + PG_LOGO_EDGE) * pitch + x + PG_LOGO_EDGE;
            pg_fit_tone[at] = r / a << 16 | g / a << 8 | b / a;
            a /= parts * parts;
            pg_fit_solid[at] = (u8)(a > 248U ? 255U : a);
        }
}

/* The logo over what is there, its middle at (cx, cy), within wide by high,
 * edged in white over a soft shadow, `edge` points wide. into: rows of pitch. */
static void pg_logo_over(u32 *into, u32 pitch, u32 rows, const struct pg_pieces_of *of, int cx,
                         int cy, u32 wide, u32 high, int edge) {
    u32 w = wide, h = of->lh * wide / of->lw;
    if (h > high) h = high, w = of->lw * high / of->lh;
    if (!w || !h || w > PG_LOGO_WIDE || h > PG_LOGO_HIGH) return;
    pg_logo_fit(of, w, h);
    int fit_w = (int)w + 2 * PG_LOGO_EDGE, fit_h = (int)h + 2 * PG_LOGO_EDGE;
    int left = cx - fit_w / 2, top = cy - fit_h / 2;
    static const signed char way[8][2] = {{4, 0}, {-4, 0}, {0, 4}, {0, -4},
                                          {3, 3}, {-3, 3}, {3, -3}, {-3, -3}};
    for (int y = 0; y < fit_h + edge; y++) {
        if (top + y < 0 || top + y >= (int)rows) continue;
        for (int x = 0; x < fit_w; x++) {
            if (left + x < 0 || left + x >= (int)pitch) continue;
            u32 *out = into + (u32)(top + y) * pitch + (u32)(left + x);
            u32 white = 0U, shade = 0U;
            for (int k = 0; k < 8; k++) {
                int u = x + way[k][0] * edge / 4, v = y + way[k][1] * edge / 4;
                if (u < 0 || u >= fit_w) continue;
                if (v >= 0 && v < fit_h && pg_fit_solid[v * fit_w + u] > white)
                    white = pg_fit_solid[v * fit_w + u];
                v -= edge;
                if (v >= 0 && v < fit_h) shade += pg_fit_solid[v * fit_w + u];
            }
            if (shade) *out = pg_mix(*out, 0x142036U, shade * 100U / (8U * 255U));
            if (white) *out = pg_mix(*out, 0xffffffU, white + (white >> 7));
            if (y < fit_h && pg_fit_solid[y * fit_w + x]) {
                u32 a = pg_fit_solid[y * fit_w + x];
                *out = pg_mix(*out, pg_fit_tone[y * fit_w + x], a + (a >> 7));
            }
        }
    }
}

/* A game's compartment as a banner of its own: the ground, the logo large in
 * the middle, a light across the top. */
static void pg_banner_make(struct pg_cover *to, const struct pg_pieces_of *of, u32 tone) {
    tone = pg_vivid(tone);
    for (u32 y = 0U; y < PG_COVER_H; y++)
        for (u32 x = 0U; x < PG_COVER_W; x++)
            to->pixel[y * PG_COVER_W + x] = pg_ground(of, tone, x, y, PG_COVER_W, PG_COVER_H);
    pg_logo_over(to->pixel, PG_COVER_W, PG_COVER_H, of, PG_COVER_W / 2, PG_COVER_H / 2,
                 PG_TILE_W - 20, PG_TILE_H - 20, 2);
    for (u32 y = 0U; y < PG_COVER_H * 3U / 8U; y++)
        for (u32 x = 0U; x < PG_COVER_W; x++) {
            u32 edge = x * 20U / PG_COVER_W, gloss = PG_COVER_H * 3U / 8U;
            if (y + edge < gloss)
                to->pixel[y * PG_COVER_W + x] =
                    pg_mix(to->pixel[y * PG_COVER_W + x], 0xffffffU, 10U + (gloss - y - edge) / 2U);
        }
}

static void pg_large_read(void) {
    u32 item = item_on_row(selection), w = 0U, h = 0U;
    pg_large.item = item + 1U;
    pg_large.w = pg_large.h = 0U;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 16U || h < 16U) return;
    art_draw(pg_large.pixel, w, picture_blocks, w, h);
    pg_large.w = w, pg_large.h = h;
    pg_read_logo(item, &pg_of_large);
}

static void pg_cover_read(u32 item) {
    static u32 whole[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
    struct pg_cover *to = &pg_cover[0];
    u32 w = 0U, h = 0U;
    for (u32 i = 1U; i < PG_COVERS; i++)
        if (pg_cover[i].used < to->used) to = &pg_cover[i];
    to->item = item + 1U;
    to->used = ++pg_cover_used;
    to->has = 0U;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 16U || h < 16U) return;
    art_draw(whole, w, picture_blocks, w, h);
    pg_read_logo(item, &pg_of_tile);
    if (pg_of_tile.lh) {
        struct pg_tones tones;
        pg_tones_of(&tones, whole, w, h);
        /* Only a tile uses the screenshot. The cover has already given
         * us its colors, so reuse those pixels for the same tile. */
        pg_of_tile.snap = whole;
        if (!pg_store_read(item, ".snap", whole, &pg_of_tile.sw, &pg_of_tile.sh)) pg_of_tile.sh = 0U;
        pg_banner_make(to, &pg_of_tile, pg_strongest(&tones));
    } else {
        pg_cover_make(to, whole, w, h, pg_spine(item));
    }
    to->has = 1U;
}

/* The cover into the compartment's inside (sc.card holds its corners). */
static int pg_picture(u32 item, struct pg_rect in) {
    const struct pg_cover *c = item < ITEM_MEDIA && pg_covers_shown() ? pg_cover_of(item) : 0;
    if (!c || !c->has) return 0;
    int left = (PG_COVER_W - in.w) / 2, top = (PG_COVER_H - in.h) / 2;
    for (int y = in.y; y < in.y + in.h; y++) {
        int from, to;
        sc_span(y, &from, &to);
        const u32 *line = c->pixel + (top + y - in.y) * PG_COVER_W + left - in.x;
        for (int x = from; x < to; x++) pg_back[y * PW + x] = line[x];
    }
    return 1;
}

/* A buffer of straight 0xAARRGGBB over the screen, clipped to it. */
static void pg_blit(const u32 *from, int w, int h, int left, int top) {
    for (int y = 0; y < h; y++) {
        if (top + y < 0 || top + y >= PH) continue;
        for (int x = 0; x < w; x++) {
            u32 p = from[y * w + x], a = p >> 24;
            if (a && left + x >= 0 && left + x < PW)
                sc_put(left + x, top + y, p & 0xffffffU, a + (a >> 7));
        }
    }
}

/* The shape of a compartment, its sides bowing out: for each row how far in
 * the inside starts, taken once from the map of distances. */
static u8 pg_inset_tile[PG_TILE_H], pg_inset_lift[PG_LIFT_H];

static const u8 *pg_insets(int lifted) {
    int w = lifted ? PG_LIFT_W : PG_TILE_W, h = lifted ? PG_LIFT_H : PG_TILE_H;
    const u8 *map = lifted ? pg_shape_lift : pg_shape_tile;
    u8 *inset = lifted ? pg_inset_lift : pg_inset_tile;
    if (!inset[h / 2])
        for (int y = 0; y < h; y++) {
            const u8 *row = map + (y + PG_SHAPE_MARGIN) * (w + 2 * PG_SHAPE_MARGIN) +
                            PG_SHAPE_MARGIN;
            int x = 0;
            while (x < w / 2 && row[x] >= 128 - 20) x++;
            inset[y] = (u8)x;
        }
    return inset;
}

/* The outline round a compartment: one grey stroke; on the chosen one a white
 * stroke, a blue one outside it and its light. */
static void pg_outline(struct pg_rect at, int lifted, u32 grey) {
    int w = at.w + 2 * PG_SHAPE_MARGIN, h = at.h + 2 * PG_SHAPE_MARGIN;
    const u8 *map = lifted ? pg_shape_lift : pg_shape_tile;
    for (int y = 0; y < h; y++) {
        int sy = at.y - PG_SHAPE_MARGIN + y;
        if (sy < 0 || sy >= PH) continue;
        for (int x = 0; x < w; x++) {
            int sx = at.x - PG_SHAPE_MARGIN + x, d = map[y * w + x] - 128; /* 16ths */
            if (sx < 0 || sx >= PW || d < -68) continue;
            if (!lifted && grey != 0xbababcU && d < -32 && d > -64)
                sc_put(sx, sy, 0xffffffU, (u32)(16 - (d + 48 < 0 ? -d - 48 : d + 48)) * 5U);
            int in = d + 44, out = 8 - d;
            in = in < 0 ? 0 : in > 16 ? 16 : in;
            out = out < 0 ? 0 : out > 16 ? 16 : out;
            u32 band = (u32)(in * out);
            /* The light stays inside the gap to the neighbours. */
            if (lifted && d >= -12 && !pg_again) { /* under the white, too: no steps */
                if (d < 48) sc_put(sx, sy, PG_RING, d < 32 ? 256U : (u32)(48 - d) * 16U);
                if (d >= 40 && d < 80) sc_put(sx, sy, PG_RING, (u32)(80 - d) * 3U);
            }
            if (band) sc_put(sx, sy, lifted ? 0xffffffU : grey, band);
        }
    }
}

/* Faint lines across a picture, as on a screen. */
static void pg_ruled(struct pg_rect at) {
    for (int y = at.y; y < at.y + at.h; y += 3) {
        int from, to;
        sc_span(y, &from, &to);
        for (int x = from; x < to; x++) sc_put(x, y, 0x203040U, 3U);
    }
}

/* A compartment whose picture is still on its way: its name on white. */
static void pg_wordmark(struct pg_rect at, const char *name) {
    for (int row = at.y; row < at.y + at.h; row++) {
        int from, to;
        sc_span(row, &from, &to);
        for (int x = from; x < to; x++) sc_put(x, row, 0xf8fafcU, 256U);
    }
    if (pg_width(&pg_mid, name) > at.w - 14)
        (void)pg_two_lines(&pg_mid, at.x + at.w / 2, at.y + at.h / 2, 24, name, PG_INK, at.w - 14);
    else
        pg_middle(&pg_mid, at.x + at.w / 2, at.y + at.h / 2, name, PG_INK, at.w - 14);
}

/* What is inside a compartment: a game's cover, or the part's picture and its
 * name; a setting has its value on white. t runs on the chosen one. */
static void pg_face(struct pg_rect at, u32 item, u32 t, int muted, int chosen) {
    u32 seed, scene = pg_scene_of(item, &seed);
    const char *name = item_name(item), *value = pg_value(item, &name);
    const char *shown;
    char title[96];
    int cx = at.x + at.w / 2;
    sc.card = at, sc.radius = 0, sc.inset = pg_insets(chosen);
    int covered = pg_picture(item, at);
    if (value) {
        /* A setting: its value is its picture, large on white glass. */
        for (int row = at.y; row < at.y + at.h; row++) {
            int from, to;
            u32 down = (u32)(row - at.y) * 256U / (u32)at.h;
            u32 tone = down < 150U ? 0xffffffU : pg_mix(0xe3edf5U, 0xfafcfeU, (down - 150U) * 256U / 106U);
            sc_span(row, &from, &to);
            for (int x = from; x < to; x++) sc_put(x, row, tone, 256U);
        }
        pg_middle(&pg_small, cx, at.y + 21, pg_case(name, title, sizeof(title), 0), PG_FAINT,
                  at.w - 14);
        shown = pg_case(value, title, sizeof(title), 0);
        pg_middle(pg_width(&pg_big, shown) > at.w - 20 ? &pg_mid : &pg_big, cx, at.y + 55, shown,
                  0x1f9fe0U, at.w - 16);
    } else if (!covered && !sc_ready(scene)) {
        pg_wordmark(at, pg_item_title(item, title, sizeof(title)));
    } else if (!covered) {
        const struct pg_scene_art *art = &pg_art[scene];
        const struct pg_font *font;
        sc_draw(scene, t);
        shown = pg_item_title(item, title, sizeof(title));
        /* A long name takes the smaller letters, and two lines. */
        int home = scene < PG_HOME_ART;
        font = home && pg_width(&pg_mid, shown) <= at.w - 22 ? &pg_mid : &pg_name_font;
        int lines = pg_width(font, shown) > at.w - 22;
        if (lines) font = &pg_small;
        lines = lines && pg_width(font, shown) > at.w - 12;
        int y = art->above ? at.y + (lines ? 24 : 21) : at.y + at.h - (lines ? 20 : 14);
        int under = art->above && art->tone == 0xffffffU; /* dark under white letters only */
        if (home && (lines || pg_width(font, shown) > 94)) {
            /* The same pictures serve media and longer translated names. */
            pg_round((struct pg_rect){at.x + 7, at.y + 7, at.w - 14, lines ? 36 : 27},
                     10, 0xffffffU, 0xf4fbffU, 241U);
            if (lines) (void)pg_two_lines(font, cx, at.y + 24, 15, shown, PG_INK, at.w - 20);
            else pg_middle(font, cx, at.y + 20, shown, PG_INK, at.w - 20);
        } else {
            if (home) {
                static const signed char offset[PG_HOME_ART] = {-30, 24, 0, -23, -9, 22, -23, 0, -32};
                int shift = offset[scene], room = (at.w - 24 - pg_width(font, shown)) / 2;
                if (room > 0) cx += shift < -room ? -room : shift > room ? room : shift;
                static const u8 height[PG_HOME_ART] = {24, 23, 20, 19, 23, 25, 20, 20, 26};
                y = at.y + height[scene];
            }
            u32 shadow = home ? 0x0a7cb5U : 0x394663U;
            if (lines) {
                if (under) (void)pg_two_lines(font, cx + 1, y + 1, 15, shown, shadow, at.w - 12);
                (void)pg_two_lines(font, cx, y, 15, shown, art->tone, at.w - 12);
            } else {
                if (under) pg_middle(font, cx + 1, y + 1, shown, shadow, at.w - 12);
                pg_middle(font, cx, y, shown, art->tone, at.w - 12);
            }
        }
    }
    pg_ruled(at);
    if (chosen && t) sc_gloss(t);
    if (muted) {
        for (int row = at.y; row < at.y + at.h; row++) {
            int from, to;
            sc_span(row, &from, &to);
            for (int x = from; x < to; x++) sc_put(x, row, 0xd9dbdfU, 190U);
        }
    }
    sc.inset = 0;
}

/* A place nothing is in: flat grey, ruled across. */
static void pg_empty(struct pg_rect at) {
    sc.card = at, sc.radius = 0, sc.inset = pg_insets(0);
    for (int y = at.y; y < at.y + at.h; y++) {
        int from, to;
        int dy = (y - at.y) * 2 - at.h;
        sc_span(y, &from, &to);
        for (int x = from; x < to; x++) {
            /* Static, lighter in the middle. */
            int dx = (x - at.x) * 2 - at.w;
            u32 lit = 256U - (u32)(dx * dx * 128 / (at.w * at.w) + dy * dy * 128 / (at.h * at.h));
            u32 grain = (u32)((x - at.x + (y - at.y) * 3) / 5) * 0x9e3779b1U ^ (u32)(y - at.y) * 0x85ebca6bU;
            grain = (grain ^ grain >> 15) * 0x2c1b3c6dU >> 29; /* 0 to 7 */
            u32 tone = pg_mix(pg_mix(0xdbdbddU, 0xe6e6e7U, (u32)(y - at.y) * 256U / (u32)at.h), 0xeaeaecU,
                              lit / 3U) - (grain >> 1) * 0x010101U;
            if ((y - at.y) % 3 == 0) tone -= 0x040404U;
            sc_put(x, y, tone, 256U);
        }
    }
    sc.inset = 0;
    pg_outline(at, 0, 0xbababcU);
}

/* One compartment, at a place: its own, or one a page to the side. */
static void pg_tile_at(struct pg_rect at, u32 row, u32 lift) {
    u32 item = item_on_row(row);
    if (row >= current_count() || !item_name(item)) {
        pg_empty(at);
        return;
    }
    if (lift) at.x -= 4, at.y -= 3, at.w = PG_LIFT_W, at.h = PG_LIFT_H;
    pg_face(at, item, lift ? pg_scene_t : 0U, view == VIEW_MENU && row_is_muted(row), lift != 0U);
    pg_outline(at, lift != 0U, 0xbfbfc1U);
    if (view != VIEW_FAVORITES && is_item_favorite(item)) {
        pg_icon(at.x + at.w - 16, at.y + at.h - 14, PI_STAR, 22, 0U, 90U);
        pg_icon(at.x + at.w - 16, at.y + at.h - 15, PI_STAR, 20, 0xffe066U, 256U);
    }
}

/* Whether the wall's chosen compartment is raised: not while the hand is on a
 * corner button. */
static void pg_tile(u32 row) {
    pg_tile_at(pg_cell(row), row, row == selection && !pg_dock ? 256U : 0U);
}

static void pg_dot(int x, int y, int w, int h, u32 tone) { pg_round((struct pg_rect){x, y, w, h}, 0, tone, tone, 256U); }
/* A button's name in a pill, and what it does. Returns the left edge. */
static int pg_hint(int right, const char *button, const char *word) {
    char title[48];
    const char *name = pg_case(word, title, sizeof(title), 1);
    int width = pg_width(&pg_small, name), pill = pg_width(&pg_small, button) + 14;
    if (pill < 22) pill = 22;
    right -= width;
    (void)pg_text(&pg_small, right, 462, name, PG_INK, width + 4);
    right -= pill + 5;
    pg_round((struct pg_rect){right, 452, pill, 20}, 10, bird_key_fill(button, PG_GREY),
             bird_key_fill(button, PG_GREY), 256U);
    pg_middle(&pg_small, right + pill / 2, 462, bird_key_mark(button), bird_key_ink(button, 0xffffffU), pill);
    bird_key_over(button, right + pill / 2, 462, 18, bird_key_ink(button, 0xffffffU), pg_dot);
    return right - 14;
}

/* A side of a compartment or a page nobody is on. */
static void pg_paper_rows(int x, int y, int w, int h) {
    int x1 = x + w > PW ? PW : x + w, y1 = y + h > PH ? PH : y + h;
    if (x < 0) x = 0;
    for (int row = y < 0 ? 0 : y; row < y1; row++) {
        u32 tone = row % 4 == 3 ? PG_STRIPE : row % 4 == 2 ? pg_mix(PG_PAPER, PG_STRIPE, 100U) : PG_PAPER;
        u32 *out = pg_back + (u32)row * PW;
        for (int column = x; column < x1; column++) out[column] = tone;
    }
}

/* The bar across the foot: grey, high at the sides and dipping under the
 * clock, shaded just under the blue line along its top. */
static void pg_bar(void) {
    for (int y = 340; y < PH; y++) {
        u32 *out = pg_back + (u32)y * PW;
        for (int x = 0; x < PW; x++) {
            int half = pg_curve_half[x], d = y * 16 + 8 - pg_curve[x]; /* 16ths below */
            if (d < -half - 8) continue;
            if (d > 0) {
                int deep = d >> 4;
                u32 tone = deep < 22 ? pg_mix(0xb2b3b9U, 0xd2d4daU, (u32)deep * 256U / 22U)
                           : pg_mix(0xd2d4daU, 0xd0d2d9U, y > 376 ? (u32)(y - 376) * 256U / (PH - 376) : 0U);
                out[x] = d >= 8 ? tone : pg_mix(out[x], tone, (u32)(d + 8) * 16U);
            }
            int line = half + 8 - (d < 0 ? -d : d);
            if (line > 0) out[x] = pg_mix(out[x], PG_RING, line >= 16 ? 256U : (u32)line * 16U);
        }
    }
}

/* ---- the corner buttons ---- */

static const struct { short x, y, r; u16 node; } pg_docks[3] = {
    {78, 405, 36, MENU_NODE_MANAGE},  /* settings */
    {174, 425, 18, MENU_NODE_PLAY},   /* the card: what is on it to play */
    {642, 405, 36, MENU_NODE_RECENT}, /* what was last used */
};

/* The Home row a button stands for, or ITEM_NONE: it is not there to press. */
static u32 pg_dock_row(u32 dock) {
    if (view != VIEW_MENU || menu_page || !dock) return ITEM_NONE;
    for (u32 row = 0U; row < menu_row_count; row++)
        if (menu_row[row] == pg_docks[dock - 1U].node && !row_is_muted(row)) return row;
    return ITEM_NONE;
}

static void pg_disc(int x, int y, int r, u32 top, u32 bottom, u32 alpha) {
    pg_round((struct pg_rect){x - r, y - r, 2 * r, 2 * r}, r, top, bottom, alpha);
}

static u32 pg_button_art[3][PB_BUTTON_W * PB_BUTTON_H];
static u32 pg_card_art[PB_CARD_W * PB_CARD_H];
static u32 pg_arrow_art[2][PB_ARROW_W * PB_ARROW_H];
static u8 pg_pieces_kept;

static void pg_keep_pieces(void) {
    if (pg_pieces_kept) return;
    for (u32 i = 0U; i < 3U; i++)
        pg_unpack(pg_pieces[PB_GEAR + i], pg_button_art[i], PB_BUTTON_W * PB_BUTTON_H);
    pg_unpack(pg_pieces[PB_CARD], pg_card_art, PB_CARD_W * PB_CARD_H);
    for (u32 i = 0U; i < 2U; i++)
        pg_unpack(pg_pieces[PB_LEFT + i], pg_arrow_art[i], PB_ARROW_W * PB_ARROW_H);
    pg_pieces_kept = 1U;
}

/* A round glass button, with a blue glow when the hand is on it. */
static void pg_button(int x, int y, u32 piece, int lit) {
    pg_keep_pieces();
    if (lit) pg_disc(x, y, 46, PG_RING, PG_RING, 120U);
    pg_blit(pg_button_art[piece], PB_BUTTON_W, PB_BUTTON_H, x - PB_BUTTON_W / 2,
            y - PB_BUTTON_H / 2);
    if (lit) pg_disc(x, y, 35, PG_RING, PG_RING, 40U);
}

static void pg_buttons(void) {
    int home = view == VIEW_MENU && !menu_page;
    pg_keep_pieces();
    if (!pg_open && !pg_panel())
        for (int side = 0; side < 2; side++) {
            int x = side ? PW - 134 : -42;
            pg_smooth((struct pg_rect){x + 2, 360, 176, 94}, 47, 0xa9aab0U, 0xf2f3f5U, 256U);
            pg_smooth((struct pg_rect){x, 358, 176, 94}, 47, 0xc0c1c7U, 0xd8d9ddU, 256U);
            pg_smooth((struct pg_rect){x + 1, 359, 174, 92}, 46, 0xe6e7eaU, 0xcfd0d5U, 256U);
            pg_smooth((struct pg_rect){x + 4, 362, 168, 86}, 43, 0xaeafb6U, 0xe4e5e8U, 256U);
            pg_smooth((struct pg_rect){x + 2, 360, 172, 90}, 45, 0xbfc1c9U, 0xe3e4e8U, 256U);
        }
    if (home) {
        if (pg_dock_row(1U) != ITEM_NONE)
            pg_button(pg_docks[0].x, pg_docks[0].y, PB_GEAR, pg_dock == 1U);
        if (pg_dock_row(2U) != ITEM_NONE) {
            if (pg_dock == 2U)
                pg_round((struct pg_rect){pg_docks[1].x - 19, pg_docks[1].y - 23, 38, 46}, 12,
                         PG_RING, PG_RING, 130U);
            pg_blit(pg_card_art, PB_CARD_W, PB_CARD_H, pg_docks[1].x - PB_CARD_W / 2,
                    pg_docks[1].y - PB_CARD_H / 2);
        }
        if (pg_dock_row(3U) != ITEM_NONE)
            pg_button(pg_docks[2].x, pg_docks[2].y, PB_CLOCK, pg_dock == 3U);
    } else if (!pg_open && !pg_panel()) {
        /* Inside a folder the left button goes back. */
        pg_button(pg_docks[0].x, pg_docks[0].y, PB_BACK, 0);
        /* A miniature of this page, with the position in the whole list. */
        u32 count = current_count();
        for (u32 i = 0U; i < PG_CELLS; i++) {
            int x = 615 + (int)(i % PG_COLS) * 15, y = 379 + (int)(i / PG_COLS) * 11;
            u32 tone = selection / PG_CELLS * PG_CELLS + i >= count ? 0xadb0b6U
                       : i == selection % PG_CELLS ? 0x20ace3U : 0xf7f8fbU;
            pg_round((struct pg_rect){x, y, 12, 8}, 2, tone, tone, 256U);
        }
        char number[32];
        u32 at = append_number(number, 0U, count ? selection + 1U : 0U);
        number[at++] = '/';
        at = append_number(number, at, count);
        number[at] = 0;
        pg_middle(&pg_small, 643, 425, number, 0x666970U, 112);
    }
}

/* ---- the clock ---- */

static void pg_time_line(struct pg_date now, int y) {
    u32 hour = now.hour;
    if (pg_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    int digits = hour > 9U ? 4 : 3, step = PG_DIGIT_W + 5;
    int width = digits * step + 12 + (pg_clock.twelve ? 30 : 0), x = 360 - width / 2;
    u32 figure[4] = {hour / 10U, hour % 10U, now.minute / 10U, now.minute % 10U};
    for (u32 i = hour > 9U ? 0U : 1U; i < 4U; i++) {
        if (i == 2U) {
            pg_round((struct pg_rect){x + 2, y + 9, 5, 5}, 1, 0x98989cU, 0x98989cU, 256U);
            pg_round((struct pg_rect){x + 2, y + 23, 5, 5}, 1, 0x98989cU, 0x98989cU, 256U);
            x += 12;
        }
        pg_mask(x, y, pg_digits + figure[i] * (PG_DIGIT_W * PG_DIGIT_H), PG_DIGIT_W, PG_DIGIT_H,
                PG_DIGIT_W, PG_DIGIT_H, 0x98989cU, 256U);
        x += step;
    }
    if (pg_clock.twelve)
        (void)pg_text(&pg_small, x + 2, y + 27, now.hour >= 12U ? "PM" : "AM", 0x98989cU, 30);
}

/* The centered date uses only its own immutable glyph context. */
static void pg_date_line(struct pg_date now) {
    static const char day[7][4] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"};
    const struct bird_date_locale *locale = bird_date_selected();
    char text[64];
    u32 length = 0U;
    if (locale && (length = bird_date_local(locale, text, now.year, now.month, now.day, now.weekday,
                                            BIRD_DATE_NUMERIC | BIRD_DATE_WEEKDAY))) {
        struct bird_date_glyph_context saved = bird_date_enter(locale);
        if (locale->glyphs) {
            int scale = !locale->wide && length * 12U <= 180U ? 2 : 1;
            volatile u8 *display = fb;
            fb = (volatile u8 *)pg_back;
            draw_text(360 - (int)(length * 3U) * scale, PG_DATE_Y - 7 * scale / 2, text, scale,
                      PG_GREY);
            fb = display;
        } else { /* a long language's date: smaller, never cut */
            pg_middle(pg_width(&pg_big, text) <= 180 ? &pg_big : &pg_mid, 360, PG_DATE_Y, text,
                      0x7a7a7cU, 180);
        }
        bird_date_leave(saved);
        return;
    }
    for (u32 i = 0U; i < 3U; i++) text[length++] = day[now.weekday][i];
    text[length++] = ' ';
    length = append_number(text, length, now.month);
    text[length++] = '/';
    length = append_number(text, length, now.day);
    text[length] = 0;
    pg_middle(&pg_big, 360, PG_DATE_Y, text, 0x7a7a7cU, 180);
}

BAR_PUT(pigeonholes_mark_put, pg_round((struct pg_rect){x, y, 1, 1}, 0, colour, colour, share))

static void pg_status(void) {
    char text[24];
    u32 length;
    int x = 696;
    /* Only when it matters: the wall itself has nothing up here. */
    if (battery_percent >= 0 && battery_percent <= 100 &&
        (charging_state == 1 || battery_percent <= 20)) {
        u32 tone = charging_state == 1 ? 0x3c9a4cU : PG_FAINT;
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            x -= pg_width(&pg_small, text);
            (void)pg_text(&pg_small, x, 18, text, tone, 60);
            x -= 8;
        }
        if (bar_battery_icon()) {
            x -= 28;
            pg_round((struct pg_rect){x, 11, 28, 14}, 4, tone, tone, 256U);
            pg_round((struct pg_rect){x + 2, 13, 24, 10}, 2, PG_PAPER, PG_PAPER, 256U);
            pg_round((struct pg_rect){x + 28, 15, 3, 6}, 1, tone, tone, 256U);
            pg_round((struct pg_rect){x + 4, 15, battery_percent * 20 / 100, 6}, 1, tone, tone, 256U);
            x -= 8;
        }
    }
    (void)draw_bar_smooth(pigeonholes_mark_put, x, 9, PG_FAINT, BAR_BOLD);
}

/* The bar, the time in its dip, the date and the buttons. */
static void pg_foot(void) {
    long utc = pg_seconds();
    struct pg_date now = pg_date_of(utc + pg_offset(utc));
    pg_bar();
    if (bar_clock()) pg_time_line(now, 352), pg_date_line(now);
    pg_minute = now.minute;
    pg_buttons();
}

static void pg_paper(void) { pg_paper_rows(0, 0, PW, PH); }

/* Only what a button does that the screen does not show by itself. */
static void pg_footer_hints(void) {
    int x = 600;
    if (pg_open) return; /* its two buttons say it */
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = pg_hint(x, "B", menu_word[WORD_KEEP]);
        (void)pg_hint(x, "A", menu_word[WORD_REPLACE]);
        return;
    }
    if (pg_panel()) {
        const char *action = selected_action();
        if (action) x = pg_hint(696, "A", action);
        (void)pg_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                        selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        return;
    }
}

/* What is queued for when the card is ready. */
static void pg_queued(int y) {
    char title[48], line[160];
    u32 length = 0U;
    const char *head, *name;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) return;
    head = pg_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                 ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title), 0);
    name = pending_launch_name(&pending_launch);
    while (*head && length < 40U) line[length++] = *head++;
    line[length++] = ' ';
    while (name && *name && length < sizeof(line) - 1U) line[length++] = *name++;
    line[length] = 0;
    pg_round((struct pg_rect){130, y - 13, 460, 26}, 13, PG_RING, PG_RING, 256U);
    pg_middle(&pg_small, 360, y, line, 0xffffffU, 440);
}

/* The wall: the page the selection is on, and the edge of the pages beside. */
static void pg_wall(void) {
    u32 count = current_count(), first = selection / PG_CELLS * PG_CELLS;
    u32 pages = count ? (count - 1U) / PG_CELLS + 1U : 1U, page = selection / PG_CELLS;
    pg_wall_on = 1;
    pg_pages = pages;
    pg_status();
    if (!count) {
        pg_middle(&pg_mid, 360, 184, view == VIEW_MENU ? "" : menu_word[WORD_LOADING], PG_FAINT,
                  600);
        return;
    }
    /* The column of the page before and of the page after. */
    for (u32 row = 0U; row < PG_ROWS; row++) {
        u32 before = (page + pages - 1U) % pages * PG_CELLS + row * PG_COLS + PG_COLS - 1U;
        u32 after = (page + 1U) % pages * PG_CELLS + row * PG_COLS;
        struct pg_rect left = pg_cell(row * PG_COLS), right = pg_cell(row * PG_COLS);
        left.x -= PG_STEP, right.x += PG_PAGE;
        if (page) pg_tile_at(left, before, 0U);
        if (page + 1U < pages) pg_tile_at(right, after, 0U);
        else if (pages > 1U) pg_empty(right);
    }
    for (u32 i = first; i < first + PG_CELLS; i++)
        if (i != selection) pg_tile(i);
    pg_tile(selection); /* last, so it lies over its neighbours */
}

/* One compartment filling the screen, with its two buttons below. */
static const struct pg_rect pg_stage = {0, 0, PW, 358};
static int pg_beside(void);

static struct pg_rect pg_pill(int start) {
    struct pg_rect at = {start ? 374 : 66, 372, 280, 72};
    return at;
}

/* The dark round the opened channel: two bowed edges each way, joined by one
 * soft corner, smooth, over rows y0 to y1. */
#define PG_SURROUND 46
static void pg_surround(int y0, int y1) {
    for (int y = y0; y < y1; y++) {
        u32 *out = pg_back + (u32)y * PW;
        int side = pg_frame_side[y], from_end = y < PH / 2 ? y : PH - 1 - y;
        for (int x = 0; x < PW; x++) {
            int from_side = x < PW / 2 ? x : PW - 1 - x;
            /* how far inside each edge, in 16ths */
            int across = from_side * 16 + 8 - side, down = from_end * 16 + 8 - pg_frame_end[x];
            int inside;
            if (across >= PG_SURROUND * 16 && down >= 16) {
                x = x < PW / 2 ? PW - 1 - x : PW;
                continue;
            }
            if (across < PG_SURROUND * 16 && down < PG_SURROUND * 16) {
                int a = PG_SURROUND * 16 - across, b = PG_SURROUND * 16 - down;
                inside = PG_SURROUND * 16 - (int)pg_root((u32)(a * a + b * b));
            } else {
                inside = across < down ? across : down;
            }
            inside += 8;
            if (inside < 16) out[x] = pg_mix(out[x], 0U, inside <= 0 ? 256U : (u32)(16 - inside) * 16U);
        }
    }
}

static void pg_pills(void) {
    const char *action = selected_action();
    int confirm = pending_replacement == PENDING_REPLACEMENT_CONFIRM;
    pg_round((struct pg_rect){0, pg_stage.h, PW, PH - pg_stage.h}, 0, 0xd9d9d6U, 0xd0d0cdU, 256U);
    pg_round((struct pg_rect){0, pg_stage.h, PW, 2}, 0, 0xbdbebaU, 0xbdbebaU, 256U);
    pg_round((struct pg_rect){0, pg_stage.h + 2, PW, 2}, 0, 0xf4f4f2U, 0xf4f4f2U, 256U);
    for (int start = 0; start < 2; start++) {
        struct pg_rect at = pg_pill(start);
        int lit = start == (selected_kind() == MENU_KIND_SETTING ? 1 : pg_start);
        char word[48];
        const char *label = start ? confirm ? menu_word[WORD_REPLACE] : action
                                  : menu_word[confirm ? WORD_KEEP : WORD_BACK];
        if (!label) continue;
        for (int ring = lit ? 8 : 4; ring > 0; ring -= 2)
            pg_smooth((struct pg_rect){at.x - ring, at.y - ring, at.w + 2 * ring, at.h + 2 * ring},
                     at.h / 2 + ring, 0x7fd4f4U, 0x7fd4f4U, lit ? 60U : 30U);
        pg_smooth(at, at.h / 2, lit ? PG_RING : 0x9ad8f0U, lit ? PG_RING : 0x9ad8f0U, 256U);
        pg_smooth((struct pg_rect){at.x + 3, at.y + 3, at.w - 6, at.h - 6}, at.h / 2 - 3, 0xffffffU,
                 0xd3d9dfU, 256U);
        pg_smooth((struct pg_rect){at.x + 13, at.y + 6, at.w - 26, 28}, 14,
                  0xffffffU, 0xffffffU, 105U);
        pg_middle(pg_pill_now(), at.x + at.w / 2, at.y + at.h / 2,
                  pg_case(label, word, sizeof(word), 0), 0x444449U, at.w - 40);
    }
    pg_surround(pg_stage.h, PH);
}

/* A game's details are independent of whether it has a picture. */
static void pg_facts(u32 item, int box, char *line, u32 size) {
    char title[96];
    struct look_lines told = {0};
    int known = look_lines(&told, in_small);
    u32 length = 0U;
    const char *part = box ? pg_item_title(item, title, sizeof(title)) : "";
    while (*part && length < size - 1U) line[length++] = *part++;
    for (int n = 0; known && n < 2; n++) {
        part = n ? told.what : told.who;
        if (!*part) continue;
        for (const char *gap = length ? "  \302\267  " : ""; *gap && length < size - 1U; gap++)
            line[length++] = *gap;
        while (*part && length < size - 1U) line[length++] = *part++;
    }
    line[length] = 0;
}

/* A game's channel, one picture edge to edge: the box's own picture, its name
 * and all, tall in the middle, the same picture very soft behind it and to
 * both sides, and a line of small print along the foot. */
#define PG_SOFT_W 26
#define PG_SOFT_H 14
static void pg_poster(u32 item) {
    static u32 soft[PG_SOFT_H][PG_SOFT_W];
    u32 spine = pg_spine(item);
    u32 x0 = pg_large.w * (spine ? spine : 25U) / 1000U;
    u32 crop = pg_large.w - x0 - pg_large.w * 15U / 1000U;
    u32 high = (u32)pg_stage.h, tall = high * 9U / 8U; /* the box's foot, its small print, is cut */
    u32 wide = crop * tall / pg_large.h;
    if (wide > 560U) wide = 560U;
    u32 left = (PW - wide) / 2U;
    const struct pg_pieces_of *of = &pg_of_large;
    /* The soft picture: each of its points the mean of a patch. */
    for (u32 j = 0U; !of->lh && j < PG_SOFT_H; j++)
        for (u32 i = 0U; i < PG_SOFT_W; i++) {
            u32 r = 0U, g = 0U, b = 0U;
            for (u32 k = 0U; k < 36U; k++) {
                u32 u = x0 * 256U + (i * 6U + k % 6U) * crop * 256U / (PG_SOFT_W * 6U);
                u32 v = (j * 6U + k / 6U) * pg_large.h * 256U / (PG_SOFT_H * 6U);
                u32 p = pg_between(pg_large.pixel, pg_large.w, pg_large.h, u, v);
                r += p >> 16 & 255U, g += p >> 8 & 255U, b += p & 255U;
            }
            soft[j][i] = r / 36U << 16 | g / 36U << 8 | b / 36U;
        }
    if (of->lh) { /* a banner of its own: ground, logo */
        static struct pg_tones tones;
        pg_tones_of(&tones, pg_large.pixel, pg_large.w, pg_large.h);
        u32 tone = pg_vivid(pg_strongest(&tones));
        /* A wash of the cover's colors behind the mark. Keep the facts on
         * their own strip, clear of any small print from the picture. */
        for (u32 y = 0U; y < high - 58U; y++) {
            u32 fade = y < 180U ? y : 180U + (y - 180U) / 2U;
            for (u32 x = 0U; x < PW; x++) {
                u32 p = pg_tone_at(&tones, x, y, PW, high);
                pg_back[y * PW + x] = pg_mix(pg_mix(tone, p, 166U), 0xffffffU, 158U + fade / 3U);
            }
        }
        pg_logo_over(pg_back, PW, high, of, 360, 155, 400U, 176U, 3);
        pg_dot(0, (int)high - 58, PW, 4, tone);
        pg_dot(0, (int)high - 54, PW, 3, 0xffffffU);
        pg_dot(0, (int)high - 51, PW, 2, pg_mix(tone, 0xffffffU, 84U));
        pg_round((struct pg_rect){0, (int)high - 49, PW, 49}, 0, 0xffffffU, 0xf1f2f4U, 256U);
    }
    for (u32 y = 0U; !of->lh && y < high; y++) {
        u32 *out = pg_back + y * PW;
        u32 v = y * (PG_SOFT_H - 1U) * 256U / high, j = v >> 8, fv = v & 255U;
        for (u32 x = 0U; x < PW; x++) {
            u32 u = x * (PG_SOFT_W - 1U) * 256U / PW, i = u >> 8, fu = u & 255U;
            u32 tone = pg_mix(pg_mix(soft[j][i], soft[j][i + 1U], fu),
                              pg_mix(soft[j + 1U][i], soft[j + 1U][i + 1U], fu), fv);
            tone = pg_mix(tone, 0xffffffU, 50U);
            if (x - left < wide) {
                u32 p = pg_between(pg_large.pixel, pg_large.w, pg_large.h,
                                   x0 * 256U + (x - left) * crop * 256U / wide,
                                   y * pg_large.h * 256U / tall);
                u32 from_edge = x - left < left + wide - 1U - x ? x - left : left + wide - 1U - x;
                tone = from_edge < 48U ? pg_mix(tone, p, from_edge * 256U / 48U) : p;
            }
            if (y > high - 70U) tone = pg_mix(tone, 0x101828U, (y - (high - 70U)) * 170U / 70U);
            out[x] = tone;
        }
    }
    char line[256];
    pg_facts(item, !of->lh, line, sizeof(line));
    if (of->lh) {
        pg_middle(&pg_mid, 360, (int)high - 25, line, 0x454951U, 640);
    } else {
        pg_middle(&pg_small, 361, (int)high - 21, line, 0x101828U, 640);
        pg_middle(&pg_small, 360, (int)high - 22, line, 0xffffffU, 640);
    }
}

static void pg_opened(void) {
    u32 item = item_on_row(selection), seed, scene;
    const char *name = item_name(item), *value, *note;
    char title[96];
    struct pg_rect in = pg_stage;
    if (!name) return;
    scene = pg_scene_of(item, &seed);
    value = pg_value(item, &name);
    note = selected_note();
    int covered = item < ITEM_MEDIA && pg_covers_shown() && pg_large.item == item + 1U && pg_large.w;
    int game = item < ITEM_NODE;
    sc.card = in, sc.radius = 0;
    if (covered) {
        pg_poster(item);
    } else if (!sc_ready(scene)) {
        pg_wordmark(in, pg_item_title(item, title, sizeof(title)));
    } else {
        sc_stage(scene, pg_scene_t, 360, value ? 92 : pg_art[scene].above ? 216 : 150);
        sc.card = in, sc.radius = 0;
        pg_ruled(in);
    }
    if (value) {
        sc.card = (struct pg_rect){90, 186, 540, 166}, sc.radius = 22;
        for (int row = 186; row < 352; row++) {
            int from, to;
            sc_span(row, &from, &to);
            for (int x = from; x < to; x++) sc_put(x, row, 0xffffffU, 244U);
        }
        sc.card = in, sc.radius = 0;
        pg_middle(&pg_mid, 360, 216, pg_case(name, title, sizeof(title), 0), PG_FAINT, 500);
        pg_middle(pg_huge_now(), 360, 266, pg_case(value, title, sizeof(title), 0), 0x2b2d33U, 440);
        if (selected_kind() == MENU_KIND_SETTING) {
            (void)pg_text(pg_huge_now(), 112, 266, "<", PG_RING, 40);
            (void)pg_text(pg_huge_now(), 584, 266, ">", PG_RING, 40);
        }
        if (note) pg_middle(&pg_small, 360, 322, pg_case(note, title, sizeof(title), 1), PG_FAINT, 500);
    } else if (!covered && sc_ready(scene)) {
        const struct pg_scene_art *art = &pg_art[scene];
        const char *shown = game ? pg_item_title(item, title, sizeof(title))
                                 : pg_case(name, title, sizeof(title), 0);
        int y = art->above ? 70 : 318;
        if (art->above && art->tone == 0xffffffU) pg_middle(pg_huge_now(), 361, y + 2, shown, 0x394663U, 600);
        pg_middle(pg_huge_now(), 360, y, shown, art->tone, 600);
    }
    if (!value && !covered && item < ITEM_MEDIA) {
        char line[256];
        pg_facts(item, 0, line, sizeof(line));
        if (*line) {
            int y = sc_ready(scene) && !pg_art[scene].above ? 48 : 326;
            pg_round((struct pg_rect){52, y - 20, 616, 40}, 18, 0xffffffU, 0xf5fbffU, 238U);
            pg_middle(&pg_mid, 360, y, line, 0x454951U, 590);
        }
    }
    pg_surround(0, in.h);
}

/* Whether L1 and R1 go on to the channel beside the open one. */
static int pg_beside(void) { return view != VIEW_MENU && current_count() > 1U; }

static void pg_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U, first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    pg_card((struct pg_rect){24, 16, 672, 44}, 0xffffffU, 0xffffffU, 0xc9ced4U);
    pg_icon(50, 38, PI_SEARCH, 28, PG_FAINT, 256U);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = pg_text(&pg_mid, 72, 38, text, PG_INK, 520);
        pg_round((struct pg_rect){end + 3, 27, 3, 22}, 1, PG_RING, PG_RING, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)pg_text(&pg_small, 680 - pg_width(&pg_small, text), 39, text, PG_FAINT, 80);
    } else {
        char hint[48];
        (void)pg_text(&pg_mid, 72, 38, pg_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1),
                      PG_FAINT, 600);
    }
    if (length && !search_count) {
        char words[48];
        pg_middle(&pg_mid, 360, 130, pg_case(menu_word[WORD_NO_MATCH], words, sizeof(words), 1),
                  PG_FAINT, 500);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 88 + (int)i * 36;
        u32 row = first + i;
        pg_card((struct pg_rect){24, y - 17, 672, 33}, row == selection ? PG_RING : 0xffffffU,
                row == selection ? PG_RING : 0xffffffU, row == selection ? PG_RING : 0xd3d7dcU);
        (void)pg_text(&pg_mid, 44, y, pg_item_title(item_on_row(row), title, sizeof(title)),
                      row == selection ? 0xffffffU : PG_INK, 632);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56, y = 250 + (int)search_key_row(key) * 36;
        int width = wide ? 112 : 56, lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : pg_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        pg_card((struct pg_rect){x + 3, y - 16, width - 6, 33}, lit ? PG_RING : 0xffffffU,
                lit ? PG_RING : 0xf6f7f9U, lit ? PG_RING : 0xc9ced4U);
        pg_middle(wide ? &pg_small : &pg_mid, x + width / 2, y, label, lit ? 0xffffffU : PG_INK,
                  width - 8);
    }
}

/* "Add to" and a game's emulator and power: a list on a card. */
static void pg_line(int y, int lit, const char *head, const char *text) {
    pg_card((struct pg_rect){120, y - 20, 480, 40}, lit ? PG_RING : 0xffffffU,
            lit ? PG_RING : 0xf6f7f9U, lit ? PG_RING : 0xc9ced4U);
    if (head) (void)pg_text(&pg_small, 140, y, head, lit ? 0xffffffU : PG_FAINT, 140);
    (void)pg_text(&pg_mid, head ? 290 : 140, y, text, lit ? 0xffffffU : PG_INK, head ? 296 : 440);
}

static void pg_add(void) {
    char title[96];
    u32 count = add_rows(), first = selection > 6U ? selection - 6U : 0U;
    pg_middle(&pg_mid, 360, 24, pg_item_title(add_item, title, sizeof(title)), PG_INK, 600);
    for (u32 i = first; i < count && i < first + 7U; i++) {
        int y = 68 + (int)(i - first) * 44;
        pg_line(y, i == selection, 0, pg_item_title(item_on_row(i), title, sizeof(title)));
        if (add_row_is_member(i)) pg_icon(576, y, PI_STAR, 20, 0xffe066U, 256U);
    }
}

static void pg_choose(void) {
    char title[96], value[64], head[32];
    const char *note;
    pg_middle(&pg_mid, 360, 60, pg_item_title(choices.item, title, sizeof(title)), PG_INK, 600);
    for (u32 row = 0U; row < current_count(); row++)
        pg_line(150 + (int)row * 60, row == selection,
                pg_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 0),
                pg_case(row ? choices_power_text() : choices_core_text(), value, sizeof(value), 0));
    note = choices_note();
    if (note) pg_middle(&pg_small, 360, 280, pg_case(note, title, sizeof(title), 1), PG_FAINT, 640);
}

/* The bubble with the chosen one's name, drawn aside, above its compartment. */
static void pg_name_bubble(void) {
    pg_bubble.w = 0;
    if (pg_panel() || pg_open || pg_dock || !current_count()) return;
    u32 item = item_on_row(selection);
    const char *name = item_name(item);
    char title[96];
    /* A setting's value is under the hand's feet: its tile says enough. */
    if (!name || pg_value(item, &name)) return;
    const char *shown = item >= ITEM_NODE && item < ITEM_SYSTEM ? pg_case(name, title, sizeof(title), 0)
                                                                : pg_item_title(item, title, sizeof(title));
    int width = pg_width(&pg_name_font, shown) + 34;
    if (item >= ITEM_NODE && width <= 150) return;
    if (width < 80) width = 80;
    if (width > 440) width = 440;
    struct pg_rect cell = pg_cell(selection);
    int x = cell.x + cell.w / 2 - width / 2;
    if (x < 8) x = 8;
    if (x + width > PW - 8) x = PW - 8 - width;
    pg_bubble.x = x, pg_bubble.w = width;
    pg_bubble.y = cell.y - PG_BUBBLE_H - 7; /* over it, clear of the hand */
    pg_to = pg_over, pg_to_h = PG_BUBBLE_H;
    pg_smooth((struct pg_rect){x, 0, width, PG_BUBBLE_H}, PG_BUBBLE_H / 2, 0x86cfe8U, 0x86cfe8U, 256U);
    pg_smooth((struct pg_rect){x + 2, 2, width - 4, PG_BUBBLE_H - 4}, PG_BUBBLE_H / 2 - 2, 0xffffffU,
             0xffffffU, 256U);
    pg_middle(&pg_name_font, x + width / 2, PG_BUBBLE_H / 2, shown, 0x55585eU, width - 24);
    pg_to = pg_back, pg_to_h = PH;
}

/* Where the fingertip belongs now. */
static void pg_target(int *x, int *y) {
    *x = 360, *y = 240;
    if (view == VIEW_SEARCH) {
        if (selection == SEARCH_KEYS) {
            int wide = search_key >= SEARCH_LETTERS;
            *x = 80 + (int)search_key_column(search_key) * 56 + (wide ? 70 : 32);
            *y = 250 + (int)search_key_row(search_key) * 36 + 2;
        } else {
            *x = 560, *y = 88 + (int)(selection % SEARCH_ROWS) * 36;
        }
    } else if (view == VIEW_ADD) {
        *x = 480, *y = 68 + (int)(selection > 6U ? 6U : selection) * 44;
    } else if (view == VIEW_CHOICES) {
        *x = 500, *y = 150 + (int)selection * 60;
    } else if (pg_open) {
        struct pg_rect at = pg_pill(selected_kind() == MENU_KIND_SETTING ? 1 : pg_start);
        *x = at.x + at.w * 3 / 4, *y = at.y + at.h * 2 / 5;
    } else if (pg_dock) {
        *x = pg_docks[pg_dock - 1U].x + 7, *y = pg_docks[pg_dock - 1U].y + 4;
    } else if (current_count()) {
        /* Low on the tile and a little right: the hand hangs off its edge and
         * leaves the picture and the name alone. */
        struct pg_rect at = pg_cell(selection);
        *x = at.x + at.w * 41 / 50, *y = at.y + at.h * 39 / 50;
    }
}

/* The lean of an arm that comes up from below and right of the middle, its
 * elbow at (500, 720): the angle from there to the place, in quarter degrees. */
static int pg_reach(int x, int y) {
    int dx = x - 500, up = 720 - y, a = dx < 0 ? -dx : dx, turn;
    if (up < 1) up = 1;
    int steep = a > up;
    int z = steep ? up * 1024 / a : a * 1024 / up; /* atan(z), near enough */
    turn = (180 * z >> 10) + (63 * z * (1024 - z) >> 20);
    if (steep) turn = 360 - turn;
    turn = turn / 2; /* a wrist straightens much of what the arm leans */
    if (turn > 84) turn = 84;
    return dx < 0 ? -turn : turn;
}

/* The pointer turned to a lean and drawn at a size (256: its own), nine
 * samples a pixel from the twice-size master. */
static void pg_turned(int a, int scale) {
    if (a == pg_sprite.a && scale == pg_sprite.scale) return;
    pg_sprite.a = a, pg_sprite.scale = scale;
    int at = a + 360;
    at = at < 0 ? 0 : at > 720 ? 720 : at;
    int s = pg_turn[at], c = pg_turn[at < 360 ? at + 360 : 1080 - at];
    int left = 0, top = 0, right = 0, bottom = 0;
    for (int corner = 0; corner < 4; corner++) {
        int u = ((corner & 1 ? PG_HAND_W : 0) - PG_HAND_TIP_X) / 2;
        int v = ((corner & 2 ? PG_HAND_H : 0) - PG_HAND_TIP_Y) / 2;
        int x = (c * u - s * v) >> 14, y = (s * u + c * v) >> 14;
        if (x < left) left = x;
        if (x > right) right = x;
        if (y < top) top = y;
        if (y > bottom) bottom = y;
    }
    left--, top--, right += 2, bottom += 2;
    int w = right - left, h = bottom - top;
    if (w > PG_SPRITE) w = PG_SPRITE;
    if (h > PG_SPRITE) h = PG_SPRITE;
    pg_sprite.left = left, pg_sprite.top = top, pg_sprite.w = w, pg_sprite.h = h;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            u32 sum[4] = {0U, 0U, 0U, 0U};
            for (int k = 0; k < 9; k++) {
                long long px = (x + left) * 256 + (k % 3 - 1) * 85;
                long long py = (y + top) * 256 + (k / 3 - 1) * 85;
                int u = PG_HAND_TIP_X + (int)((c * px + s * py) * 2 / scale >> 14);
                int v = PG_HAND_TIP_Y + (int)((c * py - s * px) * 2 / scale >> 14);
                if (u < 0 || v < 0 || u >= PG_HAND_W || v >= PG_HAND_H) continue;
                u32 p = pg_hand_art[v * PG_HAND_W + u];
                sum[0] += p >> 24, sum[1] += p >> 16 & 255U;
                sum[2] += p >> 8 & 255U, sum[3] += p & 255U;
            }
            pg_sprite.pixel[y * PG_SPRITE + x] = sum[0] / 9U << 24 | sum[1] / 9U << 16 |
                                                 sum[2] / 9U << 8 | sum[3] / 9U;
        }
}

static int pg_moves(void) {
#ifdef LOOK_ANIMATE_AFTER_APPS
    return look_may_animate();
#else
    return 1;
#endif
}

/* The whole screen as it stands, into pg_back. */
static void pg_scene(void) {
    pg_wall_on = 0;
    pg_paper();
    if (view == VIEW_SEARCH) {
        pg_search();
        pg_footer_hints();
    } else if (pg_open) {
        pg_opened();
        pg_pills();
        pg_queued(390);
    } else {
        if (view == VIEW_ADD) pg_add(), pg_status();
        else if (view == VIEW_CHOICES) pg_choose(), pg_status();
        else pg_wall();
        pg_foot();
        pg_footer_hints();
        pg_queued(342);
    }
    pg_name_bubble();
}

/* ---- on to the screen ---- */

static inline void pg_row_out(int y, const u32 *from) {
    const u64 *in = (const u64 *)from;
    volatile u64 *out = (volatile u64 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
    for (u32 n = PW / 2U; n; n -= 4U, in += 4, out += 4) {
        xrgb_quad a = ((const xrgb_quad *)in)[0], b = ((const xrgb_quad *)in)[1];
        ((volatile xrgb_quad *)out)[0] = a;
        ((volatile xrgb_quad *)out)[1] = b;
    }
}

/* The hand's rows and the bubble's. */
static int pg_hand_on(int y) {
    int row = y - (pg_hand.y + pg_sprite.top);
    return pg_hand.placed && row >= 0 && row < pg_sprite.h;
}

/* What lies over the screen, laid into a row of it. */
static void pg_lay(int y, u32 *line) {
    if (pg_bubble.w && y >= pg_bubble.y && y < pg_bubble.y + PG_BUBBLE_H) {
        int row = y - pg_bubble.y, radius = PG_BUBBLE_H / 2;
        int dy = row < radius ? row : PG_BUBBLE_H - 1 - row;
        const u32 *from = pg_over + (u32)row * PW;
        for (int x = pg_bubble.x; x < pg_bubble.x + pg_bubble.w; x++) {
            int left = x - pg_bubble.x, right = pg_bubble.x + pg_bubble.w - 1 - x;
            int dx = left < right ? left : right;
            u32 a = dx >= radius ? 256U : pg_corner(dx, dy, radius);
            if (a >= 256U) line[x] = from[x];
            else if (a) line[x] = pg_mix(line[x], from[x], a);
        }
    }
    if (pg_hand_on(y)) {
        const u32 *from = pg_sprite.pixel + (u32)(y - (pg_hand.y + pg_sprite.top)) * PG_SPRITE;
        int x0 = pg_hand.x + pg_sprite.left;
        for (int i = 0; i < pg_sprite.w; i++) {
            u32 p = from[i], a = p >> 24;
            if (!a || x0 + i < 0 || x0 + i >= PW) continue;
            u32 under = line[x0 + i], rest = 256U - (a + (a >> 7));
            line[x0 + i] = (((under & 0xff00ffU) * rest >> 8 & 0xff00ffU) + (p & 0xff00ffU)) |
                           (((under & 0x00ff00U) * rest >> 8 & 0x00ff00U) + (p & 0x00ff00U));
        }
    }
}

/* The blue arrows at the sides, when there are pages or channels to go to.
 * -1: none. */
static int pg_arrow_top(void) {
    if (pg_open) return pg_beside() ? 150 : -1;
    return pg_wall_on && pg_pages > 1U ? 183 - PB_ARROW_H / 2 : -1;
}

static void pg_arrows(int y, u32 *line) {
    int top = pg_arrow_top(), row = y - top;
    if (top < 0 || row < 0 || row >= PB_ARROW_H) return;
    pg_keep_pieces();
    for (int side = 0; side < 2; side++) {
        if (!side && !pg_open && selection < PG_CELLS) continue; /* nothing before the first page */
        const u32 *from = pg_arrow_art[side] + row * PB_ARROW_W;
        int left = pg_open ? side ? PW - 24 - PB_ARROW_W : 24 : side ? PW - 8 - PB_ARROW_W : 8;
        for (int i = 0; i < PB_ARROW_W; i++) {
            u32 p = from[i], a = p >> 24;
            if (!pg_open) {
                int x = i - PB_ARROW_W / 2, dy = row - PB_ARROW_H / 2;
                int light = 390 - (x * x + dy * dy) * 3 / 4;
                if (light > 238) light = 238;
                if (light > 0) line[left + i] = pg_mix(line[left + i], 0xffffffU, (u32)light);
            }
            if (a) line[left + i] = pg_mix(line[left + i], p & 0xffffffU, a + (a >> 7));
        }
    }
}

/* One part of the screen, with what lies over it. */
static void pg_show(struct pg_rect at) {
    static u32 line[PW] __attribute__((aligned(16)));
    int x0 = at.x < 0 ? 0 : at.x, x1 = at.x + at.w > PW ? PW : at.x + at.w;
    int y0 = at.y < 0 ? 0 : at.y, y1 = at.y + at.h > PH ? PH : at.y + at.h;
    if (x0 >= x1) return;
    BIRD_PROFILE_RECTANGLE(x0, y0, x1 - x0, y1 - y0);
    for (int y = y0; y < y1; y++) {
        for (int x = 0; x < PW; x++) line[x] = pg_back[y * PW + x];
        pg_arrows(y, line);
        pg_lay(y, line);
        volatile u32 *out = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        for (int x = x0; x < x1; x++) out[x] = line[x];
    }
}

static void pg_vsync(void) {
    u32 wait = 0U;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &wait);
}

/* How far a movement has come, 0 to 256, quick at first. */
static u32 pg_eased(u64 now, u32 long_ms) {
    u32 t = (u32)(now - pg_at.started), left;
    if (!long_ms || t >= long_ms) return 256U;
    left = 256U - t * 256U / long_ms;
    return 256U - (left * left * left >> 16);
}

static u32 pg_length(void) {
    return pg_at.kind == PG_SLIDE ? PIGEON_SLIDE_MS
           : pg_at.kind == PG_BESIDE ? PIGEON_SLIDE_MS
           : pg_at.kind == PG_STILL ? 0U : PIGEON_ZOOM_MS;
}

static struct pg_rect pg_hand_rect(void) {
    struct pg_rect at = {pg_hand.x + pg_sprite.left, pg_hand.y + pg_sprite.top, pg_sprite.w,
                         pg_sprite.h};
    return at;
}

#define PG_REST_MS 900U  /* the tremor after it lands dies out in this */
#define PG_PUSH_MS 140U  /* the little push toward the screen on A */

/* Where the pointer is at this moment: swinging over, trembling where it
 * landed, or still. */
static void pg_hand_step(u64 now) {
    u32 t = (u32)(now - pg_hand.started), scale = 256U;
    if (!pg_hand.moving) return;
    if (t < pg_hand.length) {
        int part = (int)(t * 256U / pg_hand.length);
        /* Quick, then slow, a little past the place and back. */
        int u = part - 256;
        int e = 256 + (((u * u >> 8) * (((435 * u) >> 8) + 179)) >> 8);
        int dx = pg_hand.to_x - pg_hand.from_x, dy = pg_hand.to_y - pg_hand.from_y;
        int ax = dx < 0 ? -dx : dx, ay = dy < 0 ? -dy : dy;
        int far = ax > ay ? ax + ay / 2 : ay + ax / 2;
        int bend = pg_sine[part / 2 & 255]; /* up and down again */
        int arc = far / 12 > 22 ? 22 : far / 12;
        pg_hand.x = pg_hand.from_x + dx * e / 256;
        pg_hand.y = pg_hand.from_y + dy * e / 256;
        /* An arm moves round its elbow, not along a ruler. */
        if (far) {
            pg_hand.y -= arc * bend * ax / far / 256;
            pg_hand.x -= arc * bend * ay / far / 256;
        }
        /* The wrist rolls the way it goes and catches up a moment later. */
        int late = t > 40U ? (int)((t - 40U) * 256U / (pg_hand.length - 40U)) : 0;
        int turned = 256 - ((256 - late) * (256 - late) >> 8);
        int roll = far / 4 > 48 ? 48 : far / 4;
        pg_hand.a = pg_hand.from_a + (pg_hand.to_a - pg_hand.from_a) * turned / 256 +
                    (dx > 8 ? roll : dx < -8 ? -roll : 0) * bend / 256;
    } else {
        u32 since = t - pg_hand.length;
        pg_hand.x = pg_hand.to_x, pg_hand.y = pg_hand.to_y, pg_hand.a = pg_hand.to_a;
        if (since >= PG_REST_MS || !pg_hand.length) {
            if (now - pg_hand.pushed >= PG_PUSH_MS) pg_hand.moving = 0U;
        } else {
            int k = (int)((PG_REST_MS - since) * 256U / PG_REST_MS);
            k = k * k >> 8;
            pg_hand.x += pg_sine[since * 256U / 230U & 255U] * k * 3 / 65536;
            pg_hand.y += pg_sine[since * 256U / 310U & 255U] * k * 2 / 65536;
            pg_hand.a += pg_sine[since * 256U / 260U & 255U] * k * 8 / 65536;
        }
    }
    if (now - pg_hand.pushed < PG_PUSH_MS)
        scale -= (u32)(pg_sine[(u32)(now - pg_hand.pushed) * 128U / PG_PUSH_MS & 255U] * 28 / 256);
    pg_turned(pg_hand.a, (int)scale);
}

/* The pointer sets off for where it belongs, if that changed. A press on the
 * way bends its path from where it is; nothing waits for it. */
static void pg_hand_aim(u64 now) {
    int x, y;
    pg_target(&x, &y);
    if (pg_hand.placed && x == pg_hand.was_x && y == pg_hand.was_y) return;
    pg_hand.was_x = x, pg_hand.was_y = y;
    /* No hand stops twice in the same place. */
    u32 chance = (++pg_hand.moves * 0x9e3779b1U) ^ (u32)(x * 31 + y);
    chance *= 0x85ebca6bU;
    int a = pg_reach(x, y) + (int)(chance >> 8 & 31U) - 16;
    x += (int)(chance >> 16 & 7U) - 3, y += (int)(chance >> 20 & 7U) - 3;
    pg_hand.from_x = pg_hand.x, pg_hand.from_y = pg_hand.y, pg_hand.from_a = pg_hand.a;
    pg_hand.to_x = x, pg_hand.to_y = y, pg_hand.to_a = a;
    if (!pg_hand.placed || !PIGEON_CURSOR_MS || !pg_moves()) {
        pg_hand.x = x, pg_hand.y = y, pg_hand.a = a;
        pg_hand.placed = 1U, pg_hand.moving = 0U;
        pg_turned(a, 256);
        return;
    }
    int ax = x - pg_hand.from_x, ay = y - pg_hand.from_y;
    ax = ax < 0 ? -ax : ax, ay = ay < 0 ? -ay : ay;
    pg_hand.length = PIGEON_CURSOR_MS + (u32)(ax > ay ? ax + ay / 2 : ay + ax / 2) / 3U;
    if (pg_hand.length > 320U) pg_hand.length = 320U;
    pg_hand.moving = 1U;
    pg_hand.started = now - PG_FRAME_MS; /* the first frame already shows it */
    pg_hand_step(now);
}

/* A: the hand gives the screen a little push. */
static void pg_hand_push(u64 now) {
    if (!pg_hand.placed || !pg_moves()) return;
    if (!pg_hand.moving) pg_hand.length = 0U, pg_hand.started = now;
    pg_hand.pushed = now;
    pg_hand.moving = 1U;
}

/* The frame of now: the finished screen, or a step of the way to it. */
static void pg_put(void) {
    static u32 line[PW] __attribute__((aligned(16)));
    u32 t = pg_eased(boot_ms(), pg_length());
    if (t >= 256U) pg_at.kind = PG_STILL;
    pg_vsync();
    BIRD_PROFILE_RECTANGLE(0, 0, PW, PH);
    if (pg_at.kind == PG_SLIDE) {
        /* The pages move side by side; the foot stays. A page is PG_PAGE wide,
         * so what peeked from the side arrives where it belongs. */
        int gone = (int)(t * PG_PAGE / 256U);
        for (int y = 0; y < PH; y++) {
            if (y < PG_GRID_TOP || y >= PG_GRID_END) {
                for (int x = 0; x < PW; x++) line[x] = pg_back[y * PW + x];
            } else if (!pg_at.direction) {
                for (int x = 0; x < PW; x++) {
                    int was = x + gone;
                    line[x] = was < PG_X + PG_PAGE - PG_GAP / 2 ? pg_from[y * PW + was]
                                                                : pg_back[y * PW + was - PG_PAGE];
                }
            } else {
                for (int x = 0; x < PW; x++) {
                    int was = x - gone;
                    line[x] = was >= PG_X - PG_GAP / 2 ? pg_from[y * PW + was]
                                                       : pg_back[y * PW + was + PG_PAGE];
                }
            }
            pg_arrows(y, line);
            pg_lay(y, line);
            pg_row_out(y, line);
        }
    } else if (pg_at.kind == PG_BESIDE) {
        /* The open channel moves off and the one beside comes in; the two
         * buttons stay. */
        int gone = (int)(t * PW / 256U);
        for (int y = 0; y < PH; y++) {
            for (int x = 0; x < PW; x++) {
                int was = pg_at.direction ? x - gone : x + gone;
                line[x] = y >= pg_stage.h ? pg_back[y * PW + x]
                          : was >= 0 && was < PW ? pg_from[y * PW + was]
                          : pg_back[y * PW + (was < 0 ? was + PW : was - PW)];
            }
            pg_arrows(y, line);
            pg_lay(y, line);
            pg_row_out(y, line);
        }
    } else if (pg_at.kind == PG_ZOOM_IN || pg_at.kind == PG_ZOOM_OUT) {
        /* One screen stands still, the other grows out of a compartment or
         * shrinks back into it. */
        int in = pg_at.kind == PG_ZOOM_IN;
        const u32 *still = in ? pg_from : pg_back, *small = in ? pg_back : pg_from;
        u32 s = in ? t : 256U - t;
        struct pg_rect r = pg_at.rect;
        int x0 = r.x - (int)((u32)r.x * s >> 8), y0 = r.y - (int)((u32)r.y * s >> 8);
        int w = r.w + (int)((u32)(PW - r.w) * s >> 8), h = r.h + (int)((u32)(PH - r.h) * s >> 8);
        int radius = (int)(18U * (256U - s) >> 8);
        u32 step_x = ((u32)PW << 16) / (u32)w, step_y = ((u32)PH << 16) / (u32)h;
        for (int y = 0; y < PH; y++) {
            const u32 *under = still + (u32)y * PW;
            for (int x = 0; x < PW; x++) line[x] = under[x];
            if (y >= y0 && y < y0 + h) {
                int dy = y - y0 < radius ? y - y0 : y0 + h - 1 - y < radius ? y0 + h - 1 - y : -1;
                int inset = dy < 0 ? 0
                    : radius - (int)pg_root((u32)(radius * radius - (radius - dy) * (radius - dy)));
                const u32 *source = small + ((u32)(y - y0) * step_y >> 16) * PW;
                for (int x = x0 + inset; x < x0 + w - inset; x++)
                    line[x] = source[(u32)(x - x0) * step_x >> 16];
            }
            if (pg_hand_on(y)) { /* the hand stays itself */
                int held = pg_bubble.w;
                pg_bubble.w = 0;
                pg_lay(y, line);
                pg_bubble.w = held;
            }
            pg_row_out(y, line);
        }
    } else {
        for (int y = 0; y < PH; y++) {
            if (pg_hand_on(y) || (pg_arrow_top() >= 0 && y >= pg_arrow_top() && y < pg_arrow_top() + PB_ARROW_H) ||
                (pg_bubble.w && y >= pg_bubble.y && y < pg_bubble.y + PG_BUBBLE_H)) {
                for (int x = 0; x < PW; x++) line[x] = pg_back[y * PW + x];
                pg_arrows(y, line);
                pg_lay(y, line);
                pg_row_out(y, line);
            } else {
                pg_row_out(y, pg_back + (u32)y * PW);
            }
        }
    }
    framebuffer_barrier();
}

/* The hand alone moved: where it was and where it is. */
static void pg_put_hand(struct pg_rect was) {
    struct pg_rect is = pg_hand_rect();
    int x0 = was.x < is.x ? was.x : is.x, y0 = was.y < is.y ? was.y : is.y;
    int x1 = was.x > is.x ? was.x + was.w : is.x + is.w;
    int y1 = was.y > is.y ? was.y + was.h : is.y + is.h;
    pg_vsync();
    if ((x1 - x0) * (y1 - y0) < 40000) {
        pg_show((struct pg_rect){x0, y0, x1 - x0, y1 - y0});
    } else {
        pg_show(was);
        pg_show(is);
    }
    framebuffer_barrier();
}

/* The chosen one changed on the same page of the wall: the two compartments,
 * the foot and what lies over are drawn, not the wall. */
static void pg_step(u32 from, u64 now) {
    struct pg_rect old = pg_cell(from), new = pg_cell(selection), hand = pg_hand_rect();
    struct pg_rect said = {pg_bubble.x, pg_bubble.y, pg_bubble.w, PG_BUBBLE_H};
    old.x -= 9, old.y -= 8, old.w += 18, old.h += 16;
    new.x -= 9, new.y -= 8, new.w += 18, new.h += 16;
    pg_paper_rows(old.x, old.y, old.w, old.h);
    pg_tile(from);
    pg_paper_rows(new.x, new.y, new.w, new.h);
    pg_tile(selection);
    pg_paper_rows(0, 340, PW, PH - 340);
    pg_foot();
    pg_footer_hints();
    pg_queued(342);
    pg_name_bubble();
    pg_hand_aim(now);
    pg_vsync();
    pg_show(old);
    pg_show(new);
    if (said.w) pg_show(said);
    if (pg_bubble.w) pg_show((struct pg_rect){pg_bubble.x, pg_bubble.y, pg_bubble.w, PG_BUBBLE_H});
    pg_show((struct pg_rect){0, 340, PW, PH - 340});
    pg_show(hand);
    pg_show(pg_hand_rect());
    framebuffer_barrier();
}

/* A new frame after anything changed: what kind of movement leads to it. 0:
 * this framebuffer is not the handheld's, and the plain menu draws itself. */
static int pg_opens(void);

static int look_frame(void) {
    u32 code, depth, count;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    /* L1 or R1: the open channel goes on to the one beside. */
    int beside = 0;
    if (pg_follow && pg_open && pg_code() == pg_open_code && selection != pg_open_row) {
        pg_open_row = selection;
        pg_start = 1;
        pg_open = pg_opens();
        beside = pg_open && pg_shown ? pg_follow : 0;
    }
    pg_follow = 0;
    /* Gone elsewhere: the open compartment closes by itself. */
    if (pg_open && (pg_code() != pg_open_code || selection != pg_open_row)) pg_open = 0;
    /* Back from a game: its compartment is still open, so one A plays again. */
    if (!pg_shown && PIGEON_PREVIEW && view != VIEW_MENU && !pg_panel() &&
        item_on_row(selection) < ITEM_NODE && pg_opens()) {
        pg_open = 1;
        pg_start = 1;
        pg_open_code = pg_code();
        pg_open_row = selection;
    }
    code = pg_code();
    depth = pg_depth();
    count = current_count();
    if (code != pg_at.code || selection != pg_at.row) pg_dock = 0U;
    if (code != pg_at.code || selection != pg_at.row || (u32)pg_open != pg_at.open)
        pg_scene_t = 0U;
    pg_dirty = 0;
    if (pg_shown && pg_at.kind == PG_STILL && pg_wall_on && !pg_open && !pg_panel() &&
        code == pg_at.code && depth == pg_at.depth && count == pg_at.count &&
        selection != pg_at.row && selection / PG_CELLS == pg_at.row / PG_CELLS) {
        u32 from = pg_at.row;
        pg_at.row = selection;
        pg_step(from, now);
    } else {
        if (!beside && pg_shown && (code != pg_at.code || depth != pg_at.depth ||
                         selection / PG_CELLS != pg_at.row / PG_CELLS)) {
            for (u32 i = 0U; i < PW * PH; i++) pg_from[i] = pg_back[i];
            if (code == pg_at.code && depth == pg_at.depth) {
                u32 pages = (count + PG_CELLS - 1U) / PG_CELLS;
                u32 old = pg_at.row / PG_CELLS, page = selection / PG_CELLS;
                /* Which way: round the end still goes on. */
                pg_at.direction = pages > 2U && !page && old + 1U == pages ? 0U
                                  : pages > 2U && !old && page + 1U == pages ? 1U : page < old;
                pg_at.kind = PG_SLIDE;
            } else {
                int in = depth >= pg_at.depth;
                pg_at.kind = in ? PG_ZOOM_IN : PG_ZOOM_OUT;
                pg_at.rect = pg_cell(in ? pg_at.row : selection);
            }
            pg_at.started = now - PG_FRAME_MS; /* the first frame already shows it */
        }
        if (!pg_moves()) pg_at.kind = PG_STILL;
        if (!pg_shown) pg_input_ms = now;
        pg_at.code = code, pg_at.depth = depth, pg_at.row = selection, pg_at.open = (u32)pg_open;
        pg_at.count = count;
        if (beside) { /* pg_from holds the channel that was open */
            for (u32 i = 0U; i < PW * PH; i++) pg_from[i] = pg_back[i];
            pg_at.kind = pg_moves() ? PG_BESIDE : PG_STILL;
            pg_at.direction = beside < 0;
            pg_at.started = now - PG_FRAME_MS;
        }
        pg_scene();
        pg_hand_aim(now);
        pg_put();
    }
    pg_shown = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the paper and the bar. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1; /* the whole wall follows at once */
    pg_paper();
    pg_bar();
    for (int y = 0; y < PH; y++) pg_row_out(y, pg_back + (u32)y * PW);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* Where the D-pad goes on the wall. 1: it moved *steps in *direction (0 steps:
 * nothing is there). 0: not ours, the launcher's own meaning holds. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), cell = selection % PG_CELLS;
    if (pg_panel() || !look_screen() || !count) return 0;
    *direction = 0;
    *steps = 0U;
    if (pg_open) { /* holds still: left and right are a setting's, or pick a button */
        if ((code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT)) {
            if (selected_kind() == MENU_KIND_SETTING) return 0;
            if (pg_start != (code == BTN_DPAD_RIGHT)) pg_start = code == BTN_DPAD_RIGHT, pg_dirty = 1;
            return 1;
        }
        if ((code == H700_BTN_TL || code == H700_BTN_TR) && pg_beside() &&
            pending_replacement != PENDING_REPLACEMENT_CONFIRM) {
            pg_follow = code == H700_BTN_TL ? -1 : 1;
            *direction = pg_follow;
            *steps = 1U;
            return 1;
        }
        return code == BTN_DPAD_UP || code == BTN_DPAD_DOWN || code == H700_BTN_TL ||
               code == H700_BTN_TR || code == H700_BTN_TL2 || code == H700_BTN_TR2;
    }
    /* Leave A and B to look_press. Decoding a button must not discard
     * the shortcut it is about to activate. */
    if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN && code != BTN_DPAD_LEFT &&
        code != BTN_DPAD_RIGHT && code != H700_BTN_TL && code != H700_BTN_TR) return 0;
    if (pg_dock) { /* along the corner buttons, and up to the wall again */
        if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
            u32 to = pg_dock;
            do to = code == BTN_DPAD_LEFT ? to - 1U : to + 1U;
            while (to >= 1U && to <= 3U && pg_dock_row(to) == ITEM_NONE);
            if (to >= 1U && to <= 3U) pg_dock = to, pg_dirty = 1;
            return 1;
        }
        pg_dock = 0U;
        pg_dirty = 1;
        if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) return 1;
    }
    if (code == BTN_DPAD_DOWN && (cell >= PG_CELLS - PG_COLS || selection + PG_COLS >= count) &&
        view == VIEW_MENU && !menu_page) {
        /* Below the last row: the button under this side of the wall. */
        u32 column = cell % PG_COLS;
        u32 want = column == 3U ? 3U : column == 1U ? 2U : 1U;
        if (pg_dock_row(want) == ITEM_NONE) want = pg_dock_row(1U) != ITEM_NONE ? 1U : 3U;
        if (pg_dock_row(want) != ITEM_NONE && (cell >= PG_CELLS - PG_COLS ||
                                               selection / PG_COLS == (count - 1U) / PG_COLS)) {
            pg_dock = want, pg_dirty = 1;
            return 1;
        }
    }
    *steps = 1U;
    if (code == BTN_DPAD_LEFT) *direction = -1;
    else if (code == BTN_DPAD_RIGHT) *direction = 1;
    else if (code == BTN_DPAD_UP) {
        *direction = -1;
        *steps = cell < PG_COLS ? 0U : PG_COLS;
    } else if (code == BTN_DPAD_DOWN) {
        u32 room = count - 1U - selection;
        *direction = 1;
        *steps = cell >= PG_CELLS - PG_COLS ? 0U : room >= PG_COLS ? PG_COLS
                 : selection / PG_COLS < (count - 1U) / PG_COLS ? room : 0U;
    } else if (code == H700_BTN_TL || code == H700_BTN_TR) {
        *direction = code == H700_BTN_TL ? -1 : 1;
        *steps = count > PG_CELLS ? PG_CELLS : 0U;
    } else {
        return 0;
    }
    return 1;
}

/* What opens into the whole screen before it happens. */
static int pg_opens(void) {
    u32 item = item_on_row(selection);
    if (!PIGEON_PREVIEW || item_is_locked(item) || pending_replacement == PENDING_REPLACEMENT_CONFIRM)
        return 0;
    if (view == VIEW_MENU) {
        u32 kind = selected_kind();
        if (row_is_muted(selection) || on_language_row()) return 0;
        if (kind == MENU_KIND_SETTING || kind == MENU_KIND_POWER) return 1;
    }
    return launch_of_item(item).kind != PENDING_LAUNCH_NONE;
}

/* A, B and the rest where a compartment is open. 1: done here. */
static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (pg_panel() || code_state || !look_screen()) return 0;
    if (code == BTN_EAST) pg_hand_push(boot_ms());
    if (pg_dock) {
        u32 row = pg_dock_row(pg_dock);
        pg_dock = 0U;
        pg_dirty = 1;
        if (code == BTN_SOUTH) {
            chime(CHIME_BACK);
            *redraw = 1;
            return 1;
        }
        /* A opens what the button stands for, as its row on Home would. */
        if (code == BTN_EAST && row != ITEM_NONE) selection = row;
        return 0;
    }
    if (pg_open) {
        if (code == BTN_EAST && !pg_start && selected_kind() != MENU_KIND_SETTING &&
            pending_replacement != PENDING_REPLACEMENT_CONFIRM)
            code = BTN_SOUTH; /* the hand is on Back */
        if (code == BTN_SOUTH && pending_replacement != PENDING_REPLACEMENT_CONFIRM) {
            chime(CHIME_BACK);
            pg_open = 0;
            *redraw = 1;
            return 1;
        }
        return 0;
    }
    if (code == BTN_EAST && pg_opens()) {
        chime(CHIME_SELECT);
        pg_open = 1;
        pg_start = 1;
        pg_open_code = pg_code();
        pg_open_row = selection;
        *redraw = 1;
        return 1;
    }
    return 0;
}

static void look_input(void) { pg_input_ms = boot_ms(); }

/* Whether the chosen scene is playing: lately pressed, lit, on a scene, and
 * allowed to move (bird-look-run.h). */
static int pg_playing(u64 now) {
    if (!PIGEON_SCENE_MS || pg_panel() || !look_may_animate() || !current_count()) return 0;
    /* A cover filling the screen holds still: it has nothing that moves. */
    if (pg_open) {
        u32 item = item_on_row(selection), seed;
        if ((pg_large.item == item + 1U && pg_large.w) || sc_cropped(pg_scene_of(item, &seed))) return 0;
    }
    /* Draw one last frame at rest even if a busy turn skipped the end. */
    return !pg_dock && (now - pg_input_ms < PIGEON_SCENE_MS || pg_scene_t);
}

/* The card's art file, a piece a turn. 1: there is more to read. A file that
 * is missing or another build's is given up on. */
#define PG_CARD_PIECE 131072U
static int pg_card_fd = -1;
static u8 pg_card_lost;

static int pg_card_due(void) { return storage_ready && !sc_loaded() && !pg_card_lost; }

static __attribute__((noinline, minsize)) void pg_card_read(void) {
    if (pg_card_fd < 0) {
        pg_card_fd = (int)fixed_open(LIVE_STORAGE_ROOT "/bird-data/Bird/app-files/pigeonholes/art.bird",
                                     O_RDONLY | O_CLOEXEC);
        if (pg_card_fd < 0) {
            pg_card_lost = 1U;
            return;
        }
    }
    u32 part = PG_CARD_BYTES - pg_card_got;
    if (part > PG_CARD_PIECE) part = PG_CARD_PIECE;
    int failed = read_exact(pg_card_fd, pg_card_store + pg_card_got, part, pg_card_got);
    if (!failed && !pg_card_got) {
        const u32 *head = (const u32 *)(const void *)pg_card_store;
        failed = head[0] != 0x31414750U /* PGA1 */ || head[1] != PG_CARD_TAG;
    }
    if (failed) pg_card_lost = 1U;
    else pg_card_got += part;
    if (pg_card_lost || sc_loaded()) sys_close(pg_card_fd), pg_card_fd = -1;
}

/* Whether a picture or a game's details wait to be read. */
static int pg_reading(void) {
    if (!look_may_animate()) return 0;
    if (pg_card_due()) return 1;
    if (pg_wall_on && pg_cover_due() != ITEM_NONE) return 1;
    return (pg_wall_on || pg_open) && (look_about_due() || pg_large_due());
}

/* One of them, when no press waits, and what it changes drawn. */
static void pg_read_one(void) {
    struct pollfd input = {input_fd, POLLIN, 0};
    struct timespec none = {0, 0};
    u32 item;
    if (input_fd >= 0 && sys_ppoll(&input, 1U, &none) > 0 && (input.revents & POLLIN)) return;
    if (pg_card_due()) {
        pg_card_read();
        if (sc_loaded()) { /* the pictures that were names */
            pg_scene();
            if (pg_at.kind == PG_STILL) pg_put();
        }
    } else if (pg_large_due()) {
        pg_large_read();
        if (pg_open) pg_scene(), pg_put();
    } else if (look_about_due()) {
        look_read_about();
        if (pg_open) {
            pg_scene();
            pg_put();
            return;
        }
        pg_paper_rows(0, 340, PW, PH - 340);
        pg_foot();
        pg_footer_hints();
        pg_queued(342);
        pg_vsync();
        pg_show((struct pg_rect){0, 340, PW, PH - 340});
        framebuffer_barrier();
    } else if ((item = pg_cover_due()) != ITEM_NONE) {
        u32 count = current_count(), first = selection / PG_CELLS * PG_CELLS;
        pg_cover_read(item);
        for (u32 row = first; row < first + PG_CELLS && row < count; row++)
            if (item_on_row(row) == item) {
                struct pg_rect at = pg_cell(row);
                at.x -= 9, at.y -= 8, at.w += 18, at.h += 16;
                pg_paper_rows(at.x, at.y, at.w, at.h);
                pg_tile(row);
                struct pg_rect sel = pg_cell(selection);
                sel.x -= 9, sel.y -= 8, sel.w += 18, sel.h += 16;
                if (row != selection && selection / PG_CELLS == row / PG_CELLS && !pg_dock) {
                    pg_paper_rows(sel.x, sel.y, sel.w, sel.h);
                    pg_tile(selection);
                }
                if (pg_at.kind == PG_STILL) {
                    pg_vsync();
                    pg_show(sel);
                    pg_show(at);
                    framebuffer_barrier();
                }
                return;
            }
        /* A page to the side: its column shows at the edge. */
        pg_scene();
        if (pg_at.kind == PG_STILL) pg_put();
    }
}

/* Only the chosen compartment is drawn again, and only its rows copied. */
static void pg_play(void) {
    struct pg_rect at = pg_open ? pg_stage : pg_cell(selection);
    pg_again = 1;
    if (pg_open) {
        pg_opened();
    } else {
        pg_tile(selection);
        at.x -= 9, at.y -= 8, at.w += 18, at.h += 16;
    }
    pg_again = 0;
    pg_vsync();
    pg_show(at);
    framebuffer_barrier();
}

static int pg_awake(void) { return pg_shown && !saver && !menu_dim_level; }

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 wait;
    if (!pg_awake()) return timeout_ms;
    timeout_ms = look_hold_timeout(boot_ms(), timeout_ms);
    if (pg_dirty || pg_reading()) wait = 0U;
    else if (pg_at.kind != PG_STILL || pg_hand.moving) wait = PG_FRAME_MS;
    else if (pg_playing(boot_ms())) {
        u64 now = boot_ms();
        wait = pg_scene_next > now ? pg_scene_next - now : 0U;
    } else wait = (u64)(61 - pg_seconds() % 60) * 1000UL; /* the clock */
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    if (!pg_awake()) return;
    if (look_hold_over(boot_ms())) {
        pg_read_clock();
        pg_minute = 99U;
    }
    if (pg_dirty) { /* the hand moved between buttons */
        pg_dirty = 0;
        pg_input_ms = boot_ms();
        chime(CHIME_MOVE);
        pg_scene();
        pg_hand_aim(boot_ms());
        pg_put();
        return;
    }
    if (pg_reading()) pg_read_one();
    struct pg_rect was = pg_hand_rect();
    int moved = pg_hand.moving;
    if (moved) pg_hand_step(boot_ms());
    if (pg_at.kind != PG_STILL) {
        pg_put();
        return;
    }
    if (moved) pg_put_hand(was);
    if (pg_playing(boot_ms()) && boot_ms() >= pg_scene_next) {
        u64 now = boot_ms();
        u64 elapsed = now - pg_input_ms;
        pg_scene_t = elapsed < PIGEON_SCENE_MS ? (u32)elapsed : 0U;
        pg_scene_next = now + PG_SCENE_FRAME_MS;
        pg_play();
    } else if (!moved) {
        long utc = pg_seconds();
        if (pg_date_of(utc + pg_offset(utc)).minute != pg_minute) (void)look_frame();
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A compartment for each thing, on grey paper; the orange ring shows where the
 * D-pad is. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 120 + v->count * 54, x0 = 160, x1 = 560, top = (PH - h) / 2, bottom = top + h;
    struct pg_rect whole = {x0, top, x1 - x0, h};
    pg_card(whole, PG_PAPER, PG_PAPER, PG_FAINT);
    (void)pg_text(&pg_big, x0 + 28, top + 32, v->title, PG_INK, 220);
    if (v->battery[0])
        (void)pg_text(&pg_small, x1 - 28 - pg_width(&pg_small, v->battery), top + 32, v->battery, PG_FAINT, 90);
    for (int row = 0; row < v->count; row++) {
        int y = top + 60 + row * 54, lit = row == v->at, end = x1 - 40;
        struct pg_rect hole = {x0 + 20, y, x1 - x0 - 40, 50};
        if (lit) {
            struct pg_rect ring = {x0 + 15, y - 5, x1 - x0 - 30, 60};
            pg_round(ring, 20, PG_RING, PG_RING, 256U);
        }
        pg_card(hole, 0xffffffU, 0xf4f6f8U, 0xc3c9d0U);
        if (row == v->light) {
            (void)pg_text(&pg_mid, end - 10, y + 25, ">", PG_INK, 20), end -= 22;
            end -= pg_width(&pg_mid, v->value);
            (void)pg_text(&pg_mid, end, y + 25, v->value, PG_INK, 90);
            (void)pg_text(&pg_mid, end - 20, y + 25, "<", PG_INK, 20), end -= 32;
        }
        (void)pg_text(&pg_mid, x0 + 44, y + 25, v->label[row], PG_INK, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = pg_text(&pg_small, x, y, "A ", PG_RING, 40) + 6;
    x = pg_text(&pg_small, x, y, v->open, PG_FAINT, 130) + 24;
    x = pg_text(&pg_small, x, y, "B ", PG_RING, 40) + 6;
    (void)pg_text(&pg_small, x, y, v->back, PG_FAINT, 130);
    struct quick_rect at = {x0, top, x1 + 2, bottom + 4};
    quick_swap(pg_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(pg_back);
    pg_middle(&pg_big, 360, 210, goodbye_title(), PG_INK, 600);
    goodbye_give(pg_back);
}
#endif
