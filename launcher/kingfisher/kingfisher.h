/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Kingfisher: a look for the menu (launcher/bird-look.h, apps/kingfisher/README.md).
 * An aquarium in the glossy style of the mid-2000s: nine glass tiles in bright
 * water, a lens of glass that slides from one to the next, bubbles, and a tile
 * that A pops open into its list. The idea of an aero menu in water comes from
 * diinki-aero (github.com/diinki/diinki-aero, MIT); the drawing and code here
 * are our own and none of its code or art is used.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file draws, and gives Home's grid its D-pad. Part
 * of bird-launcher.c, which includes it after bird-menu-extras.h.
 *
 * The glass is made ahead, not blended each frame. Two still scenes are kept:
 * Home with its tiles, and the list that is open. What moves (the lens, a glint,
 * the bubbles) is laid over a copy of the few rows it covers, and A and B only
 * copy a growing or shrinking rectangle of a finished scene. A press is drawn at
 * once with the first step in it, every movement ends within two seconds, and
 * then nothing wakes the processor.
 *
 * -DKINGFISHER_MOTION=0       nothing moves
 * -DLOOK_ANIMATE_AFTER_APPS   nothing moves before applications are ready
 * Both exist to be measured against the plain build. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* for the clock */

#ifndef KINGFISHER_MOTION
#define KINGFISHER_MOTION 1
#endif

#define KF_W 720
#define KF_H 480
#define KF_STRIP 96          /* rows laid over at a time */
#define KF_COLS 3
#define KF_CELLS 9
#define KF_TILE_W 204
#define KF_TILE_H 118
#define KF_GRID_X 36
#define KF_GRID_Y 48
#define KF_STEP_X 222
#define KF_STEP_Y 130
#define KF_PANE_X 20
#define KF_PANE_Y 12
#define KF_PANE_W 680
#define KF_PANE_H 428
#define KF_ROWS_TOP 92       /* above the first row */
#define KF_HINT_Y 460
#define KF_LENS_MS 16U
#define KF_BUBBLE_MS 33U
#define KF_POP_MS 170U
#define KF_GLINT_MS 280U
#define KF_BUBBLES_MAX 14

#define KF_INK 0x0b2f4eU     /* letters on the glass */
#define KF_MUTED 0x3f6b87U
#define KF_DIM 0x86a3b6U
#define KF_WHITE 0xffffffU
#define KF_AQUA 0x12a5e8U
#define KF_ORANGE 0xd9620aU  /* a button's letter on the glass */
#define KF_GOLD 0xffc23cU    /* the kingfisher's breast */

struct kf_rect { int x, y, w, h; };

static u32 kf_home[KF_W * KF_H] __attribute__((aligned(4096)));
static u32 kf_blank[KF_W * KF_H] __attribute__((aligned(4096))); /* the empty pane */
static u32 kf_page[KF_W * KF_H] __attribute__((aligned(4096)));
static u32 kf_strip[KF_W * KF_STRIP] __attribute__((aligned(4096)));

/* Where the drawing goes: a whole scene (kf_top 0) or the strip. Only the box
 * may be written. */
static struct {
    char zone[64];
    u8 known, twelve;
} kf_clock;

static u32 *kf_to = kf_home;
static int kf_top, kf_x0, kf_x1 = KF_W, kf_y0, kf_y1 = KF_H;

/* ---- pixels ---- */

static inline u32 *kf_line(int y) { return kf_to + (long)(y - kf_top) * KF_W; }

typedef u8 kf_two __attribute__((vector_size(8), aligned(4), may_alias));
typedef u16 kf_wide __attribute__((vector_size(16)));

static inline u32 kf_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void kf_clip(int x0, int y0, int x1, int y1) {
    kf_x0 = x0 < 0 ? 0 : x0;
    kf_y0 = y0 < 0 ? 0 : y0;
    kf_x1 = x1 > KF_W ? KF_W : x1;
    kf_y1 = y1 > KF_H ? KF_H : y1;
}

/* One row of one colour, laid over at share/256. */
static void kf_span(int y, int x0, int x1, u32 tone, u32 share) {
    if (y < kf_y0 || y >= kf_y1 || !share) return;
    if (x0 < kf_x0) x0 = kf_x0;
    if (x1 > kf_x1) x1 = kf_x1;
    if (x0 >= x1) return;
    u32 *out = kf_line(y);
    if (share >= 256U) {
        u64 pair = (u64)tone << 32 | tone;
        xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
        if (x0 & 1) out[x0++] = tone;
        for (; x0 + 3 < x1; x0 += 4) *(xrgb_quad *)(out + x0) = quad;
        for (; x0 + 1 < x1; x0 += 2) *(u64 *)(out + x0) = pair;
        if (x0 < x1) out[x0] = tone;
        return;
    }
    /* Two pixels at a time, channel by channel: the glass is mostly this. */
    u16 keep = (u16)(256U - share);
    u16 b = (u16)((tone & 255U) * share), g = (u16)((tone >> 8 & 255U) * share);
    u16 r = (u16)((tone >> 16 & 255U) * share);
    kf_wide add = {b, g, r, 0, b, g, r, 0};
    typedef u8 kf_four __attribute__((vector_size(16), aligned(4), may_alias));
    for (; x0 + 3 < x1; x0 += 4) {
        kf_four *at = (kf_four *)(out + x0);
        kf_four raw = *at;
        kf_two lo = __builtin_shufflevector(raw, raw, 0,1,2,3,4,5,6,7);
        kf_two hi = __builtin_shufflevector(raw, raw, 8,9,10,11,12,13,14,15);
        kf_wide a = __builtin_convertvector(lo, kf_wide);
        kf_wide b = __builtin_convertvector(hi, kf_wide);
        lo = __builtin_convertvector((a * keep + add) >> 8, kf_two);
        hi = __builtin_convertvector((b * keep + add) >> 8, kf_two);
        *at = __builtin_shufflevector(lo, hi, 0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15);
    }
    for (; x0 + 1 < x1; x0 += 2) {
        kf_two *at = (kf_two *)(out + x0);
        kf_wide under = __builtin_convertvector(*at, kf_wide);
        *at = __builtin_convertvector((under * keep + add) >> 8, kf_two);
    }
    if (x0 < x1) out[x0] = kf_mix(out[x0], tone, share);
}

static void kf_blend(int x, int y, int width, int height, u32 tone, u32 share) {
    for (int row = 0; row < height; row++) kf_span(y + row, x, x + width, tone, share);
}

/* A mask in one colour. */
static void kf_mask(int x, int y, const u8 *mask, int width, int height, u32 tone, u32 alpha) {
    int left = x < kf_x0 ? kf_x0 - x : 0, right = x + width > kf_x1 ? kf_x1 - x : width;
    int top = y < kf_y0 ? kf_y0 - y : 0, bottom = y + height > kf_y1 ? kf_y1 - y : height;
    for (int row = top; row < bottom; row++) {
        u32 *out = kf_line(y + row);
        const u8 *from = mask + row * width;
        for (int column = left; column < right; column++) {
            u32 a = from[column];
            if (!a) continue;
            out[x + column] = kf_mix(out[x + column], tone, (a + (a >> 7)) * alpha >> 8);
        }
    }
}

static u32 kf_root(u64 value) {
#if defined(__clang__)
    /* Corners are within the original 32-bit radicand domain, exactly
     * representable as double. Correct nearest sqrt to the integer floor. */
    if (value <= 0xffffffffULL) {
        u64 q = (u64)__builtin_elementwise_sqrt((double)value);
        if (q * q > value) q--;
        if ((q + 1U) * (q + 1U) <= value) q++;
        return (u32)q;
    }
#endif
    u64 root = 0U;
    for (u64 bit = 1ULL << 30; bit; bit >>= 2) {
        if (value >= root + bit) {
            value -= root + bit;
            root = (root >> 1) + bit;
        } else {
            root >>= 1;
        }
    }
    return (u32)root;
}

/* How far in from the side, in 1/256 of a pixel, a round corner of radius r is
 * at row `row` of a shape `height` rows tall. */
static int kf_inset(int row, int height, int r) {
    int dy = row < r ? r - row : row >= height - r ? row - (height - r) + 1 : 0;
    if (!dy) return 0;
    u64 rr = (u64)r << 8, y = (u64)dy * 256U - 128U;
    return (int)(rr - kf_root(rr * rr - y * y));
}

/* One row of a rounded shape, its two end pixels partly covered. */
static void kf_row_span(int y, int x0, int x1, int inset, u32 tone, u32 share) {
    int whole = inset >> 8, part = 256 - (inset & 255);
    u32 edge = share * (u32)part >> 8;
    if (x1 - x0 <= 2 * whole + 1) return;
    if (part == 256) {
        kf_span(y, x0 + whole, x1 - whole, tone, share);
        return;
    }
    kf_span(y, x0 + whole, x0 + whole + 1, tone, edge);
    kf_span(y, x1 - whole - 1, x1 - whole, tone, edge);
    kf_span(y, x0 + whole + 1, x1 - whole - 1, tone, share);
}

/* A rounded pane of glass, its colour and strength running from top to bottom. */
static void kf_round(int x, int y, int w, int h, int r, u32 top, u32 bottom, int a_top,
                     int a_bottom) {
    if (r > h / 2) r = h / 2;
    for (int row = 0; row < h; row++) {
        if (y + row < kf_y0 || y + row >= kf_y1) continue;
        u32 t = h > 1 ? (u32)row * 256U / (u32)(h - 1) : 0U;
        kf_row_span(y + row, x, x + w, kf_inset(row, h, r), top == bottom ? top : kf_mix(top, bottom, t),
                    (u32)(a_top + (a_bottom - a_top) * (int)t / 256));
    }
}

