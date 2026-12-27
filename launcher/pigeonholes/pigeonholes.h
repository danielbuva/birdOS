/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pigeonholes: a theme for the menu (apps/pigeonholes/README.md). The menu as a
 * wall of twelve compartments a page, on paper white, with a perch and a clock
 * below. What is chosen lifts, a page slides and what is opened grows to fill
 * the screen. Part of bird-launcher.c, a look (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what the
 * D-pad, A and B mean. Every frame is composed out of sight and copied. Nothing
 * moves once a movement has ended: an idle screen wakes once a minute, for the
 * clock, and not at all once dimmed. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h"
#include "../bird-date.h"

#define PW 720
#define PH 480
#define PG_COLS 4
#define PG_ROWS 3
#define PG_CELLS 12
#define PG_X 40
#define PG_Y 40
#define PG_TILE_W 148
#define PG_TILE_H 92
#define PG_GAP 16
#define PG_GAP_Y 12
#define PG_GRID_TOP 28      /* a sliding page takes the rows between these */
#define PG_GRID_END 356
#define PG_PAPER 0xeef0f2U
#define PG_INK 0x3a4148U
#define PG_FAINT 0x8b939cU
#define PG_RING 0xf29a2eU   /* our orange: what the D-pad is on */
#define PG_FRAME_MS 16U
#define PG_MOVE_MS 110U
#ifndef PIGEON_SLIDE_MS
#define PIGEON_SLIDE_MS 240U
#endif
#ifndef PIGEON_ZOOM_MS
#define PIGEON_ZOOM_MS 260U /* 0: what is opened is simply there */
#endif
#ifndef PIGEON_PREVIEW
#define PIGEON_PREVIEW 1    /* 0: A starts a game at once, as in our menu */
#endif
#define FBIO_WAIT_VSYNC 0x40044620UL
#ifndef PIGEON_SCENE_MS
#define PIGEON_SCENE_MS 10000U /* the chosen scene moves this long after a press; 0: never */
#endif
#define PG_SCENE_FRAME_MS 33U

enum { PG_STILL, PG_MOVE, PG_SLIDE, PG_ZOOM_IN, PG_ZOOM_OUT };

struct pg_rect { int x, y, w, h; };

static u32 pg_back[PW * PH] __attribute__((aligned(4096))); /* the screen as it will be */
static u32 pg_from[PW * PH] __attribute__((aligned(4096))); /* as it was, while moving */
static int pg_shown;        /* a frame is on the screen */
static int pg_open;         /* a compartment fills the screen */
static u32 pg_open_code, pg_open_row;

static struct {
    u32 code, depth, row, open;
    u32 kind, direction;
    u64 started;
    struct pg_rect rect;    /* the compartment a zoom leaves or ends in */
    u32 from_row;           /* the one the cursor is leaving */
} pg_at = {.code = 0xffffffffU};

static struct { char zone[64]; u8 known, twelve; } pg_clock;
static u32 pg_minute = 99U;
static u64 pg_input_ms, pg_scene_last, pg_scene_next;
static u32 pg_scene_t; /* the chosen scene's own clock */
static int pg_again;   /* a moving frame: rims and shadows are already there */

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
    int from = at.y < 0 ? -at.y : 0, to = at.y + at.h > PH ? PH - at.y : at.h;
    if (left >= right || from >= to) return;
    const u8 *corners = radius == 18 ? pg_corner_18 : radius == 16 ? pg_corner_16 : 0;
    for (int row = from; row < to; row++) {
        int dy = row < radius ? row : at.h - 1 - row < radius ? at.h - 1 - row : -1;
        u32 tone = top == bottom ? top : pg_mix(top, bottom, (u32)row * 256U / (u32)at.h);
        u32 *out = pg_back + (u32)(at.y + row) * PW;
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
    pg_mask(cx - size / 2, cy - size / 2, pg_icons + icon * (PG_ICON_SIZE * PG_ICON_SIZE),
            PG_ICON_SIZE, PG_ICON_SIZE, size, size, tone, alpha);
}

/* ---- letters ---- */

struct pg_font {
    const struct pg_glyph *glyphs;
    const u8 *bits;
    u32 count;
    int ascent, old_scale;
};

static const struct pg_font pg_time = {pg_clock_glyphs, pg_clock_bits, PG_CLOCK_COUNT,
                                       PG_CLOCK_ASCENT, 5};
static const struct pg_font pg_big = {pg_big_glyphs, pg_big_bits, PG_BIG_COUNT, PG_BIG_ASCENT, 3};
static const struct pg_font pg_mid = {pg_mid_glyphs, pg_mid_bits, PG_MID_COUNT, PG_MID_ASCENT, 2};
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
        fb = (volatile u8 *)pg_back;
        if (y >= 4 * font->old_scale && y + 4 * font->old_scale < PH)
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
        int last = y0 + g->height > PH ? PH - y0 : g->height;
        const u8 *bits = font->bits + g->at;
        if (from < to)
            for (int row = first; row < last; row++) {
                u32 *out = pg_back + (u32)(y0 + row) * PW;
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

/* "GAME BOY" is words and "SNES" is not. */
static const char *pg_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return pg_name(name, out, size);
    return name;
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
    if (pg_clock.known || !storage_ready) return;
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
    struct pg_rect at = {PG_X + (int)(cell % PG_COLS) * (PG_TILE_W + PG_GAP),
                         PG_Y + (int)(cell / PG_COLS) * (PG_TILE_H + PG_GAP_Y),
                         PG_TILE_W, PG_TILE_H};
    return at;
}

/* A picture that has been read for the selected game, into a place. */
static int pg_picture(u32 item, struct pg_rect in) {
    static u32 small[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
    int w, h;
    if (item >= ITEM_MEDIA || !view_takes_pictures() || !picture_width || picture_item != item)
        return 0;
    w = (int)picture_width, h = (int)picture_height;
    art_draw(small, picture_width, picture_blocks, picture_width, picture_height);
    if (w * in.h > h * in.w) h = h * in.w / w, w = in.w;
    else w = w * in.h / h, h = in.h;
    for (int y = 0; y < h; y++) {
        int at = in.y + (in.h - h) / 2 + y;
        const u32 *from = small + (u32)(y * (int)picture_height / h) * picture_width;
        if (at < 0 || at >= PH) continue;
        for (int x = 0; x < w; x++)
            pg_back[at * PW + in.x + (in.w - w) / 2 + x] = from[x * (int)picture_width / w];
    }
    return 1;
}

/* What is inside a compartment's white rim: its scene, a game's picture, and
 * the name on a plate. */
static void pg_face(struct pg_rect at, u32 item, u32 t, int muted) {
    struct pg_rect in = {at.x + 3, at.y + 3, at.w - 6, at.h - 6};
    u32 seed, scene = pg_scene_of(item, &seed);
    const char *name = item_name(item), *value = pg_value(item, &name), *shown;
    char title[96];
    int cx = at.x + at.w / 2, plate = value ? 34 : 24, y;
    sc_draw((struct pg_rect){in.x, in.y, in.w, value ? in.h - plate + 8 : in.h}, 15, scene, t, seed,
            item < ITEM_MEDIA ? (seed * 2654435761U >> 27) % 3U : 0U);
    sc.card = in;
    if (item < ITEM_MEDIA) (void)pg_picture(item, in);
    y = in.y + in.h - plate;
    for (int row = y; row < in.y + in.h; row++) {
        int from, to;
        sc_span(row, &from, &to);
        for (int x = from; x < to; x++) sc_put(x, row, value ? 0xffffffU : 0x1c2430U,
                                              value ? 236U : 168U);
    }
    if (value) {
        pg_middle(&pg_small, cx, y + 9, pg_case(name, title, sizeof(title), 0), PG_FAINT, in.w - 10);
        pg_middle(&pg_small, cx, y + 24, pg_case(value, title, sizeof(title), 0), PG_INK, in.w - 10);
    } else {
        shown = pg_item_title(item, title, sizeof(title));
        if (pg_width(&pg_small, shown) <= in.w - 10) {
            pg_middle(&pg_small, cx, y + plate / 2, shown, 0xffffffU, in.w - 10);
        } else {
            /* A long name takes a taller plate. */
            for (int row = y - 14; row < y; row++) {
                int from, to;
                sc_span(row, &from, &to);
                for (int x = from; x < to; x++) sc_put(x, row, 0x1c2430U, 168U);
            }
            (void)pg_two_lines(&pg_small, cx, y + 5, 15, shown, 0xffffffU, in.w - 10);
        }
    }
    if (muted) {
        for (int row = in.y; row < in.y + in.h; row++) {
            int from, to;
            sc_span(row, &from, &to);
            for (int x = from; x < to; x++) sc_put(x, row, 0xd6dade, 190U);
        }
    }
}

/* One compartment. lift: 0 to 256, how far the cursor has raised it. */
static void pg_tile(u32 row, u32 lift) {
    struct pg_rect at = pg_cell(row);
    u32 item = item_on_row(row);
    int muted;
    if (row >= current_count() || !item_name(item)) {
        /* An empty compartment. */
        pg_round(at, 18, 0xdde0e4U, 0xdde0e4U, 256U);
        pg_round((struct pg_rect){at.x + 2, at.y + 2, at.w - 4, at.h - 4}, 16, 0xe6e8ebU,
                 0xeaecefU, 256U);
        return;
    }
    if (lift) {
        int grow_x = 7 * (int)lift / 256, grow_y = 5 * (int)lift / 256;
        at.x -= grow_x, at.y -= grow_y, at.w += 2 * grow_x, at.h += 2 * grow_y;
        for (int ring = pg_again ? 0 : 7; ring > 0; ring -= 2)
            pg_round((struct pg_rect){at.x - ring, at.y - ring, at.w + 2 * ring, at.h + 2 * ring},
                     18 + ring, PG_RING, PG_RING, (ring > 3 ? 50U : 256U) * lift >> 8);
    }
    muted = view == VIEW_MENU && row_is_muted(row);
    if (!pg_again) {
        struct pg_rect shade = {at.x + 1, at.y + 3, at.w, at.h};
        pg_round(shade, 18, 0U, 0U, 40U);
        pg_round(at, 18, 0xffffffU, 0xffffffU, 256U);
    }
    pg_face(at, item, row == selection ? pg_scene_t : 0U, muted);
    if (view != VIEW_FAVORITES && is_item_favorite(item)) {
        pg_icon(at.x + at.w - 16, at.y + 16, PI_STAR, 22, 0U, 80U);
        pg_icon(at.x + at.w - 16, at.y + 15, PI_STAR, 20, 0xffe066U, 256U);
    }
}

static void pg_dot(int x, int y, int w, int h, u32 tone) { pg_round((struct pg_rect){x, y, w, h}, 0, tone, tone, 256U); }
/* A button's name in a pill, and what it does. Returns the left edge. */
static int pg_hint(int right, const char *button, const char *word) {
    char title[48];
    const char *name = pg_case(word, title, sizeof(title), 1);
    int width = pg_width(&pg_small, name), pill = pg_width(&pg_small, button) + 16;
    if (pill < 24) pill = 24;
    right -= width;
    (void)pg_text(&pg_small, right, 450, name, PG_INK, width + 4);
    right -= pill + 6;
    pg_round((struct pg_rect){right, 438, pill, 24}, 12, bird_key_fill(button, PG_INK),
             bird_key_fill(button, PG_INK), 256U);
    pg_middle(&pg_small, right + pill / 2, 450, bird_key_mark(button), bird_key_ink(button, 0xffffffU), pill);
    bird_key_over(button, right + pill / 2, 450, 22, bird_key_ink(button, 0xffffffU), pg_dot);
    return right - 16;
}

static int pg_hint_left(int x, const char *button, const char *word) {
    char title[48];
    const char *name = pg_case(word, title, sizeof(title), 1);
    int pill = pg_width(&pg_small, button) + 16;
    if (pill < 24) pill = 24;
    pg_round((struct pg_rect){x, 438, pill, 24}, 12, bird_key_fill(button, PG_INK),
             bird_key_fill(button, PG_INK), 256U);
    pg_middle(&pg_small, x + pill / 2, 450, bird_key_mark(button), bird_key_ink(button, 0xffffffU), pill);
    bird_key_over(button, x + pill / 2, 450, 22, bird_key_ink(button, 0xffffffU), pg_dot);
    return pg_text(&pg_small, x + pill + 6, 450, name, PG_INK, 120) + 18;
}

/* The perch, the little bird on it, the time, the date and the battery. */
BAR_PUT(pigeonholes_mark_put, pg_round((struct pg_rect){x, y, 1, 1}, 0, colour, colour, share))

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
            int scale = !locale->wide && length * 12U <= 120U ? 2 : 1;
            volatile u8 *display = fb;
            fb = (volatile u8 *)pg_back;
            draw_text(360 - (int)(length * 3U) * scale, 450 - 7 * scale / 2, text, scale, PG_FAINT);
            fb = display;
        } else {
            pg_middle(&pg_small, 360, 450, text, PG_FAINT, 120);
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
    pg_middle(&pg_small, 360, 450, text, PG_FAINT, 120);
}

static void pg_foot(void) {
    char text[24];
    long utc = pg_seconds();
    struct pg_date now = pg_date_of(utc + pg_offset(utc));
    u32 length = 0U, hour = now.hour;
    pg_round((struct pg_rect){24, 376, 672, 3}, 1, 0xc3c8ceU, 0xc3c8ceU, 256U);
    struct look_lines told;
    int known = view != VIEW_ADD && look_lines(&told, in_small);
    if (!known) pg_icon(262, 406, PI_BIRD, 38, PG_INK, 256U);
    if (pg_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    text[length] = 0;
    /* A game's details take the clock's and the bird's place while it is chosen. */
    if (known) {
        pg_middle(&pg_small, 360, 397, told.who, PG_INK, 380);
        pg_middle(&pg_small, 360, 419, told.what, PG_FAINT, 380);
    } else if (bar_clock())
        pg_middle(&pg_time, 360, 407, text, PG_INK, 200);
    if (bar_clock()) pg_date_line(now);
    pg_minute = now.minute;
    int x = 696;
    if (battery_percent >= 0 && battery_percent <= 100) {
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

static void pg_paper(void) {
    for (u32 i = 0U; i < PW * PH; i++) pg_back[i] = PG_PAPER;
    /* A faint weave, our own. */
    for (u32 y = 4U; y < PH; y += 8U)
        for (u32 x = y & 8U ? 0U : 4U; x < PW; x += 8U) pg_back[y * PW + x] = 0xe2e5e9U;
}

static void pg_footer_hints(void) {
    const char *action = selected_action();
    int x = 696;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = pg_hint(x, "B", menu_word[WORD_KEEP]);
        (void)pg_hint(x, "A", menu_word[WORD_REPLACE]);
        return;
    }
    if (selected_can_be_favorite())
        x = pg_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
    if (action) x = pg_hint(x, "A", action);
    x = 24;
    if (pg_open || pg_panel() || view != VIEW_MENU || menu_page)
        x = pg_hint_left(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                           selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    if (random_scope() != RANDOM_NONE) (void)pg_hint_left(x, "X", menu_word[WORD_RANDOM]);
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

/* The wall: the page the selection is on. lift: the cursor's, and leaving: what
 * the compartment it came from still has. */
static void pg_wall(u32 lift, u32 leaving, u32 left_row) {
    u32 count = current_count(), first = selection / PG_CELLS * PG_CELLS;
    u32 pages = count ? (count - 1U) / PG_CELLS + 1U : 1U, page = selection / PG_CELLS;
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    char title[96];
    if (node) {
        const char *head = view == VIEW_GAMES && active_system != ports_system(&catalog)
                               ? pg_system(catalog_system_name(active_system), title, sizeof(title))
                               : pg_case(menu_node[node].label, title, sizeof(title), 0);
        (void)pg_text(&pg_mid, 40, 19, head, PG_INK, 420);
    }
    if (!count) {
        pg_middle(&pg_mid, 360, 190, view == VIEW_MENU ? "" : menu_word[WORD_LOADING], PG_FAINT,
                  600);
        return;
    }
    for (u32 i = first; i < first + PG_CELLS; i++)
        if (i != selection) pg_tile(i, i == left_row ? leaving : 0U);
    pg_tile(selection, lift); /* last, so it lies over its neighbours */
    if (pages > 1U) {
        (void)pg_text(&pg_big, 8, 194, "<", PG_FAINT, 30);
        (void)pg_text(&pg_big, 696, 194, ">", PG_FAINT, 30);
        u32 length = append_number(title, 0U, page + 1U);
        title[length++] = '/';
        length = append_number(title, length, pages);
        title[length] = 0;
        pg_middle(&pg_small, 250, 365, title, PG_FAINT, 120);
    }
}

/* One compartment filling the screen: a game before it starts, or a setting. */
static const struct pg_rect pg_stage = {24, 38, 672, 302};

static void pg_opened(void) {
    u32 item = item_on_row(selection), seed, scene;
    const char *name = item_name(item), *value, *note;
    char title[96];
    struct pg_rect in = {pg_stage.x + 4, pg_stage.y + 4, pg_stage.w - 8, pg_stage.h - 8};
    int plate;
    if (!name) return;
    scene = pg_scene_of(item, &seed);
    value = pg_value(item, &name);
    note = selected_note();
    if (!pg_again) {
        pg_round((struct pg_rect){pg_stage.x + 2, pg_stage.y + 5, pg_stage.w, pg_stage.h}, 24, 0U,
                 0U, 40U);
        pg_round(pg_stage, 24, 0xffffffU, 0xffffffU, 256U);
    }
    plate = value ? 126 : 74;
    sc_draw((struct pg_rect){in.x, in.y, in.w, value ? in.h - plate + 16 : in.h}, 20, scene,
            pg_scene_t, seed, item < ITEM_MEDIA ? (seed * 2654435761U >> 27) % 3U : 0U);
    sc.card = in;
    if (item < ITEM_MEDIA) (void)pg_picture(item, (struct pg_rect){180, 52, 360, 196});
    for (int row = in.y + in.h - plate; row < in.y + in.h; row++) {
        int from, to;
        sc_span(row, &from, &to);
        for (int x = from; x < to; x++) sc_put(x, row, value ? 0xffffffU : 0x1c2430U,
                                              value ? 236U : 168U);
    }
    if (value) {
        pg_middle(&pg_mid, 360, 232, pg_case(name, title, sizeof(title), 0), PG_FAINT, 600);
        pg_middle(&pg_big, 360, 274, pg_case(value, title, sizeof(title), 0), PG_INK, 540);
        if (selected_kind() == MENU_KIND_SETTING) {
            (void)pg_text(&pg_big, 56, 274, "<", PG_RING, 30);
            (void)pg_text(&pg_big, 644, 274, ">", PG_RING, 30);
        }
        if (note) pg_middle(&pg_small, 360, 314, pg_case(note, title, sizeof(title), 1), PG_FAINT, 620);
        return;
    }
    (void)pg_two_lines(&pg_big, 360, item < ITEM_MEDIA ? 290 : 298, 30,
                       pg_item_title(item, title, sizeof(title)), 0xffffffU, 620);
    if (item < ITEM_MEDIA)
        pg_middle(&pg_small, 360, 321,
                  pg_system(catalog_system_name(catalog_entry_system(item)), title, sizeof(title)),
                  0xffffffU, 400);
}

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

/* The whole screen as it stands, into pg_back. */
static void pg_scene(u32 lift, u32 leaving, u32 left_row) {
    pg_paper();
    if (view == VIEW_SEARCH) {
        pg_search();
        pg_footer_hints();
        return;
    }
    if (view == VIEW_ADD) pg_add();
    else if (view == VIEW_CHOICES) pg_choose();
    else if (pg_open) pg_opened();
    else pg_wall(lift, leaving, left_row);
    pg_foot();
    pg_footer_hints();
    pg_queued(pg_panel() || pg_open ? 362 : 358);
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

/* How far a movement has come, 0 to 256, quick at first. */
static u32 pg_eased(u64 now, u32 long_ms) {
    u32 t = (u32)(now - pg_at.started), left;
    if (!long_ms || t >= long_ms) return 256U;
    left = 256U - t * 256U / long_ms;
    return 256U - (left * left * left >> 16);
}

static u32 pg_length(void) {
    return pg_at.kind == PG_MOVE ? PG_MOVE_MS : pg_at.kind == PG_SLIDE ? PIGEON_SLIDE_MS
           : pg_at.kind == PG_STILL ? 0U : PIGEON_ZOOM_MS;
}

/* The frame of now: the finished screen, or a step of the way to it. */
static void pg_put(void) {
    static u32 line[PW] __attribute__((aligned(16)));
    u32 t = pg_eased(boot_ms(), pg_length()), wait = 0U;
    if (t >= 256U) pg_at.kind = PG_STILL;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &wait);
    BIRD_PROFILE_RECTANGLE(0, 0, PW, PH);
    if (pg_at.kind == PG_SLIDE) {
        /* The pages move side by side; the perch and what is under it stay. */
        int gone = (int)(t * PW / 256U), sign = pg_at.direction ? -1 : 1;
        for (int y = 0; y < PH; y++) {
            if (y < PG_GRID_TOP || y >= PG_GRID_END) {
                pg_row_out(y, pg_back + (u32)y * PW);
                continue;
            }
            for (int x = 0; x < PW; x++) {
                int was = x + sign * gone;
                line[x] = was >= 0 && was < PW ? pg_from[y * PW + was]
                                               : pg_back[y * PW + was - sign * PW];
            }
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
            if (y < y0 || y >= y0 + h) {
                pg_row_out(y, under);
                continue;
            }
            int dy = y - y0 < radius ? y - y0 : y0 + h - 1 - y < radius ? y0 + h - 1 - y : -1;
            int inset = dy < 0 ? 0
                : radius - (int)pg_root((u32)(radius * radius - (radius - dy) * (radius - dy)));
            const u32 *source = small + ((u32)(y - y0) * step_y >> 16) * PW;
            for (int x = 0; x < PW; x++) line[x] = under[x];
            for (int x = x0 + inset; x < x0 + w - inset; x++)
                line[x] = source[(u32)(x - x0) * step_x >> 16];
            pg_row_out(y, line);
        }
    } else {
        for (int y = 0; y < PH; y++) pg_row_out(y, pg_back + (u32)y * PW);
    }
    framebuffer_barrier();
}

/* A new frame after anything changed: what kind of movement leads to it. 0:
 * this framebuffer is not the handheld's, and the plain menu draws itself. */
static int pg_opens(void);

static int look_frame(void) {
    u32 code, depth;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    pg_read_clock();
    /* Gone elsewhere: the open compartment closes by itself. */
    if (pg_open && (pg_code() != pg_open_code || selection != pg_open_row)) pg_open = 0;
    /* Back from a game: its compartment is still open, so one A plays again. */
    if (!pg_shown && PIGEON_PREVIEW && view != VIEW_MENU && !pg_panel() &&
        item_on_row(selection) < ITEM_NODE && pg_opens()) {
        pg_open = 1;
        pg_open_code = pg_code();
        pg_open_row = selection;
    }
    code = pg_code();
    depth = pg_depth();
    if (pg_shown && (code != pg_at.code || depth != pg_at.depth ||
                     selection / PG_CELLS != pg_at.row / PG_CELLS)) {
        for (u32 i = 0U; i < PW * PH; i++) pg_from[i] = pg_back[i];
        if (code == pg_at.code && depth == pg_at.depth) {
            u32 pages = (current_count() + PG_CELLS - 1U) / PG_CELLS;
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
    } else if (pg_shown && selection != pg_at.row && !pg_open && !pg_panel()) {
        pg_at.from_row = pg_at.row;
        pg_at.kind = PG_MOVE;
        pg_at.started = now - PG_FRAME_MS;
    }
#ifdef LOOK_ANIMATE_AFTER_APPS
    if (!look_may_animate()) pg_at.kind = PG_STILL;
#endif
    if (code != pg_at.code || selection != pg_at.row || (u32)pg_open != pg_at.open)
        pg_scene_t = 0U, pg_scene_last = 0U;
    if (!pg_shown) pg_input_ms = now;
    pg_at.code = code, pg_at.depth = depth, pg_at.row = selection, pg_at.open = (u32)pg_open;
    if (pg_at.kind == PG_MOVE) {
        u32 t = pg_eased(now, PG_MOVE_MS);
        pg_scene(t, 256U - t, pg_at.from_row);
    } else {
        pg_scene(256U, 0U, 0U);
    }
    pg_put();
    pg_shown = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the paper and the perch. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1; /* the whole wall follows at once */
    pg_paper();
    pg_round((struct pg_rect){24, 376, 672, 3}, 1, 0xc3c8ceU, 0xc3c8ceU, 256U);
    pg_icon(262, 406, PI_BIRD, 38, PG_INK, 256U);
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
    if (pg_open) /* holds still: only a setting takes left and right */
        return code == BTN_DPAD_UP || code == BTN_DPAD_DOWN || code == H700_BTN_TL ||
               code == H700_BTN_TR || code == H700_BTN_TL2 || code == H700_BTN_TR2 ||
               ((code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) &&
                selected_kind() != MENU_KIND_SETTING);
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
    if (pg_open) {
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
    return now - pg_input_ms < PIGEON_SCENE_MS;
}

/* Only the chosen compartment is drawn again, and only its rows copied. */
static void pg_play(void) {
    struct pg_rect at = pg_open ? pg_stage : pg_cell(selection);
    u32 wait = 0U;
    pg_again = 1;
    if (pg_open) {
        pg_opened();
        pg_queued(362);
    } else {
        pg_tile(selection, 256U);
        pg_queued(358);
    }
    pg_again = 0;
    at.x -= 7, at.y -= 5, at.w += 14, at.h += 10;
    if (at.x < 0) at.x = 0;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &wait);
    BIRD_PROFILE_RECTANGLE(at.x, at.y, at.w, at.h);
    for (int y = at.y; y < at.y + at.h && y < PH; y++) {
        volatile u32 *out = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        for (int x = at.x; x < at.x + at.w && x < PW; x++) out[x] = pg_back[y * PW + x];
    }
    framebuffer_barrier();
}

static int pg_awake(void) { return pg_shown && !saver && !menu_dim_level; }

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 wait;
    if (!pg_awake()) return timeout_ms;
    timeout_ms = look_hold_timeout(boot_ms(), timeout_ms);
    if (pg_at.kind != PG_STILL) wait = PG_FRAME_MS;
    else if (pg_playing(boot_ms())) {
        u64 now = boot_ms();
        wait = pg_scene_next > now ? pg_scene_next - now : 0U;
    } else wait = (u64)(61 - pg_seconds() % 60) * 1000UL; /* the clock */
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    if (!pg_awake()) return;
    (void)look_hold_over(boot_ms());
    if (pg_at.kind == PG_MOVE) {
        u32 t = pg_eased(boot_ms(), PG_MOVE_MS);
        pg_scene(t, 256U - t, pg_at.from_row);
        pg_put();
    } else if (pg_at.kind != PG_STILL) {
        pg_put();
    } else if (pg_playing(boot_ms()) && boot_ms() >= pg_scene_next) {
        u64 now = boot_ms();
        /* Its clock stops with it, so it goes on from where it was. */
        pg_scene_t += !pg_scene_last ? PG_SCENE_FRAME_MS
                      : now - pg_scene_last < 100U ? (u32)(now - pg_scene_last) : 100U;
        pg_scene_last = now;
        pg_scene_next = now + PG_SCENE_FRAME_MS;
        pg_play();
    } else {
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