/* Its bright edge, `thick` pixels wide. */
static void kf_rim(int x, int y, int w, int h, int r, int thick, u32 tone, u32 share) {
    if (r > h / 2) r = h / 2;
    for (int row = 0; row < h; row++) {
        if (y + row < kf_y0 || y + row >= kf_y1) continue;
        int out = kf_inset(row, h, r);
        if (row < thick || row >= h - thick) {
            kf_row_span(y + row, x, x + w, out, tone, share);
            continue;
        }
        int in = thick * 256 + kf_inset(row - thick, h - 2 * thick, r > thick ? r - thick : 0);
        int a = out >> 8, b = (in + 255) >> 8;
        u32 edge = share * (u32)(256 - (out & 255)) >> 8;
        if (!(out & 255) && b > a && 2 * b <= w) {
            kf_span(y + row, x + a, x + b, tone, share);
            kf_span(y + row, x + w - b, x + w - a, tone, share);
            continue;
        }
        kf_span(y + row, x + a, x + a + 1, tone, edge);
        kf_span(y + row, x + w - a - 1, x + w - a, tone, edge);
        kf_span(y + row, x + a + 1, x + b, tone, share);
        kf_span(y + row, x + w - b, x + w - a - 1, tone, share);
    }
}

/* ---- the water ---- */

/* A triangle wave with rounded turns, -256..256, period 1024. */
static int kf_wave(int at) {
    int p = at & 1023, half = p & 511;
    int y = half * (512 - half) >> 8;
    return p < 512 ? y : -y;
}

/* The water the person chose (Settings > Appearance > Theme): 0 lagoon,
 * 1 midnight, 2 sunset. */
static u32 kf_depth(int y, int odd) {
    static const u32 waters[3][5] = {
        {0xbdf0ff, 0x52c4f2, 0x1784cf, 0x0b5594, 0x0a4a7a},
        {0x3d5f9e, 0x243f78, 0x132650, 0x0a1632, 0x070f24},
        {0xffdfae, 0xf4906c, 0xb04a82, 0x582a72, 0x33195a},
    };
    const u32 *stop = waters[look_theme < 3U ? look_theme : 0U];
    static const int at[5] = {0, 90, 260, 410, KF_H};
    int i = y < at[1] ? 0 : y < at[2] ? 1 : y < at[3] ? 2 : 3;
    u32 share = (u32)(y - at[i]) * 4096U / (u32)(at[i + 1] - at[i]);
    u32 tone = 0U;
    for (u32 shift = 0U; shift < 24U; shift += 8U) {
        u32 from = stop[i] >> shift & 255U, to = stop[i + 1] >> shift & 255U;
        u32 value = (from * (4096U - share) + to * share + (odd ? 3072U : 1024U)) >> 12;
        tone |= (value > 255U ? 255U : value) << shift;
    }
    return tone;
}

static void kf_bubble_at(int x, int y, u32 size, u32 alpha) {
    const u8 *mask = size == 0U ? kf_bubble_0 : size == 1U ? kf_bubble_1 : kf_bubble_2;
    int wide = size == 0U ? KF_BUBBLE_0 : size == 1U ? KF_BUBBLE_1 : KF_BUBBLE_2;
    kf_mask(x, y, mask, wide, wide, KF_WHITE, alpha);
}

/* A water ray has only two alternating colors on a row. */
static void kf_pair_span(u32 *out, int x0, int x1, u32 even, u32 odd) {
    if (x0 < kf_x0) x0 = kf_x0;
    if (x1 > kf_x1) x1 = kf_x1;
    if (x0 >= x1) return;
    u64 pair = (u64)odd << 32 | even;
    xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
    if (x0 & 1) out[x0++] = odd;
    for (; x0 + 3 < x1; x0 += 4) *(xrgb_quad *)(out + x0) = quad;
    for (; x0 + 1 < x1; x0 += 2) *(u64 *)(out + x0) = pair;
    if (x0 < x1) out[x0] = even;
}

/* The tank, inside the box. Computed, not kept. */
static void kf_water(void) {
    static const struct { short x, wide, lean; u8 light; } ray[] = {
        {60, 46, 120, 34}, {190, 24, 150, 26}, {330, 70, 170, 22}, {520, 30, 200, 30},
        {600, 58, 220, 20},
    };
    static const struct { short x, y; u8 size; } still[] = {
        {12, 300, 1}, {24, 262, 0}, {8, 196, 0}, {702, 352, 1}, {694, 318, 0}, {708, 120, 2},
        {690, 92, 0}, {6, 40, 1}, {352, 432, 0}, {366, 446, 0}, {700, 420, 0},
    };
    static const struct { short x, tall, phase; u32 tone; } weed[] = {
        {6, 150, 0, 0x2fae5b},   {20, 92, 300, 0x58cf6a},  {34, 120, 620, 0x1f8f52},
        {668, 100, 120, 0x4cc766}, {686, 168, 500, 0x239a55}, {706, 112, 800, 0x66d474},
        {150, 40, 200, 0x3dbb60},  {560, 52, 700, 0x3dbb60},
    };
    for (int y = kf_y0; y < kf_y1; y++) {
        u32 *out = kf_line(y);
        u32 even = kf_depth(y, y & 1), odd = kf_depth(y, !(y & 1));
        u64 pair = (u64)odd << 32 | even;
        xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
        int x = kf_x0 & ~1;
        for (; x + 7 < kf_x1; x += 8) {
            *(xrgb_quad *)(out + x) = quad;
            *(xrgb_quad *)(out + x + 4) = quad;
        }
        for (; x < kf_x1; x += 2) *(u64 *)(out + x) = pair;
        if (y >= 380) continue;
        /* Disjoint rays each blend the same two row colors once, and
         * twice in the middle. Keep the original two blends, not a
         * combined alpha; fall back if a later ray overlaps one before. */
        int previous_end = -1;
        for (u32 i = 0U; i < sizeof(ray) / sizeof(ray[0]); i++) {
            u32 light = (u32)ray[i].light * (u32)(380 - y) / 380U;
            int x = ray[i].x + y * ray[i].lean / 512, wide = ray[i].wide + y / 8;
            if (!light) continue;
            if (x < previous_end) {
                kf_span(y, x, x + wide, KF_WHITE, light);
                kf_span(y, x + wide / 4, x + wide * 3 / 4, KF_WHITE, light);
            } else {
                u32 a = kf_mix(even, KF_WHITE, light), b = kf_mix(odd, KF_WHITE, light);
                kf_pair_span(out, x, x + wide, a, b);
                kf_pair_span(out, x + wide / 4, x + wide * 3 / 4,
                             kf_mix(a, KF_WHITE, light), kf_mix(b, KF_WHITE, light));
            }
            if (x + wide > previous_end) previous_end = x + wide;
        }
    }
    /* Weeds. */
    for (u32 i = 0U; i < sizeof(weed) / sizeof(weed[0]); i++)
        for (int up = 0; up < weed[i].tall; up++) {
            int y = KF_H - 24 - up;
            if (y < kf_y0 || y >= kf_y1) continue;
            int wide = 3 + (weed[i].tall - up) * 9 / weed[i].tall;
            int x = weed[i].x + kf_wave(weed[i].phase + up * 9) * (up + 20) / 2600;
            kf_span(y, x, x + wide, weed[i].tone, 225U);
            kf_span(y, x + 1, x + 2, KF_WHITE, 60U);
        }
    /* Sand, in two soft dunes. A column shares the same depth ramp. */
    u32 sand[34];
    for (u32 depth = 0; depth < 34; depth++)
        sand[depth] = look_theme == 1U
            ? (depth < 3 ? 0x8d93b8U : kf_mix(0x5c6288U, 0x363b59U, depth * 8U))
            : depth < 3 ? 0xfff1c4U : kf_mix(0xe9d59aU, 0xb89c67U, depth * 8U);
    for (int x = kf_x0 & ~3; x < kf_x1; x += 4) {
        int top = KF_H - 26 + kf_wave(x * 3 + 100) * 7 / 256;
        int left = x < kf_x0 ? kf_x0 : x, right = x + 4 < kf_x1 ? x + 4 : kf_x1;
        int first = top < kf_y0 ? kf_y0 : top;
        for (int y = first; y < kf_y1; y++) {
            u32 tone = sand[y - top];
            u32 *out = kf_line(y);
            for (int px = left; px < right; px++) out[px] = tone;
        }
    }
    for (u32 i = 0U; i < sizeof(still) / sizeof(still[0]); i++)
        kf_bubble_at(still[i].x, still[i].y, still[i].size, 190U);
}

/* ---- letters ---- */

struct kf_font {
    const struct kf_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct kf_font kf_big = {kf_big_glyphs, kf_big_bits, KF_BIG_ASCENT, 4};
static const struct kf_font kf_mid = {kf_mid_glyphs, kf_mid_bits, KF_MID_ASCENT, 2};
static const struct kf_font kf_small = {kf_small_glyphs, kf_small_bits, KF_SMALL_ASCENT, 1};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int kf_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct kf_glyph *kf_next_glyph(const struct kf_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 code = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    int took = 1;
    for (; took <= more; took++) {
        if ((s[took] & 0xc0) != 0x80) {
            code = '?', took = 1;
            break;
        }
        code = code << 6 | (u32)(s[took] & 0x3f);
    }
    *text += took;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U
                         : code >= 160U && code < 256U ? code - 160U + 95U
                         : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32)];
}

static int kf_width(const struct kf_font *font, const char *text) {
    int width = 0;
    if (kf_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += kf_next_glyph(font, &text)->advance;
    return width;
}

/* From x, the middle of the letters at y. Cuts with three dots what would pass
 * limit. Returns where it ended. */
static int kf_text(const struct kf_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int middle = font->ascent * 62 / 100;
    int end = x + limit, pen = x;
    if (!alpha || limit <= 0) return x;
    if (kf_coded(text)) {
        int half = 4 * font->old_scale;
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - half < kf_y0 || y + half >= kf_y1) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale,
                          kf_mix(KF_INK, tone, alpha), fits);
        return x + kf_width(font, text);
    }
    text = look_said(text);
    int cut = kf_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct kf_glyph *g = kf_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        kf_mask(pen + g->left, y + g->top - middle, font->bits + g->at, g->width, g->height,
                tone, alpha);
        pen += g->advance;
    }
    if (cut) pen = kf_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

static void kf_centred(const struct kf_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = kf_width(font, text);
    if (width > limit) width = limit;
    (void)kf_text(font, x - width / 2, y, text, tone, alpha, width);
}

static void kf_right(const struct kf_font *font, int x, int y, const char *text,
                     u32 tone, u32 alpha) {
    (void)kf_text(font, x - kf_width(font, text), y, text, tone, alpha, kf_width(font, text));
}

/* The menu's words are capitals. Here they are written as a title is. */
static const char *kf_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (kf_coded(label)) return label;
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
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') ||
                (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *kf_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (kf_coded(name)) return name;
    for (const char *at = name; *at; at++)
        if (*at >= 'a' && *at <= 'z') return name;
    for (; name[length] && length + 1U < size; length++) out[length] = name[length];
    out[length] = 0;
    while (word < length) {
        u32 end = word;
        int roman = 1;
        while (end < length && out[end] != ' ') {
            char c = out[end];
            if (c != 'I' && c != 'V' && c != 'X') roman = 0;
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

static const char *kf_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return kf_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        /* "GAME BOY" is words and "SNES" is not. */
        for (const char *at = name; *at; at++)
            if (*at == ' ') return kf_name(name, out, size);
        return name;
    }
    return kf_name(name, out, size);
}

/* A row's name, and its value if it is a setting or a figure. */
static const char *kf_row(u32 item, char *out, u32 size, const char **value, int *changes) {
    const char *name = item_name(item);
    char plain[96];
    *value = 0;
    *changes = 0;
    if (!name) return 0;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) {
            const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                               : info_text[node->target];
            u64 length = string_length(node->label);
            if (text[0] && length < string_length(text) && length < sizeof(plain)) {
                for (u64 i = 0U; i < length; i++) plain[i] = node->label[i];
                plain[length] = 0;
                *value = text + length;
                while (**value == ':' || **value == ' ') (*value)++;
                *changes = node->kind == MENU_KIND_SETTING;
                const char *shown = kf_case(plain, out, size, 0);
                if (shown != out) (void)append_text(out, 0U, shown);
                return out;
            }
        }
    }
    return kf_title(item, name, out, size);
}

/* ---- the time and the battery ---- */

struct kf_date { u32 year, hour, minute; };

/* Days since 1970 to a year (H. Hinnant's civil_from_days), and the time. */
static struct kf_date kf_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct kf_date date;
    date.year = (u32)(yoe + era * 400 + (mp < 10 ? 0 : 1));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long kf_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long kf_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = kf_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? kf_days((long)year + 1, 1, 1) : kf_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long kf_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = kf_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = kf_date_of(utc + rule->std * 60L).year;
    start = kf_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = kf_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void kf_read_clock(void) {
    char text[1024];
    long count;
    if (kf_clock.known || !look_may_animate()) return;
    kf_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(kf_clock.zone) && line[5 + n] > ' ') {
                kf_clock.zone[n] = line[5 + n];
                n++;
            }
            kf_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) kf_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}


/* ---- letters with a shadow, for white on water ---- */

static void kf_lit(const struct kf_font *font, int x, int y, const char *text, u32 alpha,
                   int limit) {
    int width = kf_width(font, text);
    if (width > limit) width = limit;
    if (!kf_coded(text)) (void)kf_text(font, x - width / 2, y + 2, text, 0x04304fU, alpha * 5U / 8U, width);
    (void)kf_text(font, x - width / 2, y, text, KF_WHITE, alpha, width);
}

/* ---- the roots and their icons ---- */

/* 0 to 8 the roots with tiles, then favorites and collections, 11 for others. */
static u32 kf_icon_of(u32 node) {
    while (node && node < MENU_NODE_COUNT && menu_node[node].parent)
        node = menu_node[node].parent;
    u32 first = menu_node[0].first;
    if (!node || node < first || node - first >= KF_ICONS - 1) return KF_ICONS - 1;
    return node - first;
}

static u32 kf_tone_of(u32 icon) {
    static const u32 tone[KF_ICONS] = {
        0x0f9df5, 0x8b62f0, 0x2fb457, 0xf4713f, 0xee4f98, 0x06ab9d, 0xf2a20f, 0x5883b0, 0xe8485c,
        0xe9b21c, 0x3f82e6, 0x22b4d4,
    };
    return tone[icon];
}

/* A jewel of glass: what a tile and a list's badge are made of. */
static void kf_jewel(int x, int y, int w, int h, int r, u32 tone) {
    u32 light = kf_mix(tone, KF_WHITE, 70U), deep = kf_mix(tone, 0x00162eU, 70U);
    /* The shadow, only where the glass does not cover it. */
    int top = kf_y0;
    if (kf_y0 < y + h - r) kf_y0 = y + h - r;
    kf_round(x + 3, y + 7, w - 2, h, r, 0x002442U, 0x002442U, 46, 46);
    kf_round(x + 1, y + 3, w, h, r, 0x002442U, 0x002442U, 30, 30);
    kf_y0 = top;
    kf_round(x, y, w, h, r, light, deep, 228, 244);
    /* Light caught at the top, and thrown back from the bottom. */
    kf_round(x + 4, y + 3, w - 8, h * 43 / 100, r - 4, KF_WHITE, KF_WHITE, 158, 34);
    kf_round(x + w / 12, y + h - h / 5, w - w / 6, h / 6, h / 12, KF_WHITE, KF_WHITE, 0, 74);
    kf_rim(x, y, w, h, r, 1, KF_WHITE, 176U);
}

/* ---- Home ---- */

static int kf_at_home(void) { return view == VIEW_MENU && !menu_page; }

static struct kf_rect kf_tile(u32 cell) {
    struct kf_rect r = {KF_GRID_X + (int)(cell % KF_COLS) * KF_STEP_X,
                        KF_GRID_Y + (int)(cell / KF_COLS) * KF_STEP_Y, KF_TILE_W, KF_TILE_H};
    return r;
}

#define COVER_PIX 64U
#define COVER_SLOTS 12U
#include "../bird-covers.h"
static u32 kf_covers; /* how many were read: the tiles are drawn again */

static void kf_home_tile(u32 row, u32 cell) {
    struct kf_rect at = kf_tile(cell);
    char title[96], value_case[64];
    const char *value = 0;
    int changes = 0, muted = row_is_muted(row);
    u32 item = item_on_row(row);
    const char *name = kf_row(item, title, sizeof(title), &value, &changes);
    if (!name) return;
    u32 node = item & ITEM_INDEX;
    u32 icon = item >= ITEM_NODE && item < ITEM_SYSTEM ? kf_icon_of(node) : KF_ICONS - 1U;
    u32 tone = muted ? 0x6f8fa6U : kf_tone_of(icon);
    u32 alpha = muted ? 160U : 256U;
    kf_jewel(at.x, at.y, at.w, at.h, 20, tone);
    int cx = at.x + at.w / 2, iy = at.y + (value ? 8 : 16);
    const u32 *cover = cover_of(item);
    if (cover) {
        cover_put(kf_line(0), KF_W, kf_x0, kf_y0, kf_x1, kf_y1, cx - (int)COVER_PIX / 2, at.y + 8,
                  12, cover);
    } else {
        kf_mask(cx - KF_ICON / 2 + 2, iy + 3, kf_icons + icon * (KF_ICON * KF_ICON), KF_ICON,
                KF_ICON, 0x04304fU, 110U);
        kf_mask(cx - KF_ICON / 2, iy, kf_icons + icon * (KF_ICON * KF_ICON), KF_ICON, KF_ICON,
                KF_WHITE, alpha);
    }
    kf_lit(&kf_mid, cx, at.y + (value ? 78 : 94), name, alpha, at.w - 16);
    if (value)
        kf_lit(&kf_small, cx, at.y + 101, kf_case(value, value_case, sizeof(value_case), 0),
               alpha, at.w - 16);
}

/* A small dark capsule, for words that lie on the water. */
static void kf_capsule(int x, int y, int w, int h) {
    kf_round(x, y - h / 2, w, h, h / 2, 0x05345aU, 0x05345aU, 120, 150);
    kf_rim(x, y - h / 2, w, h, h / 2, 1, KF_WHITE, 80U);
}

/* The clock and the battery, ending at x. Not redrawn by themselves: nothing
 * wakes for them. */
BAR_PUT(kingfisher_mark_put, kf_blend(x, y, 1, 1, colour, share))
static void kf_no_put(int x, int y, const u8 *mask, int w, int h, u32 colour) { (void)x, (void)y, (void)mask, (void)w, (void)h, (void)colour; }

/* Returns the left end. Without draw it only measures. */
static int kf_status(int end, int y, u32 ink, u32 quiet, int draw) {
    struct timespec now = {0, 0};
    char text[16];
    u32 length;
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    struct kf_date date = kf_date_of((long)now.sec + kf_offset((long)now.sec));
    if (kf_clock.twelve) date.hour = date.hour % 12U ? date.hour % 12U : 12U;
    length = append_number(text, 0U, date.hour);
    text[length++] = ':';
    if (date.minute < 10U) text[length++] = '0';
    length = append_number(text, length, date.minute);
    text[length] = 0;
    if (battery_percent >= 0 && battery_percent <= 100 && (bar_battery_percent() || bar_battery_icon())) {
        u32 tone = charging_state == 1 ? 0x17c964U : battery_percent <= 15 ? 0xff5a36U : ink;
        if (bar_battery_icon()) {
            int x = end - 24;
            if (draw) {
                kf_rim(x, y - 6, 22, 12, 2, 1, ink, 256U);
                kf_blend(x + 22, y - 3, 2, 6, ink, 256U);
                kf_blend(x + 2, y - 4, (battery_percent * 18 + 99) / 100, 8, tone, 256U);
            }
            end = x - 6;
        }
        if (bar_battery_percent()) {
            char percent[8];
            u32 n = append_number(percent, 0U, (u32)battery_percent);
            percent[n++] = '%';
            percent[n] = 0;
            end -= kf_width(&kf_small, percent);
            if (draw) (void)kf_text(&kf_small, end, y, percent, tone, 256U, 80);
        }
        end -= 14;
    }
    end = draw_bar_smooth(draw ? kingfisher_mark_put : kf_no_put, end + 4, y - 9, ink, BAR_BOLD) - 8;
    if (!bar_clock()) return end + 8;
    end -= kf_width(&kf_small, text);
    if (draw) (void)kf_text(&kf_small, end, y, text, quiet, 256U, 80);
    return end;
}

static void kf_dot(int x, int y, int w, int h, u32 tone) { kf_blend(x, y, w, h, tone, 256U); }
/* A button in a little orb, and its word after it. Draws if alpha. Returns how
 * wide it is. */
static int kf_hint(int x, int y, const char *button, const char *word, u32 alpha) {
    char title[48];
    const char *name = kf_case(word, title, sizeof(title), 1);
    int width = 26 + kf_width(&kf_small, name);
    if (alpha) {
        u32 tone = button[0] == 'A' ? 0x2fb457U : button[0] == 'B' ? 0xf29a0fU
                   : button[0] == 'Y' ? 0x8b62f0U : 0x0f9df5U;
        tone = bird_key_fill(button, tone);
        kf_round(x, y - 10, 20, 20, 10, kf_mix(tone, KF_WHITE, 90U), tone, 256, 256);
        kf_round(x + 4, y - 9, 12, 7, 3, KF_WHITE, KF_WHITE, 150, 20);
        (void)kf_text(&kf_small, x + 10 - kf_width(&kf_small, button) / 2, y, bird_key_mark(button), KF_WHITE,
                      256U, 20);
        bird_key_over(button, x + 10, y, 20, KF_WHITE, kf_dot);
        (void)kf_text(&kf_small, x + 26, y, name, KF_WHITE, alpha, width);
    }
    return width;
}

/* What is queued, or what the menu has to say about the row. 0: nothing. */
static const char *kf_note(char *out, u32 size) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char head[48], name[96];
        const char *first = kf_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                  ? WORD_REPLACE : WORD_QUEUED],
                                    head, sizeof(head), 0);
        const char *second = kf_name(pending_launch_name(&pending_launch), name, sizeof(name));
        u32 length = 0U;
        for (; *first && length + 3U < size; first++) out[length++] = *first;
        out[length++] = ' ';
        out[length++] = ' ';
        for (; *second && length + 1U < size; second++) out[length++] = *second;
        out[length] = 0;
        return out;
    }
    const char *note = selected_note();
    return note ? kf_case(note, out, size, 1) : 0;
}

/* What the buttons do, on a capsule in the sand. */
static void kf_hints(void) {
    const char *button[4], *word[4];
    u32 count = 0U;
    int total = -20;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        button[count] = "B", word[count++] = menu_word[WORD_KEEP];
        button[count] = "A", word[count++] = menu_word[WORD_REPLACE];
    } else {
        const char *action = selected_action();
        if (!kf_at_home())
            button[count] = "B",
            word[count++] = menu_word[view == VIEW_SEARCH && search_length &&
                                      selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK];
        if (action) button[count] = "A", word[count++] = action;
        if (selected_can_be_favorite())
            button[count] = "Y",
            word[count++] = menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO];
        if (random_scope() != RANDOM_NONE) button[count] = "X", word[count++] = menu_word[WORD_RANDOM];
    }
    if (!count) return;
    for (u32 i = 0U; i < count; i++) total += kf_hint(0, 0, button[i], word[i], 0U) + 20;
    int x = KF_W / 2 - total / 2;
    kf_capsule(x - 16, KF_HINT_Y, total + 32, 30);
    for (u32 i = 0U; i < count; i++) x += kf_hint(x, KF_HINT_Y, button[i], word[i], 256U) + 20;
}

/* Home, inside the box: the water, the nine tiles of this page of them, the
 * clock and the hints. */
static void kf_scene_home(void) {
    char note[128];
    u32 count = current_count(), first = selection / KF_CELLS * KF_CELLS;
    const char *said = kf_note(note, sizeof(note));
    kf_water();
    for (u32 cell = 0U; cell < KF_CELLS && first + cell < count; cell++) {
        struct kf_rect at = kf_tile(cell);
        if (at.y + at.h + 10 <= kf_y0 || at.y >= kf_y1) continue;
        kf_home_tile(first + cell, cell);
    }
    if (kf_y0 < 44) {
        /* The pill ends where what it holds ends. */
        int left = kf_status(KF_W - 48, 23, KF_WHITE, KF_WHITE, 0) - 14;
        if (left < KF_W - 62) {
            kf_capsule(left, 23, KF_W - 34 - left, 28);
            (void)kf_status(KF_W - 48, 23, KF_WHITE, KF_WHITE, 1);
        }
    }
    if (kf_y1 > 420) {
        if (said) {
            int wide = kf_width(&kf_small, said) + 36;
            if (wide > KF_W - 40) wide = KF_W - 40;
            kf_capsule(KF_W / 2 - wide / 2, 434, wide, 22);
            kf_lit(&kf_small, KF_W / 2, 434, said, 256U, wide - 24);
        }
        kf_hints();
    }
}

/* ---- a list ---- */

static u32 kf_came = KF_ICONS - 1U;      /* the root last left */
static u32 kf_picture_room, kf_picture_tall;
static u32 kf_picture_place = 0xffffffffU;
static struct kf_rect kf_goal;           /* where the lens belongs */
static int kf_goal_round;

#define KF_LEFT (KF_PANE_X + 16)

static int kf_pitch(void) {
    int pitch = (KF_PANE_H - KF_ROWS_TOP - 26) / (int)MENU_PAGE_ROWS;
    return pitch > 36 ? 36 : pitch;
}

static int kf_row_y(u32 row) {
    return KF_PANE_Y + KF_ROWS_TOP + (int)row * kf_pitch() + kf_pitch() / 2;
}

static void kf_target(int x, int y, int w, int h) {
    kf_goal.x = x, kf_goal.y = y, kf_goal.w = w, kf_goal.h = h;
    kf_goal_round = h / 2 > 14 ? 14 : h / 2;
}

/* The frosted pane, made of the water under it. Made once, when the first list
 * is opened, and copied from then on. */
static void kf_pane_make(void) {
    kf_water();
    kf_round(KF_PANE_X + 4, KF_PANE_Y + 8, KF_PANE_W, KF_PANE_H, 24, 0x00243eU, 0x00243eU, 56, 56);
    kf_round(KF_PANE_X, KF_PANE_Y, KF_PANE_W, KF_PANE_H, 24, 0xf6fdffU, 0xc9ebfaU, 232, 214);
    kf_round(KF_PANE_X + 6, KF_PANE_Y + 5, KF_PANE_W - 12, 34, 18, KF_WHITE, KF_WHITE, 220, 30);
    kf_rim(KF_PANE_X, KF_PANE_Y, KF_PANE_W, KF_PANE_H, 24, 2, KF_WHITE, 220U);
}

static void kf_pane(void) {
    static u32 made; /* the theme it was made for, and one */
    if (made != look_theme + 1U) {
        u32 *to = kf_to;
        int x0 = kf_x0, y0 = kf_y0, x1 = kf_x1, y1 = kf_y1;
        kf_to = kf_blank;
        kf_clip(0, 0, KF_W, KF_H);
        kf_pane_make();
        kf_to = to;
        kf_clip(x0, y0, x1, y1);
        made = look_theme + 1U;
    }
    for (int y = kf_y0; y < kf_y1; y++) {
        const u64 *in = (const u64 *)(kf_blank + (long)y * KF_W + (kf_x0 & ~1));
        u64 *out = (u64 *)(kf_line(y) + (kf_x0 & ~1));
        for (int x = kf_x0 & ~1; x < kf_x1; x += 2) *out++ = *in++;
    }
}

/* One row. */
static void kf_entry(u32 row, int y, int room) {
    char title[96], value_case[64];
    const char *value = 0;
    int changes = 0;
    u32 item = item_on_row(row);
    const char *name = kf_row(item, title, sizeof(title), &value, &changes);
    int half = kf_pitch() / 2;
    if (row == selection) kf_target(KF_LEFT, y - half, room, 2 * half);
    if (!name || y + half <= kf_y0 || y - half >= kf_y1) return;
    int muted = view == VIEW_MENU && row_is_muted(row);
    int mark = view == VIEW_ADD ? add_row_is_member(row)
                                : view != VIEW_FAVORITES && is_item_favorite(item);
    if (value) value = kf_case(value, value_case, sizeof(value_case), 0);
    int x = KF_LEFT + 14, end = KF_LEFT + room - 14;
    u32 ink = muted ? KF_DIM : KF_INK;
    kf_blend(KF_LEFT + 10, y + half - 1, room - 20, 1, 0x2a7fb0U, 40U);
    if (value) {
        if (changes) {
            kf_right(&kf_mid, end, y, ">", KF_ORANGE, 256U);
            end -= kf_width(&kf_mid, ">") + 8;
        }
        int size = kf_width(&kf_mid, value);
        if (size > room * 6 / 10) size = room * 6 / 10;
        (void)kf_text(&kf_mid, end - size, y, value, 0x0a78c2U, 256U, size);
        end -= size + 8;
        if (changes) {
            kf_right(&kf_mid, end, y, "<", KF_ORANGE, 256U);
            end -= kf_width(&kf_mid, "<") + 8;
        }
        end -= 10;
    }
    if (mark) {
        kf_mask(end - KF_SMALL_ICON + 6, y - KF_SMALL_ICON / 2,
                kf_small_icons + 9 * (KF_SMALL_ICON * KF_SMALL_ICON), KF_SMALL_ICON,
                KF_SMALL_ICON, 0xe89a00U, 256U);
        end -= 30;
    }
    (void)kf_text(&kf_mid, x, y, name, ink, 256U, end - x);
}

/* The badge, the name of the page, the way to it, which part of a long list. */
static void kf_head(void) {
    char title[64], way[64], path[64], pages[16];
    const char *name;
    u32 count = current_count(), length;
    u32 icon = view == VIEW_MENU ? kf_icon_of(menu_page) : kf_came;
    if (kf_y0 >= KF_PANE_Y + KF_ROWS_TOP) return;
    if (view == VIEW_ADD) name = menu_word[WORD_ADD_TO];
    else if (view == VIEW_CHOICES) name = item_name(choices.item);
    else if (view == VIEW_MENU) name = menu_node[menu_page].label;
    else name = current_sidebar_label();
    kf_jewel(KF_PANE_X + 18, KF_PANE_Y + 16, 52, 52, 16, kf_tone_of(icon));
    kf_mask(KF_PANE_X + 44 - KF_SMALL_ICON / 2, KF_PANE_Y + 42 - KF_SMALL_ICON / 2,
            kf_small_icons + icon * (KF_SMALL_ICON * KF_SMALL_ICON), KF_SMALL_ICON, KF_SMALL_ICON,
            KF_WHITE, 256U);
    (void)kf_status(KF_PANE_X + KF_PANE_W - 20, KF_PANE_Y + 28, KF_MUTED, KF_MUTED, 1);
    if (!name) return;
    name = view == VIEW_CHOICES ? kf_title(choices.item, name, title, sizeof(title))
                                : kf_title(ITEM_NODE, name, title, sizeof(title));
    path[0] = 0;
    pages[0] = 0;
    if (view == VIEW_ADD) {
        const char *added = item_name(add_item);
        if (added) (void)append_text(path, 0U, added);
    } else if (view != VIEW_CHOICES) {
        length = current_breadcrumb(path, sizeof(path));
        u32 deeper = 0U;
        for (u32 i = 0U; i < length; i++) deeper |= path[i] == '/';
        if (!deeper) path[0] = 0;
    }
    const char *shown = path[0] ? kf_name(path, way, sizeof(way)) : 0;
    if (view != VIEW_SEARCH && view != VIEW_CHOICES && count > MENU_PAGE_ROWS) {
        length = append_number(pages, 0U, viewport_first(view, selection) / MENU_PAGE_ROWS + 1U);
        pages[length++] = '/';
        length = append_number(pages, length, (count + MENU_PAGE_ROWS - 1U) / MENU_PAGE_ROWS);
        pages[length] = 0;
    }
    (void)kf_text(&kf_big, KF_PANE_X + 84, KF_PANE_Y + (shown ? 32 : 42), name, KF_INK, 256U,
                  KF_PANE_W - 260);
    if (shown)
        (void)kf_text(&kf_small, KF_PANE_X + 84, KF_PANE_Y + 60, shown, KF_MUTED, 256U,
                      KF_PANE_W - 260);
    if (pages[0])
        kf_right(&kf_small, KF_PANE_X + KF_PANE_W - 20, KF_PANE_Y + 58, pages, KF_MUTED, 256U);
    kf_blend(KF_PANE_X + 20, KF_PANE_Y + 79, KF_PANE_W - 40, 1, KF_AQUA, 120U);
    kf_blend(KF_PANE_X + 20, KF_PANE_Y + 80, KF_PANE_W - 40, 1, KF_WHITE, 200U);
}

static int kf_has_picture(void) {
    return view_takes_pictures() && view != VIEW_ADD && picture_width &&
           picture_item == selected_game();
}

/* The picture list's room is kept while the list is open, so rows don't jump. */
static void kf_room(void) {
    u32 place = view_code();
    if (place != kf_picture_place)
        kf_picture_place = place, kf_picture_room = kf_picture_tall = 0U;
    if (kf_has_picture()) {
        if (kf_picture_room < picture_width) kf_picture_room = picture_width;
        if (kf_picture_tall < picture_height) kf_picture_tall = picture_height;
    }
}

/* What is known of the game: under its picture, or in the pane's lower corner. */
#define KF_TOLD_X (KF_PANE_X + KF_PANE_W - 320)
#define KF_TOLD_Y (KF_PANE_Y + KF_PANE_H - 82)
static u32 kf_told;

static void kf_scene_told(void) {
    struct look_lines told;
    kf_told = view != VIEW_ADD && look_lines(&told, in_small);
    if (!kf_told) return;
    int cx = KF_PANE_X + KF_PANE_W - 24 - 140, y = KF_TOLD_Y + 18;
    if (kf_has_picture()) {
        cx = KF_PANE_X + KF_PANE_W - 24 - (int)picture_width / 2;
        y = kf_row_y(0) - 8 + (int)picture_height + 26;
    }
    kf_centred(&kf_small, cx, y, told.who, KF_INK, 256U, 270);
    kf_centred(&kf_small, cx, y + 22, told.what, KF_MUTED, 256U, 270);
}

static void kf_scene_list(void) {
    u32 count = current_count(), first = viewport_first(view, selection);
    int side = kf_picture_room ? (int)kf_picture_room + 24 : 0;
    int room = KF_PANE_W - 32 - side;
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        kf_entry(first + i, kf_row_y(i), room);
    if (!count && view != VIEW_MENU)
        kf_centred(&kf_mid, KF_W / 2, kf_row_y(0), "...", KF_MUTED, 256U, 200);
    if (kf_has_picture()) {
        int x = KF_PANE_X + KF_PANE_W - 24 - (int)picture_width, y = kf_row_y(0) - 8;
        kf_round(x - 6, y - 6, (int)picture_width + 12, (int)picture_height + 12, 10, KF_WHITE,
                 0xbfe6f7U, 256, 256);
        kf_rim(x - 6, y - 6, (int)picture_width + 12, (int)picture_height + 12, 10, 1, KF_AQUA,
               150U);
        if (x >= kf_x0 && x + (int)picture_width <= kf_x1 && y >= kf_y0 &&
            y + (int)picture_height <= kf_y1)
            art_draw(kf_line(y) + x, KF_W, picture_blocks, picture_width, picture_height);
    }
    kf_scene_told();
}

/* A game's or a system's emulator and power. */
static void kf_scene_choices(void) {
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = kf_case(row ? choices_power_text() : choices_core_text(), words,
                                    sizeof(words), 0);
        int y = kf_row_y(0) + 8 + (int)row * 56;
        int fixed = !row && !choices.emulators;
        int left = KF_LEFT + 16, right = KF_PANE_X + KF_PANE_W - 34;
        u32 ink = fixed ? KF_DIM : KF_INK;
        if (row == selection) kf_target(KF_LEFT, y - 22, KF_PANE_W - 32, 44);
        (void)kf_text(&kf_mid, left, y,
                      kf_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                      ink, 256U, 180);
        if (!fixed) {
            kf_right(&kf_mid, right, y, ">", KF_ORANGE, 256U);
            right -= 22;
        }
        int size = kf_width(&kf_mid, value);
        if (size > KF_PANE_W - 280) size = KF_PANE_W - 280;
        (void)kf_text(&kf_mid, right - size, y, value, ink, 256U, size);
        if (!fixed) kf_right(&kf_mid, right - size - 8, y, "<", KF_ORANGE, 256U);
    }
}

/* What was typed, four finds and the keys. */
static void kf_scene_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U, pitch = 34U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    int top = KF_PANE_Y + 100;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = kf_text(&kf_mid, KF_LEFT + 14, top, text, KF_INK, 256U, KF_PANE_W - 150);
        kf_blend(end + 3, top - 11, 2, 22, KF_ORANGE, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        kf_right(&kf_small, KF_PANE_X + KF_PANE_W - 30, top, text, KF_MUTED, 256U);
        if (!search_count) {
            char none[64];
            kf_centred(&kf_mid, KF_W / 2, top + (int)pitch,
                       kf_case(menu_word[WORD_NO_MATCH], none, sizeof(none), 1), KF_MUTED, 256U,
                       400);
        }
    } else {
        char hint[64];
        (void)kf_text(&kf_mid, KF_LEFT + 14, top,
                      kf_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1), KF_MUTED, 256U,
                      KF_PANE_W - 64);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        int y = top + (int)((i + 1U) * pitch);
        kf_entry(first + i, y, KF_PANE_W - 32);
        if (first + i == selection) kf_target(KF_LEFT, y - 16, KF_PANE_W - 32, 32);
    }
    int keys = KF_PANE_Y + KF_PANE_H - 28 - (int)SEARCH_KEY_ROWS * 40;
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = KF_W / 2 - 290 + (int)search_key_column(key) * 58;
        int y = keys + (int)search_key_row(key) * 40 + 20;
        int width = wide ? 116 : 58;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : kf_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        kf_round(x + 3, y - 18, width - 6, 36, 10, KF_WHITE, 0xa9dcf3U, 256, 230);
        kf_rim(x + 3, y - 18, width - 6, 36, 10, 1, KF_AQUA, 120U);
        if (selection == SEARCH_KEYS && key == search_key)
            kf_target(x + 1, y - 20, width - 2, 40);
        kf_centred(wide ? &kf_small : &kf_mid, x + width / 2, y, label, KF_INK, 256U, width);
    }
}

static void kf_scene_page(void) {
    char note[128];
    const char *said = kf_note(note, sizeof(note));
    kf_pane();
    kf_head();
    if (view == VIEW_SEARCH) kf_scene_search();
    else if (view == VIEW_CHOICES) kf_scene_choices();
    else kf_scene_list();
    if (said)
        kf_centred(&kf_small, KF_W / 2, KF_PANE_Y + KF_PANE_H - 13, said, 0x0a6fb3U, 256U,
                   KF_PANE_W - 48);
    if (kf_y1 > KF_PANE_Y + KF_PANE_H) kf_hints();
}

/* Draws the screen that the menu's state asks for into its scene, inside the
 * box given. */
static void kf_scene(int x0, int y0, int x1, int y1) {
    int home = kf_at_home();
    kf_to = home ? kf_home : kf_page;
    kf_top = 0;
    kf_clip(x0 & ~3, y0, (x1 + 3) & ~3, y1);
    if (!home) kf_room();
    /* draw_text_limited, for the letters of other languages, draws on fb. */
    u8 *screen = (u8 *)fb;
    fb = (volatile u8 *)kf_to;
    if (home) {
        kf_scene_home();
        struct kf_rect at = kf_tile(selection % KF_CELLS);
        kf_target(at.x - 5, at.y - 5, at.w + 10, at.h + 10);
        kf_goal_round = 24;
    } else {
        kf_scene_page();
    }
    fb = (volatile u8 *)screen;
    kf_clip(0, 0, KF_W, KF_H);
}

/* What the nine tiles show, as one number. */
static u32 kf_tiles_mark(void) {
    u32 count = current_count(), first = selection / KF_CELLS * KF_CELLS;
    u32 mark = 2166136261U ^ count ^ first << 8 ^ kf_covers << 16;
    for (u32 row = first; row < count && row < first + KF_CELLS; row++) {
        char title[96];
        const char *value = 0;
        int changes = 0;
        u32 item = item_on_row(row);
        const char *name = kf_row(item, title, sizeof(title), &value, &changes);
        mark = (mark ^ item ^ (u32)row_is_muted(row) << 31) * 16777619U;
        for (; name && *name; name++) mark = (mark ^ (u8)*name) * 16777619U;
        for (; value && *value; value++) mark = (mark ^ (u8)*value) * 16777619U;
    }
    return mark | 1U;
}

/* The whole screen as it should be. Home with the tiles it already has needs
 * only the strips above and below them. */
static void kf_scene_all(void) {
    static u32 kept;
    if (kf_at_home()) {
        u32 mark = kf_tiles_mark() + look_theme * 2U; /* other water */
        if (mark == kept) {
            kf_scene(0, 0, KF_W, 44);
            kf_scene(0, 420, KF_W, KF_H);
            return;
        }
        kept = mark;
    }
    kf_scene(0, 0, KF_W, KF_H);
}

/* ---- what moves ---- */

struct kf_bubble { int x, y, speed, phase; u32 size; u64 born; int live; struct kf_rect drawn; };

static struct {
    int shown, home;
    u32 key, selection, pending;
    int battery, charging;
    u32 marks;
    struct { int x, y, w, h; int moving; struct kf_rect drawn; } lens; /* 1/256 px */
    u64 glint, pop, next;
    int lit; /* the lens was last drawn with light on it */
    int popping;          /* 1 opening, -1 closing */
    struct kf_rect from, to, last;
    int greeted;
} kf = {.key = 0xffffffffU};
static struct kf_bubble kf_bubbles[KF_BUBBLES_MAX];

static int kf_motion_allowed(void) {
#if !KINGFISHER_MOTION
    return 0;
#elif defined(LOOK_ANIMATE_AFTER_APPS)
    return look_may_animate();
#else
    return 1;
#endif
}

static void kf_burst(struct kf_rect from, u32 count, u64 now) {
    static u32 seed = 2463534242U;
    for (u32 i = 0U; i < KF_BUBBLES_MAX && count; i++) {
        struct kf_bubble *b = &kf_bubbles[i];
        if (b->live) continue;
        seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5;
        b->x = from.x + (int)(seed % (u32)(from.w > 24 ? from.w - 24 : 1));
        b->y = from.y + from.h - 16 - (int)(seed >> 8 & 31U);
        b->size = seed >> 16 & 3U;
        if (b->size > 2U) b->size = 0U;
        b->speed = 190 + (int)b->size * 60 + (int)(seed >> 20 & 63U); /* pixels a second */
        b->phase = (int)(seed >> 3 & 1023U);
        b->born = now + (seed >> 24 & 127U); /* not all at once */
        b->live = 1;
        count--;
    }
}

static int kf_any_bubble(void) {
    for (u32 i = 0U; i < KF_BUBBLES_MAX; i++)
        if (kf_bubbles[i].live || kf_bubbles[i].drawn.w) return 1;
    return 0;
}

/* The lens laid over whatever is below it. */
static void kf_draw_lens(u64 now) {
    int x = kf.lens.x >> 8, y = kf.lens.y >> 8, w = kf.lens.w >> 8, h = kf.lens.h >> 8;
    int r = kf_goal_round, big = h > 60;
    if (w <= 0 || h <= 0) return;
    if (big) { /* a tile: a halo, a thick rim, and the tile brighter under it */
        kf_rim(x - 6, y - 6, w + 12, h + 12, r + 6, 3, KF_WHITE, 60U);
        kf_rim(x - 3, y - 3, w + 6, h + 6, r + 3, 3, KF_WHITE, 140U);
        kf_rim(x, y, w, h, r, 4, KF_WHITE, 256U);
        kf_round(x + 4, y + 4, w - 8, h - 8, r - 4, KF_WHITE, KF_WHITE, 40, 8);
    } else { /* a row: blue glass over the words, lit along the top */
        kf_round(x, y, w, h, r, 0x6fd6ffU, 0x0b8fe0U, 62, 100);
        kf_round(x + 3, y + 1, w - 6, h * 2 / 5, r - 3, KF_WHITE, KF_WHITE, 96, 24);
        kf_rim(x - 2, y - 2, w + 4, h + 4, r + 2, 2, KF_WHITE, 200U);
        kf_rim(x, y, w, h, r, 1, 0x0c7fc8U, 230U);
    }
    u64 age = now - kf.glint;
    if (kf.glint && age < KF_GLINT_MS) { /* light passing over, once */
        int at = x - 40 + (int)((u64)(w + h + 40) * age / KF_GLINT_MS);
        for (int row = 3; row < h - 3; row++) {
            int inset = (kf_inset(row, h, r) >> 8) + 3;
            int a = at - row / 2, b = a + (big ? 34 : 24);
            if (a < x + inset) a = x + inset;
            if (b > x + w - inset) b = x + w - inset;
            kf_span(y + row, a, b, KF_WHITE, big ? 70U : 110U);
        }
    }
}

static struct kf_rect kf_lens_box(void) {
    struct kf_rect r = {(kf.lens.x >> 8) - 7, (kf.lens.y >> 8) - 7, (kf.lens.w >> 8) + 15,
                        (kf.lens.h >> 8) + 15};
    return r;
}

/* Copies a box of a scene to the screen. */
static void kf_blit(const u32 *from, long stride_top, int x0, int y0, int x1, int y1) {
    x0 = x0 < 0 ? 0 : x0 & ~3; /* sixteen bytes a store */
    x1 = x1 > KF_W ? KF_W : (x1 + 3) & ~3;
    if (y0 < 0) y0 = 0;
    if (y1 > KF_H) y1 = KF_H;
    if (x0 >= x1 || y0 >= y1) return;
    for (int y = y0; y < y1; y++) {
        const xrgb_quad *in = (const xrgb_quad *)(from + (long)(y - stride_top) * KF_W + x0);
        volatile xrgb_quad *to =
            (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE + (u64)x0 * 4U);
        int n = (x1 - x0) / 4;
        for (; n >= 2; n -= 2) { to[0] = in[0]; to[1] = in[1]; to += 2; in += 2; }
        if (n) *to = *in;
    }
    BIRD_PROFILE_RECTANGLE(x0, y0, x1 - x0, y1 - y0);
}

static void kf_vsync(void) {
    u32 wait = 0U;
    (void)sys_ioctl(fb_fd, 0x40044620UL /* FBIO_WAIT_VSYNC */, &wait);
}

/* A box of the screen from its scene, with what moves over it, a strip at a
 * time. */
static void kf_over(struct kf_rect box, u64 now) {
    const u32 *scene = kf.home ? kf_home : kf_page;
    int x0 = box.x < 0 ? 0 : box.x & ~3, x1 = (box.x + box.w + 3) & ~3;
    int y0 = box.y < 0 ? 0 : box.y, y1 = box.y + box.h;
    if (x1 > KF_W) x1 = KF_W;
    if (y1 > KF_H) y1 = KF_H;
    for (int top = y0; top < y1 && x0 < x1; top += KF_STRIP) {
        int bottom = top + KF_STRIP < y1 ? top + KF_STRIP : y1;
        kf_to = kf_strip;
        kf_top = top;
        kf_clip(x0, top, x1, bottom);
        for (int y = top; y < bottom; y++) {
            const u64 *in = (const u64 *)(scene + (long)y * KF_W + x0);
            u64 *out = (u64 *)(kf_line(y) + x0);
            for (int n = (x1 - x0) / 2; n > 0; n--) *out++ = *in++;
        }
        kf_draw_lens(now);
        for (u32 i = 0U; i < KF_BUBBLES_MAX; i++) {
            struct kf_bubble *b = &kf_bubbles[i];
            if (b->drawn.w) kf_bubble_at(b->drawn.x, b->drawn.y, b->size, 235U);
        }
        kf_blit(kf_strip, top, x0, top, x1, bottom);
    }
    kf_clip(0, 0, KF_W, KF_H);
}

static struct kf_rect kf_union(struct kf_rect a, struct kf_rect b) {
    if (!a.w) return b;
    if (!b.w) return a;
    int x1 = a.x + a.w > b.x + b.w ? a.x + a.w : b.x + b.w;
    int y1 = a.y + a.h > b.y + b.h ? a.y + a.h : b.y + b.h;
    if (b.x < a.x) a.x = b.x;
    if (b.y < a.y) a.y = b.y;
    a.w = x1 - a.x, a.h = y1 - a.y;
    return a;
}

/* Parts of the scene that changed, for the next frame. */
static struct kf_rect kf_extra[2];
static u32 kf_extras;

/* Moves the bubbles to now and puts what changed on the screen: the lens where
 * it was and is, each bubble where it was and is. whole: the whole screen. */
static void kf_present(int whole) {
    u64 now = boot_ms();
    u32 extra = kf_extras;
    kf_extras = 0U;
    struct kf_rect was[KF_BUBBLES_MAX], lens = kf_lens_box();
    for (u32 i = 0U; i < KF_BUBBLES_MAX; i++) {
        struct kf_bubble *b = &kf_bubbles[i];
        was[i] = b->drawn;
        b->drawn.w = 0;
        if (!b->live || now < b->born) continue;
        int age = (int)(now - b->born), y = b->y - age * b->speed / 1000;
        if (age > 2000 || y < -KF_BUBBLE_2) {
            b->live = 0;
            continue;
        }
        b->drawn.x = b->x + kf_wave(b->phase + age) * 6 / 256;
        b->drawn.y = y;
        b->drawn.w = b->drawn.h = KF_BUBBLE_2;
    }
    kf_vsync();
    if (whole) {
        struct kf_rect all = {0, 0, KF_W, KF_H};
        kf_over(all, now);
    } else {
        for (u32 i = 0U; i < extra; i++) kf_over(kf_extra[i], now);
        /* A still lens is left alone: only bubbles cost anything then. */
        int light = kf.glint && now - kf.glint < KF_GLINT_MS;
        if (light || kf.lit || lens.x != kf.lens.drawn.x || lens.y != kf.lens.drawn.y ||
            lens.w != kf.lens.drawn.w || lens.h != kf.lens.drawn.h)
            kf_over(kf_union(kf.lens.drawn, lens), now);
        for (u32 i = 0U; i < KF_BUBBLES_MAX; i++) {
            struct kf_rect box = kf_union(was[i], kf_bubbles[i].drawn);
            if (box.w) kf_over(box, now);
        }
    }
    kf.lens.drawn = lens;
    kf.lit = kf.glint && now - kf.glint < KF_GLINT_MS; /* one more frame takes it off */
    framebuffer_barrier();
}

/* The lens one frame nearer its place: three eighths of what is left. */
static void kf_slide(void) {
    int *at[4] = {&kf.lens.x, &kf.lens.y, &kf.lens.w, &kf.lens.h};
    int goal[4] = {kf_goal.x * 256, kf_goal.y * 256, kf_goal.w * 256, kf_goal.h * 256};
    kf.lens.moving = 0;
    for (u32 i = 0U; i < 4U; i++) {
        int far = goal[i] - *at[i];
        if (far > -512 && far < 512) *at[i] = goal[i];
        else *at[i] += far * 3 / 8, kf.lens.moving = 1;
    }
}

static void kf_jump(void) {
    kf.lens.x = kf_goal.x * 256, kf.lens.y = kf_goal.y * 256;
    kf.lens.w = kf_goal.w * 256, kf.lens.h = kf_goal.h * 256;
    kf.lens.moving = 0;
}

/* ---- the pop ---- */

static struct kf_rect kf_between(struct kf_rect a, struct kf_rect b, int share) {
    struct kf_rect r = {a.x + (b.x - a.x) * share / 256, a.y + (b.y - a.y) * share / 256,
                        a.w + (b.w - a.w) * share / 256, a.h + (b.h - a.h) * share / 256};
    return r;
}

/* The glass edge of the growing pane, straight on the screen. */
static void kf_edge(struct kf_rect r) {
    for (int y = r.y; y < r.y + r.h; y++) {
        if (y < 0 || y >= KF_H) continue;
        volatile u32 *out = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        int across = y < r.y + 3 || y >= r.y + r.h - 3;
        for (int x = r.x; x < r.x + r.w; x++) {
            if (x < 0 || x >= KF_W) continue;
            out[x] = KF_WHITE;
            if (!across && x == r.x + 2) x = r.x + r.w - 4;
        }
    }
}

/* One frame of A's or B's movement. 0: it has ended. */
static int kf_pop_frame(u64 now) {
    u64 age = now - kf.pop;
    if (age >= KF_POP_MS) return 0;
    /* Fast away, slow to land; already a good part of the way at once. */
    int left = 256 - (int)(age * 256U / KF_POP_MS);
    int share = 96 + (256 - 96) * (256 - left * left / 256) / 256;
    struct kf_rect r = kf_between(kf.from, kf.to, share);
    kf_vsync();
    if (kf.popping > 0) { /* the list grows out of the tile */
        kf_blit(kf_page, 0, r.x, r.y, r.x + r.w, r.y + r.h);
    } else { /* Home comes back round it */
        struct kf_rect o = kf.last;
        int x0 = r.x & ~3, x1 = (r.x + r.w + 3) & ~3;
        kf_blit(kf_home, 0, o.x, o.y, o.x + o.w, r.y);
        kf_blit(kf_home, 0, o.x, r.y + r.h, o.x + o.w, o.y + o.h);
        kf_blit(kf_home, 0, o.x, r.y, x0, r.y + r.h);
        kf_blit(kf_home, 0, x1, r.y, o.x + o.w, r.y + r.h);
    }
    kf_edge(r);
    kf.last = r;
    framebuffer_barrier();
    return 1;
}

static void kf_pop_end(void) {
    kf.popping = 0;
    kf.glint = boot_ms();
    kf.lens.drawn.w = 0;
    for (u32 i = 0U; i < KF_BUBBLES_MAX; i++) kf_bubbles[i].drawn.w = 0;
    kf_present(1);
}

/* ---- the menu's calls ---- */

/* The first bubbles, once, when the look may move by itself. */
static void kf_greet(u64 now) {
    struct kf_rect floor = {20, 300, KF_W - 40, KF_H - 320};
    if (kf.greeted || !look_may_animate() || !kf.shown) return;
    kf.greeted = 1;
    if (KINGFISHER_MOTION && kf.home) kf_burst(floor, KF_BUBBLES_MAX, now);
}

/* After anything changed. 0: this framebuffer is not the handheld's, and the
 * plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    kf_read_clock();
    u64 now = boot_ms();
    int home = kf_at_home();
    u32 key = view_code() << 12 | (home ? selection / KF_CELLS : viewport_first(view, selection));
    u32 pending = (u32)pending_launch.kind << 4 | (u32)pending_replacement;
    static u32 of;
    if (of != look_theme) kf.shown = 0; /* other water: the whole room anew */
    of = look_theme;
    int move = kf_motion_allowed();
    int same = kf.shown && !kf.popping && key == kf.key && selection != kf.selection &&
               pending == kf.pending && battery_percent == kf.battery &&
               charging_state == kf.charging && menu_marks == kf.marks;
    int turned = kf.shown && key != kf.key, was_home = kf.home;
    struct kf_rect old_tile = kf_tile(kf.selection % KF_CELLS);
    if (was_home && kf.shown && !home && view == VIEW_MENU) kf_came = kf_icon_of(menu_page);
    kf.home = home;
    kf.key = key;
    kf.pending = pending;
    kf.battery = battery_percent;
    kf.charging = charging_state;
    kf.marks = menu_marks;

    if (same && !home) { /* a wider picture moves the rows */
        u32 wide = kf_picture_room, tall = kf_picture_tall;
        kf_room();
        if (wide != kf_picture_room || tall != kf_picture_tall) same = 0;
    }
    if (same) { /* only the choice moved: the words stay, a few things change */
        if (home) {
            kf_scene(0, 420, KF_W, KF_H);
        } else {
            int picture = kf_picture_room != 0U || kf_has_picture();
            kf_scene(0, KF_PANE_Y + KF_PANE_H - 26, KF_W, KF_H);
            if (picture)
                kf_scene(KF_PANE_X + KF_PANE_W - 40 - (int)kf_picture_room, kf_row_y(0) - 16,
                         KF_W, KF_PANE_Y + KF_PANE_H - 24);
            if (kf_told || picture_has_about) {
                kf_scene(KF_TOLD_X, KF_TOLD_Y, KF_W, KF_PANE_Y + KF_PANE_H - 24);
                kf_extra[kf_extras++] =
                    (struct kf_rect){KF_TOLD_X, KF_TOLD_Y, KF_W - KF_TOLD_X, 60};
            }
            /* Where the lens belongs now, without drawing. */
            if (view == VIEW_SEARCH || view == VIEW_CHOICES) {
                kf_scene_all();
                same = 0;
            } else {
                int room = KF_PANE_W - 32 - (kf_picture_room ? (int)kf_picture_room + 24 : 0);
                u32 row = selection - viewport_first(view, selection);
                kf_target(KF_LEFT, kf_row_y(row) - kf_pitch() / 2, room, 2 * (kf_pitch() / 2));
            }
        }
    } else {
        kf_scene_all();
    }
    kf.selection = selection;
    if (home) old_tile = kf_tile(selection % KF_CELLS), look_chosen(old_tile.y - 5, old_tile.y + old_tile.h + 5);

    if (kf.popping) { /* a press during a pop ends it */
        kf.popping = 0;
        same = 0;
        turned = 1;
    }
    if (turned && move && was_home != home) {
        struct kf_rect pane = {KF_PANE_X, KF_PANE_Y, KF_PANE_W, KF_PANE_H};
        struct kf_rect all = {0, 0, KF_W, KF_H};
        kf_jump();
        for (u32 i = 0U; i < KF_BUBBLES_MAX; i++) kf_bubbles[i].live = 0;
        kf.popping = home ? -1 : 1;
        kf.pop = now;
        kf.from = home ? pane : old_tile;
        kf.to = home ? kf_tile(selection % KF_CELLS) : pane;
        kf.last = all;
        kf.glint = 0U;
        kf_burst(home ? kf.to : old_tile, 5U, now + KF_POP_MS);
        (void)kf_pop_frame(now);
    } else if (same) {
        if (move) {
            kf.glint = now;
            kf_slide(); /* one step already, so the first frame shows the press */
            if (home) kf_burst(kf_tile(selection % KF_CELLS), 3U, now);
        } else {
            kf_jump();
        }
        /* The changed strips go out with what moves. */
        if (home) {
            kf_extra[kf_extras++] = (struct kf_rect){0, 420, KF_W, 60};
        } else {
            kf_extra[kf_extras++] =
                (struct kf_rect){0, KF_PANE_Y + KF_PANE_H - 26, KF_W, KF_H};
            if (kf_picture_room)
                kf_extra[kf_extras++] =
                    (struct kf_rect){KF_PANE_X + KF_PANE_W - 40 - (int)kf_picture_room,
                                     kf_row_y(0) - 16, KF_W, KF_PANE_H - KF_ROWS_TOP};
        }
        kf_present(0);
    } else {
        int jumped = turned || !kf.shown || !move;
        if (jumped) kf_jump();
        else kf_slide();
        if (turned && move) kf.glint = now;
        for (u32 i = 0U; i < KF_BUBBLES_MAX; i++) kf_bubbles[i].drawn.w = 0;
        kf_present(1);
    }
    kf.shown = 1;
    kf.next = boot_ms() + KF_LENS_MS;
    kf_greet(now);
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the tank. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* The pad is there: the whole first frame follows at once. */
    if (input_fd >= 0) return 1;
    kf_to = kf_home;
    kf_top = 0;
    kf_clip(0, 0, KF_W, KF_H);
    kf_water();
    kf_blit(kf_home, 0, 0, 0, KF_W, KF_H);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* Home is a grid: Left and Right go along it and Up and Down by three. A
 * setting that someone gave a tile keeps Left and Right for its value. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), cell = selection % KF_CELLS;
    if (!kf_at_home() || !look_screen() || !count) return 0;
    *direction = 0;
    *steps = 1U;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        if (selected_kind() == MENU_KIND_SETTING) return 0;
        *direction = code == BTN_DPAD_LEFT ? -1 : 1;
    } else if (code == BTN_DPAD_UP) {
        *direction = -1;
        *steps = cell < KF_COLS ? 0U : KF_COLS;
    } else if (code == BTN_DPAD_DOWN) {
        u32 room = count - 1U - selection;
        *direction = 1;
        *steps = cell >= KF_CELLS - KF_COLS ? 0U : room >= KF_COLS ? KF_COLS
                 : selection / KF_COLS < (count - 1U) / KF_COLS ? room : 0U;
    } else {
        return 0;
    }
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static int kf_moving(u64 now) {
    if (!kf.shown || saver || menu_dim_level) return 0;
    return kf.popping || kf.lens.moving || (kf.glint && now - kf.glint < KF_GLINT_MS + 40U) ||
           kf_any_bubble();
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (kf.shown && cover_due()) return 0U;
    if (!kf_moving(now)) return timeout_ms;
    wait = kf.next > now ? kf.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now)) kf_read_clock(); /* the next frame has the zone */
    kf_greet(now);
    if (kf.shown && cover_due()) { /* the presses are handled: one cover */
        cover_read();
        kf_covers++;
        if (look_screen() && !kf.popping) {
            kf_scene_all();
            kf_present(1);
        }
        return;
    }
    if (!kf_moving(now) || now < kf.next) return;
    if (kf.popping) {
        kf.next = now + KF_LENS_MS;
        if (!kf_pop_frame(now)) kf_pop_end();
        return;
    }
    /* Only bubbles: half as often. */
    int quick = kf.lens.moving || (kf.glint && now - kf.glint < KF_GLINT_MS + 40U);
    kf.next = now + (quick ? KF_LENS_MS : KF_BUBBLE_MS);
    if (kf.lens.moving) kf_slide();
    if (kf.glint && now - kf.glint >= KF_GLINT_MS + 40U) kf.glint = 0U;
    kf_present(0);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void kf_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) kf_page[row * 720 + column] = tone;
}

static void kf_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        kf_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A pane of the aquarium: water that darkens downward, the chosen line a glass pill with a shine. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 26;
    u32 *drawing = kf_to;
    int strip = kf_top;
    kf_to = kf_page, kf_top = 0;
    kf_x0 = 0, kf_x1 = KF_W, kf_y0 = 0, kf_y1 = KF_H;
    kf_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0xbfe9ffU);
    kf_slab(x0, top, x1, bottom, r, 0x1d6f9fU);
    for (int y = top + 26; y < bottom - 26; y++) {
        u32 part = (u32)((y - top) * 256 / h);
        u32 rb = (((0x2a8fc4U) & 0xff00ffU) * (256U - part) + ((0x0b2f4eU) & 0xff00ffU) * part) >> 8 & 0xff00ffU;
        u32 g = (((0x2a8fc4U) & 0x00ff00U) * (256U - part) + ((0x0b2f4eU) & 0x00ff00U) * part) >> 8 & 0x00ff00U;
        kf_qfill(x0, y, x1 - x0, 1, rb | g);
    }
    (void)kf_text(&kf_big, x0 + 26, top + 30, v->title, KF_WHITE, 256U, 220);
    if (v->battery[0])
        (void)kf_text(&kf_small, x1 - 26 - kf_width(&kf_small, v->battery), top + 30, v->battery, 0xbfdcecU, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? KF_INK : KF_WHITE;
        if (lit) kf_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 20, 0xdff4ffU);
        if (lit) kf_slab(x0 + 30, mid - 17, x1 - 30, mid - 9, 4, KF_WHITE);
        if (row == v->light) {
            (void)kf_text(&kf_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= kf_width(&kf_mid, v->value);
            (void)kf_text(&kf_mid, end, mid, v->value, tone, 256U, 90);
            (void)kf_text(&kf_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)kf_text(&kf_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = kf_text(&kf_small, x, y, "A ", KF_GOLD, 256U, 40) + 8;
    x = kf_text(&kf_small, x, y, v->open, 0xbfdcecU, 256U, 130) + 24;
    x = kf_text(&kf_small, x, y, "B ", KF_GOLD, 256U, 40) + 8;
    (void)kf_text(&kf_small, x, y, v->back, 0xbfdcecU, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(kf_page, at);
    kf_to = drawing, kf_top = strip;
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(kf_home);
    kf_to = kf_home;
    kf_top = 0;
    kf_clip(0, 0, KF_W, KF_H);
    kf_centred(&kf_big, 360, 230, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(kf_home);
}
#endif
