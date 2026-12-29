/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Swift: the menu as a wall of stickers and comic panels (apps/swift/README.md).
 * Home is the roots as die-cut stickers, lists are bold slanted rows, and what
 * is chosen has its cover beside it: the game's picture, or one made here from
 * its name. On Home, Start lets the person put their own stickers on the wall
 * and change its colours. Built only as a look (launcher/bird-look.h).
 *
 * The menu itself is the launcher's. This file only draws, and keeps the wall.
 * A frame is written down as a list of shapes and words, then drawn into a
 * strip of the screen at a time, and a strip that would come out as it did last
 * time is not drawn. A press is on the screen at once; what moves afterwards is
 * a few short strokes and a sliding title, and then nothing wakes up. Part of
 * bird-launcher.c. */

#include "../xmbird/zones.generated.h" /* for the clock */
#include "assets.generated.h"
#include "../kit/kept.h"

#define SW_W 720
#define SW_H 480
#define SW_STRIP 32
#define SW_STRIPS (SW_H / SW_STRIP)

/* One step of what moves after a press. 0: nothing moves. */
#ifndef SW_STEP_MS
#define SW_STEP_MS 24U
#endif
#define SW_STEPS 5U

#define SW_INK 0x181428U
#define SW_WHITE 0xffffffU
#define SW_SOFT 0xb8b4d8U
#define SW_FAINT 0x6c688cU

struct sw_deck { u32 back, dot, panel, accent, second; };
static const struct sw_deck sw_decks[] = {
    {0x1e1c34U, 0x2a2848U, 0x302d50U, 0xc8ff3cU, 0xff5470U}, /* night */
    {0x35125cU, 0x441a70U, 0x4a2078U, 0xffd23cU, 0x40c8ffU}, /* grape */
    {0x0a3450U, 0x104260U, 0x164c6cU, 0xff86b4U, 0x4ade80U}, /* sea */
    {0x38121cU, 0x481a26U, 0x54202eU, 0x5ce8ffU, 0xffb028U}, /* ember */
    {0x101012U, 0x1c1c20U, 0x26262cU, 0xff8034U, 0xa870ffU}, /* tar */
};
#define SW_DECKS (sizeof(sw_decks) / sizeof(sw_decks[0]))

/* ---- a frame, written down ---- */

enum { SW_BOX, SW_WORDS, SW_PICT, SW_PATTERN, SW_MARK };

struct sw_op {
    const char *text;
    u32 colour;
    short x, y, w, h;
    signed char skew; /* a box: how far its top is right of its bottom */
    u8 kind, font, id;
};

#define SW_OPS 224U
#define SW_POOL 1536U

static struct sw_op sw_op[SW_OPS];
static u32 sw_op_count;
static char sw_pool[SW_POOL];
static u32 sw_pool_used;
static u32 sw_strip[SW_STRIP * SW_W] __attribute__((aligned(16)));
static u32 sw_shown[SW_STRIPS]; /* what each strip holds, 0: unknown */
static int sw_top;              /* the strip being drawn */

static struct {
    short x, y, w, h; /* w 0: none */
    u32 item;
} sw_pic, sw_pic_seen;

/* What moves: none, strokes round a sticker, strokes off a row, a new page. */
enum { SW_STILL, SW_POP, SW_DASH, SW_PAGE };
static struct {
    u32 kind, step;
    u64 next_ms;
} sw_anim;
static u32 sw_seen_place, sw_seen_row;
static u8 sw_seen;

#define SW_STICKS 24U
struct sw_stick { short x, y; u8 id; };
static struct {
    struct sw_stick stick[SW_STICKS];
    u32 count, deck, next;
    int x, y; /* the one being placed, its middle */
    u8 loaded, changed, tried_run, kept; /* kept: the card's file (kept.h) */
    u64 check_ms, give_up_ms;
} sw_wall;

static struct {
    char zone[64];
    u8 known, twelve;
} sw_clock;

static struct sw_op *sw_new(u32 kind, int x, int y, int w, int h, u32 colour) {
    static struct sw_op spare;
    struct sw_op *op = sw_op_count < SW_OPS ? &sw_op[sw_op_count++] : &spare;
    *op = (struct sw_op){0, colour, (short)x, (short)y, (short)w, (short)h, 0, (u8)kind, 0, 0};
    return op;
}

static void sw_box(int x, int y, int w, int h, u32 colour) {
    if (w > 0 && h > 0) (void)sw_new(SW_BOX, x, y, w, h, colour);
}

/* A smooth mark (bird-marks.h). */
static void sw_mark_put(int x, int y, const u8 *mask, int w, int h, u32 colour) {
    sw_new(SW_MARK, x, y, w, h, colour)->text = (const char *)mask;
}

static void sw_slab(int x, int y, int w, int h, int skew, u32 colour) {
    sw_new(SW_BOX, x, y, w, h, colour)->skew = (signed char)skew;
}

static void sw_picture_of(int x, int y, u32 id) {
    const struct sw_sprite *sprite = &sw_sprite[id];
    sw_new(SW_PICT, x, y, sprite->w, sprite->h, 0U)->id = (u8)id;
}

static void sw_middle_of(int cx, int cy, u32 id) {
    sw_picture_of(cx - sw_sprite[id].w / 2, cy - sw_sprite[id].h / 2, id);
}

/* ---- words ---- */

#define SW_S 0U
#define SW_M 1U
#define SW_L 2U
#define SW_HUGE 3U /* L twice the size */
static const struct sw_font *const sw_fonts[3] = {&sw_font_s, &sw_font_m, &sw_font_l};
static const u8 sw_cap[4] = {14, 20, 32, 64};

/* A language with letters of its own is drawn in the launcher's 5x7, the whole
 * word, so that no word is in two hands. */
static int sw_plain(const char *text) {
    if (look_marked(text)) return 1;
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static int sw_dot(u32 font) { return font == SW_S ? 2 : font == SW_M ? 3 : font == SW_L ? 4 : 9; }

static u32 sw_code(char c) {
    u32 code = (u8)c;
    if (code >= 'a' && code <= 'z') code -= 32U;
    return code >= 32U && code <= 95U ? code - 32U : (u32)('?' - 32);
}

static int sw_step_of(u32 font, char c) {
    u32 size = font < SW_HUGE ? font : SW_L, scale = font < SW_HUGE ? 1U : 2U;
    return sw_fonts[size]->glyph[sw_code(c)].advance * (int)scale;
}

/* How many bytes of a plain text a glyph takes. */
static u32 sw_plain_bytes(const char *text) {
    u8 c = (u8)*text;
    return language_byte((char)c) && c < 0x20U && c > menu_glyphs[0] && (u8)text[1] >= 0x80U ? 2U : 1U;
}

static int sw_advance(u32 font, const char *text, int plain) {
    if (!plain) return sw_step_of(font, *text);
    return (sw_plain_bytes(text) == 2U ? 8 : 6) * sw_dot(font);
}

static int sw_width(u32 font, const char *text) {
    int plain = sw_plain(text), width = 0;
    while (*text) {
        width += sw_advance(font, text, plain);
        text += plain ? sw_plain_bytes(text) : 1U;
    }
    return width;
}

/* Text made here must outlive the frame's description. */
static const char *sw_keep(const char *text, u32 length, int dots) {
    char *to = sw_pool + sw_pool_used;
    if (length + 3U > SW_POOL - sw_pool_used) return "";
    for (u32 i = 0U; i < length; i++) to[i] = text[i];
    if (dots) to[length++] = '.', to[length++] = '.';
    to[length] = 0;
    sw_pool_used += length + 1U;
    return to;
}

/* How much of a text fits in room, and its width. */
static u32 sw_fit(u32 font, const char *text, int room, int *width) {
    int plain = sw_plain(text), used = 0;
    u32 at = 0U;
    while (text[at]) {
        int step = sw_advance(font, text + at, plain);
        if (used + step > room) break;
        used += step;
        at += plain ? sw_plain_bytes(text + at) : 1U;
    }
    *width = used;
    return at;
}

/* One line with the top of its capitals at y, cut with ".." where it is too
 * long. Returns its width. */
static int sw_text(u32 font, int x, int y, const char *text, u32 colour, int room) {
    int width;
    u32 length = sw_fit(font, text, room, &width);
    if (text[length]) {
        length = sw_fit(font, text, room - 2 * sw_step_of(font, '.') - 2, &width);
        text = sw_keep(text, length, 1);
        width = sw_width(font, text);
    } else {
        text = sw_keep(text, length, 0);
    }
    int high = sw_cap[font];
    struct sw_op *op = sw_new(SW_WORDS, x, y, width + high / 3 + 4, high + high / 3 + 4, colour);
    op->text = text;
    op->font = (u8)font;
    return width;
}

/* The same with a hard shadow, as a comic letters a title. */
static int sw_loud(u32 font, int x, int y, const char *text, u32 colour, u32 shadow, int room) {
    int off = font >= SW_L ? 3 : 2;
    (void)sw_text(font, x + off, y + off, text, shadow, room);
    return sw_text(font, x, y, text, colour, room);
}

static void sw_text_middle(u32 font, int x, int w, int y, const char *text, u32 colour) {
    int width = sw_width(font, text);
    if (width > w) width = w;
    (void)sw_text(font, x + (w - width) / 2, y, text, colour, w);
}

static void sw_text_right(u32 font, int end, int y, const char *text, u32 colour, int room) {
    int width = sw_width(font, text);
    if (width > room) width = room;
    (void)sw_text(font, end - width, y, text, colour, width);
}

/* ---- drawing into a strip ---- */

static u32 sw_mix(u32 under, u32 over, u32 cover /* of 256 */) {
    u32 rest = 256U - cover;
    return (((over & 0xff00ffU) * cover + (under & 0xff00ffU) * rest) >> 8 & 0xff00ffU) |
           (((over & 0x00ff00U) * cover + (under & 0x00ff00U) * rest) >> 8 & 0x00ff00U);
}

static void sw_fill(int x, int y, int w, int h, u32 colour) {
    int end_y = y + h, end_x = x + w;
    if (x < 0) x = 0;
    if (end_x > SW_W) end_x = SW_W;
    if (y < sw_top) y = sw_top;
    if (end_y > sw_top + SW_STRIP) end_y = sw_top + SW_STRIP;
    for (; y < end_y; y++) {
        u32 *at = sw_strip + (y - sw_top) * SW_W;
        typedef u32 sw_four __attribute__((vector_size(16), aligned(4), may_alias));
        sw_four fill = {colour, colour, colour, colour};
        int i = x;
        for (; i + 4 <= end_x; i += 4) *(sw_four *)(at + i) = fill;
        for (; i < end_x; i++) at[i] = colour;
    }
}

static void sw_draw_box(const struct sw_op *op) {
    if (!op->skew) {
        sw_fill(op->x, op->y, op->w, op->h, op->colour);
        return;
    }
    for (int row = 0; row < op->h; row++) {
        int y = op->y + row;
        if (y < sw_top || y >= sw_top + SW_STRIP) continue;
        sw_fill(op->x + op->skew * (op->h - 1 - row) / (op->h > 1 ? op->h - 1 : 1), y, op->w, 1,
                op->colour);
    }
}

/* A sticker's print: dots of a darker ink that grow to its lower right. */
static void sw_dots(u32 *to, int from, int end, const struct sw_op *op,
                    const struct sw_sprite *sprite, int row, u32 colour) {
    u32 ink = ((colour >> 2 & 0x3f3f3fU) * 3U) + (colour >> 4 & 0x0f0f0fU);
    int line = row / 6, v = row % 6, shift = (line & 1) * 3;
    int centre = op->x + sprite->w / 2 - (row - sprite->h / 2) * 2;
    /* Each of the three dot sizes occupies one contiguous slant interval.
     * The ink repeats every six pixels; visit only the marked spans. */
    for (int size = 2; size <= 4; size++) {
        if (v >= size) continue;
        int first = centre + (size == 2 ? 13 : size == 3 ? 31 : 49);
        int last = size == 2 ? centre + 31 : size == 3 ? centre + 49 : end;
        if (first < from) first = from;
        if (last > end) last = end;
        if (first >= last) continue;
        int low = size == 4 && (v == 0 || v == 3) ? 1 : 0;
        int high = low ? 3 : size;
        int phase = (first - op->x + shift) % 6;
        int start = first - phase + low;
        for (; start < last; start += 6) {
            int a = start < first ? first : start;
            int b = start + high - low < last ? start + high - low : last;
            for (int i = a; i < b; i++) to[i] = ink;
        }
    }
}

static void sw_draw_sprite(const struct sw_op *op) {
    const struct sw_sprite *sprite = &sw_sprite[op->id];
    int first = sw_top - op->y, last = sw_top + SW_STRIP - op->y;
    if (first < 0) first = 0;
    if (last > sprite->h) last = sprite->h;
    for (int row = first; row < last; row++) {
        const u8 *run = sprite->data + sprite->row[row];
        u32 *to = sw_strip + (op->y + row - sw_top) * SW_W;
        for (int x = 0; x < sprite->w; run += 2) {
            u32 colour = sprite->palette[run[1]], cover = colour >> 24;
            int from = op->x + x, end = from + run[0];
            x += run[0];
            if (!cover) continue;
            if (from < 0) from = 0;
            if (end > SW_W) end = SW_W;
            if (cover >= 250U) {
                for (int i = from; i < end; i++) to[i] = colour & 0xffffffU;
                if (run[1] == sprite->dotted) sw_dots(to, from, end, op, sprite, row, colour);
            } else
                for (int i = from; i < end; i++) to[i] = sw_mix(to[i], colour & 0xffffffU, cover);
        }
    }
}

static void sw_point(int x, int y, u32 colour, u32 cover) {
    if (x < 0 || x >= SW_W || y < sw_top || y >= sw_top + SW_STRIP) return;
    u32 *at = sw_strip + (y - sw_top) * SW_W + x;
    *at = cover >= 15U ? colour : sw_mix(*at, colour, cover * 17U);
}

static void sw_draw_words(const struct sw_op *op) {
    u32 font = op->font, size = font < SW_HUGE ? font : SW_L, scale = font < SW_HUGE ? 1U : 2U;
    const struct sw_font *set = sw_fonts[size];
    const char *text = op->text;
    int plain = sw_plain(text), x = op->x;
    for (; *text; text += plain ? sw_plain_bytes(text) : 1U) {
        int step = sw_advance(font, text, plain);
        if (plain) {
            int dot = sw_dot(font), top = op->y;
            u8 c = (u8)*text;
            if (sw_plain_bytes(text) == 2U) {
                u32 index = (c - menu_glyphs[0] - 1U) * 128U + ((u8)text[1] - 0x80U);
                const u8 *points = index < menu_wide_glyphs
                                       ? menu_glyphs + 1U + menu_glyphs[0] * 8U + index * 24U : 0;
                int half = dot / 2 ? dot / 2 : 1;
                for (int row = 0; points && row < 12; row++) {
                    u32 bits = (u32)points[row * 2] | (u32)points[row * 2 + 1] << 8;
                    for (int column = 0; column < 12; column++)
                        if (bits >> (11 - column) & 1U)
                            sw_fill(x + column * half, top + row * half, half + 1, half, op->colour);
                }
            } else {
                const u8 *glyph_rows = 0;
                u32 mark = 0U;
                if (language_byte((char)c)) {
                    if (c < 0x20U && c <= menu_glyphs[0]) {
                        glyph_rows = menu_glyphs + 1U + (c - 1U) * 8U + 1U;
                        mark = menu_glyphs[1U + (c - 1U) * 8U];
                    }
                } else if (c != ' ') {
                    glyph_rows = find_glyph((char)c)->row;
                    if ((u32)(c - 'a') < sizeof(font_mark)) mark = font_mark[c - 'a'];
                }
                for (int row = 0; glyph_rows && row < 8; row++) {
                    u32 bits = row ? glyph_rows[row - 1] : mark;
                    for (u32 column = 0U; column < 5U; column++)
                        if (bits >> (4U - column) & 1U)
                            sw_fill(x + (int)column * dot, top + (row - 1) * dot, dot + 1, dot,
                                    op->colour);
                }
            }
        } else {
            const struct sw_glyph *glyph = &set->glyph[sw_code(*text)];
            int first = (sw_top - op->y) / (int)scale, last = (sw_top + SW_STRIP - 1 - op->y) / (int)scale;
            if (first < 0) first = 0;
            if (last >= glyph->h) last = glyph->h - 1;
            const u8 *bits = set->bits + glyph->at;
            if (scale == 1U) {
                int left = x < 0 ? -x : 0, right = x + glyph->w > SW_W ? SW_W - x : glyph->w;
                for (int row = first; row <= last && left < right; row++) {
                    int at = op->y + row;
                    if (at < sw_top || at >= sw_top + SW_STRIP) continue;
                    u32 *out = sw_strip + (at - sw_top) * SW_W;
                    u32 index = (u32)(row * glyph->w + left);
                    for (int col = left; col < right; col++, index++) {
                        u32 cover = bits[index >> 1] >> (index & 1U ? 4U : 0U) & 15U;
                        if (cover) out[x + col] = cover >= 15U ? op->colour :
                                                  sw_mix(out[x + col], op->colour, cover * 17U);
                    }
                }
            } else {
                for (int row = first; row <= last; row++)
                    for (int column = 0; column < glyph->w; column++) {
                        u32 index = (u32)(row * glyph->w + column);
                        u32 cover = bits[index >> 1] >> (index & 1U ? 4U : 0U) & 15U;
                        if (!cover) continue;
                        for (u32 sy = 0U; sy < scale; sy++)
                            for (u32 sx = 0U; sx < scale; sx++)
                                sw_point(x + column * (int)scale + (int)sx, op->y + row * (int)scale + (int)sy,
                                         op->colour, cover);
                    }
            }
        }
        x += step;
    }
}

/* Stripes, dots, zigzags or checks over a cover. */
static void sw_draw_pattern(const struct sw_op *op) {
    int first = op->y > sw_top ? op->y : sw_top;
    int last = op->y + op->h < sw_top + SW_STRIP ? op->y + op->h : sw_top + SW_STRIP;
    int period = op->id == 0U ? 28 : op->id == 1U ? 22 : op->id == 2U ? 40 : 48;
    for (int y = first; y < last; y++) {
        int v = y - op->y;
        u64 mask = 0U;
        /* The pattern repeats horizontally. Evaluate one period, then
         * paint only its runs in the clipped row. */
        for (int u = 0; u < period; u++) {
            int on;
            if (op->id == 0U) {
                on = (u + v) % 28 < 11;
            } else if (op->id == 1U) {
                int du = (u + (v / 22 & 1) * 11) % 22 - 11, dv = v % 22 - 11;
                on = du * du + dv * dv < 30;
            } else if (op->id == 2U) {
                on = (v + (u < 20 ? u : 40 - u)) % 34 < 9;
            } else {
                on = ((u / 24) ^ (v / 24)) & 1;
            }
            if (on) mask |= 1UL << u;
        }
        while (mask) {
            int start = (int)__builtin_ctzl(mask), end = start + 1;
            while (end < period && (mask >> end & 1U)) end++;
            mask &= ~(((1UL << (end - start)) - 1U) << start);
            for (int u = start; u < op->w && op->x + u < SW_W; u += period) {
                int n = end - start;
                if (n > op->w - u) n = op->w - u;
                sw_fill(op->x + u, y, n, 1, op->colour);
            }
        }
    }
}

static void sw_compose(void) {
    const struct sw_deck *deck = &sw_decks[sw_wall.deck];
    for (int y = 0; y < SW_STRIP; y++) {
        u32 *at = sw_strip + y * SW_W;
        int line = sw_top + y, v = line % 12;
        /* Comic paper is exactly periodic in twelve pixels. Write each
         * completed period once, rather than re-painting the dots. */
        typedef u32 sw_four __attribute__((vector_size(16), aligned(4), may_alias));
        sw_four back = {deck->back,deck->back,deck->back,deck->back};
        if (v >= 1 && v <= 4) {
            sw_four p[3] = {back,back,back};
            int start = (line / 12 & 1) ? 6 : 0;
            for (int i = v == 1 || v == 4 ? 1 : 0; i < (v == 1 || v == 4 ? 3 : 4); i++)
                p[(start + i) / 4][(start + i) % 4] = deck->dot;
            for (int x = 0; x < SW_W; x += 12) {
                *(sw_four *)(at + x) = p[0];
                *(sw_four *)(at + x + 4) = p[1];
                *(sw_four *)(at + x + 8) = p[2];
            }
        } else {
            for (int x = 0; x < SW_W; x += 8) {
                *(sw_four *)(at + x) = back;
                *(sw_four *)(at + x + 4) = back;
            }
        }
    }
    for (u32 i = 0U; i < sw_op_count; i++) {
        const struct sw_op *op = &sw_op[i];
        /* A marked letter of the menu's reaches a dot above its words. */
        if (op->y >= sw_top + SW_STRIP + (op->kind == SW_WORDS ? 9 : 0) || op->y + op->h + 3 < sw_top) continue;
        if (op->kind == SW_BOX) sw_draw_box(op);
        else if (op->kind == SW_PICT) sw_draw_sprite(op);
        else if (op->kind == SW_WORDS) sw_draw_words(op);
        else if (op->kind == SW_MARK) {
            for (int y = 0; y < op->h; y++) {
                int row = op->y + y - sw_top;
                if (row >= 0 && row < SW_STRIP)
                    bar_blend_row(sw_strip + row * SW_W + op->x,
                                  (const u8 *)op->text + y * op->w, op->w, op->colour);
            }
        }
        else sw_draw_pattern(op);
    }
}

/* A strip to the screen, around the picture. */
static void sw_copy(void) {
    for (int y = 0; y < SW_STRIP; y++) {
        const u64 *from = (const u64 *)(const void *)(sw_strip + y * SW_W);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)(sw_top + y) * RG34XX_FB_STRIDE);
        int skip = SW_W / 2, past = SW_W / 2;
        if (sw_pic.w && sw_top + y >= sw_pic.y && sw_top + y < sw_pic.y + sw_pic.h) {
            skip = sw_pic.x / 2;
            past = (sw_pic.x + sw_pic.w) / 2;
        }
        int x = 0;
        for (; x + 4 <= skip; x += 4) {
            *(volatile xrgb_quad *)(to + x) = *(const xrgb_quad *)(from + x);
            *(volatile xrgb_quad *)(to + x + 2) = *(const xrgb_quad *)(from + x + 2);
        }
        for (; x < skip; x++) to[x] = from[x];
        for (x = past; x + 4 <= SW_W / 2; x += 4) {
            *(volatile xrgb_quad *)(to + x) = *(const xrgb_quad *)(from + x);
            *(volatile xrgb_quad *)(to + x + 2) = *(const xrgb_quad *)(from + x + 2);
        }
        for (; x < SW_W / 2; x++) to[x] = from[x];
    }
    BIRD_PROFILE_RECTANGLE(0, sw_top, SW_W, SW_STRIP);
}

static u32 sw_hash_step(u32 hash, u32 value) { return (hash ^ value) * 16777619U; }

/* Writes the strips whose shapes changed. */
static void sw_present(void) {
    for (u32 strip = 0U; strip < SW_STRIPS; strip++) {
        u32 hash = sw_hash_step(2166136261U, sw_wall.deck);
        sw_top = (int)strip * SW_STRIP;
        for (u32 i = 0U; i < sw_op_count; i++) {
            const struct sw_op *op = &sw_op[i];
            if (op->y >= sw_top + SW_STRIP + (op->kind == SW_WORDS ? 9 : 0) || op->y + op->h + 3 < sw_top) continue;
            hash = sw_hash_step(hash, (u32)(u16)op->x | (u32)(u16)op->y << 16);
            hash = sw_hash_step(hash, (u32)(u16)op->w | (u32)(u16)op->h << 16);
            hash = sw_hash_step(hash, op->colour);
            hash = sw_hash_step(hash, (u32)op->kind | (u32)op->font << 8 | (u32)op->id << 16 |
                                          (u32)(u8)op->skew << 24);
            for (const char *at = op->text; at && *at; at++) hash = sw_hash_step(hash, (u8)*at);
        }
        if (sw_pic.w && sw_pic.y < sw_top + SW_STRIP && sw_pic.y + sw_pic.h > sw_top)
            hash = sw_hash_step(hash, (u32)(u16)sw_pic.x | (u32)(u16)sw_pic.w << 16);
        if (!hash) hash = 1U;
        if (hash == sw_shown[strip]) continue;
        sw_shown[strip] = hash;
        sw_compose();
        sw_copy();
    }
}

/* ---- the clock and the wall's file, once applications are ready ---- */

struct sw_date { u32 month, day, hour, minute, weekday; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct sw_date sw_date_of(long seconds, u32 *year) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct sw_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.weekday = (u32)((days + 4) % 7);
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    *year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    return date;
}

static long sw_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long sw_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = sw_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? sw_days((long)year + 1, 1, 1) : sw_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long sw_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]), year;
    const struct xmb_rule *rule;
    long start, end;
    int summer;
    for (const char *at = sw_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    (void)sw_date_of(utc + rule->std * 60L, &year);
    start = sw_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = sw_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

static void sw_read_clock(void) {
    char text[1024];
    long count;
    sw_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(sw_clock.zone) && line[5 + n] > ' ') {
                sw_clock.zone[n] = line[5 + n];
                n++;
            }
            sw_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) sw_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* The wall is each player's own, beside their favorites (docs/PLAYERS.md). */
#define SW_WALL_PATH "/storage/bird-data/Bird/state/swift"
#define SW_WALL_TEMP "/storage/bird-data/Bird/state/swift.tmp"
/* A copy in memory, so that the menu after a game starts in the person's
 * colours without reading the card first. */
#define SW_WALL_RUN "/run/bird/swift-wall"
#define SW_APPS_MARKER "/run/bird/application-contract-ready"

static u32 sw_number(const char **at) {
    u32 value = 0U;
    while (**at == ' ') (*at)++;
    while (**at >= '0' && **at <= '9' && value < 100000U) value = value * 10U + (u32)(*(*at)++ - '0');
    return value;
}

static int sw_line_ends(const char *at) { return *at == '\n' || *at == '\r'; }

/* "t DECK" and a line "s ID X Y" for each sticker, each with its end. Anything
 * else is passed by. Returns what read_small_file did. */
static long sw_read_wall(const char *path, char text[512]) {
    long count = read_small_file(path, text, 512U);
    const char *at = text, *end = text + count;
    if (count <= 0) return count;
    sw_wall.count = 0U;
    while (at < end) {
        char kind = *at++;
        if (kind == 't') {
            u32 deck = sw_number(&at);
            if (deck < SW_DECKS && sw_line_ends(at)) sw_wall.deck = deck;
        } else if (kind == 's' && sw_wall.count < SW_STICKS) {
            u32 id = sw_number(&at), x = sw_number(&at), y = sw_number(&at);
            if (id < SW_DECALS && x < SW_W && y < SW_H && sw_line_ends(at))
                sw_wall.stick[sw_wall.count++] = (struct sw_stick){(short)x, (short)y, (u8)id};
        }
        while (at < end && *at != '\n') at++;
        at++;
    }
    return count;
}

static u32 sw_write_down(char text[512]) {
    u32 length = 0U;
    text[length++] = 't';
    text[length++] = ' ';
    length = append_number(text, length, sw_wall.deck);
    text[length++] = '\n';
    for (u32 i = 0U; i < sw_wall.count && length + 16U < 512U; i++) {
        const struct sw_stick *stick = &sw_wall.stick[i];
        text[length++] = 's';
        text[length++] = ' ';
        length = append_number(text, length, stick->id);
        text[length++] = ' ';
        length = append_number(text, length, (u32)stick->x);
        text[length++] = ' ';
        length = append_number(text, length, (u32)stick->y);
        text[length++] = '\n';
    }
    return length;
}

static void sw_keep_wall(const char *text, u32 length) {
    long fd = fixed_create(SW_WALL_RUN, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    if (fd < 0) return;
    (void)write_exact((int)fd, text, length);
    sys_close((int)fd);
}

static void sw_save_wall(void) {
    char text[512];
    if (!sw_wall.changed) return;
    u32 length = sw_write_down(text);
    sw_keep_wall(text, length);
    /* A write that failed is tried again when the wall is next left. */
    if (!kept_store(person_path(SW_WALL_TEMP), person_path(SW_WALL_PATH), text, length, &sw_wall.kept))
        sw_wall.changed = 0;
}

/* The card is left alone until applications are ready (docs/FRONTENDS.md,
 * Adding one), for at most ten seconds. 1: just read. */
static int sw_load(u64 now) {
    long fd;
    if (sw_wall.loaded || !storage_ready || now < sw_wall.check_ms) return 0;
    sw_wall.check_ms = now + 100U;
    if (!sw_wall.give_up_ms) sw_wall.give_up_ms = now + 10000U;
    fd = fixed_open(SW_APPS_MARKER, O_RDONLY);
    if (fd >= 0) sys_close((int)fd);
    else if (now < sw_wall.give_up_ms) return 0;
    sw_wall.loaded = 1;
    sw_read_clock();
    sw_wall.count = 0U;
    sw_wall.deck = 0U;
    char was[512], text[512];
    long count = sw_read_wall(person_path(SW_WALL_PATH), was);
    u32 length = sw_write_down(text), same = 0U;
    while (same < length && was[same] == text[same]) same++;
    sw_wall.kept = kept_after(count, count == (long)length && same == length);
    sw_keep_wall(text, length);
    return 1;
}

/* ---- what stands for an item ---- */

static u32 sw_root_of(u32 item) {
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0U;
    u32 node = item & ITEM_INDEX;
    /* The roots' stickers are first, in the order of their nodes. */
    return node && node <= MENU_NODE_COLLECTIONS ? node : 0U;
}

static u32 sw_icon_of(u32 item) {
    if (item == ITEM_NONE) return SW_ICON_DOC;
    if (item >= ITEM_NEW_COLLECTION) return SW_ICON_FOLDER;
    if (item >= ITEM_COLLECTION) return SW_ICON_COLLECTIONS;
    if (item >= ITEM_SYSTEM) return SW_ICON_FOLDER;
    if (item < ITEM_MEDIA) return SW_ICON_GAME;
    if (item < ITEM_NODE) return SW_ICON_DOC;
    u32 node = item & ITEM_INDEX;
    if (node == MENU_NODE_FAVORITES) return SW_ICON_STAR;
    if (node == MENU_NODE_COLLECTIONS) return SW_ICON_COLLECTIONS;
    if (menu_node[node].app) return SW_ICON_PROGRAM;
    if (menu_node[node].parent == MENU_NODE_QUIT) return SW_ICON_QUIT;
    if (node == MENU_NODE_PLAY_SEARCH) return SW_ICON_SEARCH;
    switch (menu_node[node].kind) {
    case MENU_KIND_SETTING: return SW_ICON_SETTING;
    case MENU_KIND_INFO: return SW_ICON_NOTE;
    case MENU_KIND_POWER: return SW_ICON_QUIT;
    case MENU_KIND_OPEN: return SW_ICON_PROGRAM;
    default: return SW_ICON_FOLDER;
    }
}

/* A cover made from a name, for a thing that has no picture: its colour and its
 * pattern come from the name, so it looks the same every time. */
static void sw_cover(int x, int y, int w, int h, const char *name, u32 font) {
    static const u32 colours[8] = {0xff5470U, 0x30b8f0U, 0xf09c18U, 0x9a62f4U,
                                   0x28c070U, 0xf46c28U, 0x18bca8U, 0x5c80f8U};
    u32 hash = 2166136261U, count = 0U;
    char letters[3];
    const char *word = name;
    for (const char *at = name; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    if ((word[0] | 32) == 't' && (word[1] | 32) == 'h' && (word[2] | 32) == 'e' && word[3] == ' ')
        word += 4;
    /* The first letters of the first two words, or the first two letters. */
    for (const char *at = word; *at && count < 2U; at++) {
        if (*at == '(' || *at == '[') break;
        if (*at != ' ' && *at != '-' && *at != '_' && (at == word || at[-1] == ' ' || at[-1] == '-'))
            letters[count++] = *at;
    }
    if (count == 1U && word[1] && word[1] != ' ') letters[count++] = word[1];
    letters[count] = 0;
    u32 colour = colours[hash >> 4 & 7U];
    u32 deep = (colour >> 2 & 0x3f3f3fU) * 3U;
    sw_box(x + 8, y + 8, w, h, 0x0c0a16U);
    sw_box(x, y, w, h, SW_WHITE);
    sw_box(x + 6, y + 6, w - 12, h - 12, colour);
    sw_new(SW_PATTERN, x + 6, y + 6, w - 12, h - 12, deep)->id = (u8)(hash >> 9 & 3U);
    if (count && !sw_plain(letters)) {
        int width = sw_width(font, letters), high = sw_cap[font];
        sw_slab(x + (w - width) / 2 - 14, y + (h - high) / 2 - 14, width + 22, high + 30, 10, SW_INK);
        (void)sw_loud(font, x + (w - width) / 2, y + (h - high) / 2, letters, SW_WHITE,
                      colour, width + 8);
    }
    /* a strip of tape holds it */
    sw_slab(x + w / 2 - 30, y - 8, 60, 18, 8, 0xe8e0c0U);
}

/* A name under its cover, on at most three lines broken between words. */
static int sw_name_below(int x, int w, int y, const char *name) {
    for (u32 line = 0U; line < 3U && *name; line++, y += 22) {
        int width;
        u32 length = sw_fit(SW_S, name, w, &width);
        if (name[length] && line < 2U) {
            u32 back = length;
            while (back && name[back] != ' ') back--;
            if (back) length = back;
        }
        if (name[length] && line == 2U) {
            (void)sw_text(SW_S, x, y, name, SW_WHITE, w);
            return y + 22;
        }
        if (!length) return y;
        const char *part = sw_keep(name, length, 0);
        sw_text_middle(SW_S, x, w, y, part, SW_WHITE);
        name += length;
        while (*name == ' ') name++;
    }
    return y;
}

/* What is known of the game, under its name. */
static void sw_told(int x, int w, int y) {
    struct look_lines told;
    if (!look_lines(&told, in_small)) return;
    sw_text_middle(SW_S, x, w, y + 4, sw_keep(told.who, (u32)string_length(told.who), 0), SW_SOFT);
    if (told.what[0])
        sw_text_middle(SW_S, x, w, y + 26, sw_keep(told.what, (u32)string_length(told.what), 0),
                       SW_FAINT);
}

/* ---- the bars ---- */

/* A button's name on a black disc, or a longer black tag. Returns its end. */
static int sw_key(int x, int y, const char *button) {
    int width = sw_width(SW_S, button), w = width > 12 ? width + 14 : 24;
    sw_box(x + 3, y - 1, w - 6, 24, bird_key_fill(button, SW_INK));
    sw_box(x, y + 2, w, 18, bird_key_fill(button, SW_INK));
    sw_text_middle(SW_S, x, w, y + 4, bird_key_mark(button), bird_key_ink(button, SW_WHITE));
    bird_key_over(button, x + w / 2, y + 11, 20, bird_key_ink(button, SW_WHITE), sw_box);
    return x + w + 6;
}

static int sw_hint(int x, const char *button, const char *word) {
    x = sw_key(x, 454, button);
    return x + sw_text(SW_S, x, 458, word, SW_WHITE, 170) + 20;
}

static void sw_status_bar(int right_only) {
    struct timespec now = {0, 0};
    char text[16];
    u32 length, year;
    int end = 708;
    if (sw_clock.known && bar_clock()) {
        (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
        struct sw_date date = sw_date_of((long)now.sec + sw_offset((long)now.sec), &year);
        if (sw_clock.twelve) date.hour = date.hour % 12U ? date.hour % 12U : 12U;
        length = append_number(text, 0U, date.hour);
        text[length++] = ':';
        if (date.minute < 10U) text[length++] = '0';
        length = append_number(text, length, date.minute);
        text[length] = 0;
        sw_text_right(SW_M, end, 14, text, SW_WHITE, 100);
        end -= sw_width(SW_M, text) + 18;
    }
    if (battery_percent >= 0 && battery_percent <= 100) {
        if (bar_battery_icon()) {
            int x = end - 34;
            sw_box(x, 15, 30, 18, SW_WHITE);
            sw_box(x + 30, 20, 4, 8, SW_WHITE);
            sw_box(x + 3, 18, 24, 12, SW_INK);
            sw_box(x + 3, 18, battery_percent * 24 / 100, 12,
                   charging_state == 1 ? 0x4ade80U : battery_percent <= 15 ? 0xf05252U
                                                                          : sw_decks[sw_wall.deck].accent);
            end = x - 8;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            sw_text_right(SW_S, end, 17, text, SW_WHITE, 70);
            end -= sw_width(SW_S, text) + 10;
        }
    }
    (void)draw_bar_smooth(sw_mark_put, end, 15, SW_WHITE, BAR_BOLD);
    if (right_only) return;
    sw_slab(10, 8, 116, 32, 8, sw_decks[sw_wall.deck].accent);
#ifdef BIRD_GOODBYE
    (void)sw_text(SW_M, 24, 14, LOOK_UNSAID(""), SW_INK, 100);
#else
    (void)sw_text(SW_M, 24, 14, menu_node[MENU_NODE_HOME].label, SW_INK, 100);
#endif
}

static void sw_bottom_bar(void) {
    const char *action = selected_action();
    int x = 14;
    sw_box(0, 448, SW_W, 32, sw_decks[sw_wall.deck].panel);
    sw_box(0, 446, SW_W, 2, SW_INK);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = sw_hint(x, "B", menu_word[WORD_KEEP]);
        (void)sw_hint(x, "A", menu_word[WORD_REPLACE]);
        return;
    }
    if (view != VIEW_MENU || menu_page)
        x = sw_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                      selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    if (action) x = sw_hint(x, "A", action);
    if (selected_can_be_favorite())
        x = sw_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
    if (view != VIEW_CHOICES && random_scope() != RANDOM_NONE) (void)sw_hint(x, "X", menu_word[WORD_RANDOM]);
}

/* What is queued, or the note about the selected row. */
static void sw_status(int x, int y, int w) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE &&
        pending_replacement != PENDING_REPLACEMENT_CONFIRM) {
        int at = sw_text(SW_S, x, y, menu_word[WORD_QUEUED], sw_decks[sw_wall.deck].accent, 160);
        (void)sw_text(SW_S, x + at + 12, y, pending_launch_name(&pending_launch), SW_WHITE,
                      w - at - 12);
        return;
    }
    const char *note = selected_note();
    if (note) (void)sw_text(SW_S, x, y, note, SW_SOFT, w);
}

/* ---- Home ---- */

#define SW_PER_HOME 9U

/* The middle of the sticker of a cell; a page that is not full stands in the middle. */
static void sw_cell(u32 cell, u32 shown, int *cx, int *cy) {
    u32 row = cell / 3U, rows = (shown + 2U) / 3U;
    u32 in_row = shown - row * 3U < 3U ? shown - row * 3U : 3U;
    *cx = 360 + ((int)(cell % 3U) * 2 - (int)(in_row - 1U)) * 118;
    *cy = 110 + (int)row * 133 + (int)(3U - rows) * 66;
}

static void sw_tile(u32 row, int cx, int cy, int lit) {
    u32 item = item_on_row(row), root = sw_root_of(item);
    const char *name = item_name(item);
    int muted = row_is_muted(row);
    if (!name) return;
    if (root) {
        sw_middle_of(cx, cy, (lit ? SW_LIFT_PLAY : SW_ROOT_PLAY) + (root - 1U) * 2U);
    } else if (lit) {
        sw_cover(cx - 66, cy - 44, 132, 88, name, SW_L);
    } else {
        sw_cover(cx - 56, cy - 38, 112, 76, name, SW_L);
    }
    int width = sw_width(SW_M, name), top = cy + 50;
    if (width > 200) width = 200;
    if (lit) {
        sw_slab(cx - width / 2 - 12 + 4, top - 3, width + 24, 30, 8, SW_INK);
        sw_slab(cx - width / 2 - 12, top - 7, width + 24, 30, 8, sw_decks[sw_wall.deck].accent);
        (void)sw_text(SW_M, cx - width / 2, top - 2, name, SW_INK, 200);
    } else {
        (void)sw_loud(SW_M, cx - width / 2, top, name, muted ? SW_FAINT : SW_WHITE, SW_INK, 200);
    }
}

static void sw_home(void) {
    u32 count = current_count(), first = selection / SW_PER_HOME * SW_PER_HOME;
    u32 shown = count - first < SW_PER_HOME ? count - first : SW_PER_HOME;
    int cx = 360, cy = 240;
    for (u32 i = 0U; i < shown; i++) {
        if (first + i == selection && !sw_wall_on) continue;
        sw_cell(i, shown, &cx, &cy);
        sw_tile(first + i, cx, cy, 0);
    }
    /* The person's own stickers: over the others, under the chosen one. */
    for (u32 i = 0U; i < sw_wall.count; i++)
        sw_middle_of(sw_wall.stick[i].x, sw_wall.stick[i].y, SW_DECAL_0 + sw_wall.stick[i].id);
    if (!sw_wall_on && selection >= first && selection - first < shown) {
        sw_cell(selection - first, shown, &cx, &cy);
        look_chosen(cy - 60, cy + 70);
        if (sw_anim.kind == SW_POP && sw_anim.step) {
            /* strokes that fly out from the sticker */
            u32 colour = sw_decks[sw_wall.deck].accent;
            int far = (int)sw_anim.step * 7, size = 20 - (int)sw_anim.step * 3;
            sw_slab(cx - 98 - far, cy - 34 - far / 2, size + 6, 7, 6, colour);
            sw_slab(cx + 90 + far, cy - 34 - far / 2, size + 6, 7, -6, colour);
            sw_slab(cx - 106 - far, cy + 6, size + 8, 7, 0, colour);
            sw_slab(cx + 98 + far, cy + 6, size + 8, 7, 0, colour);
            sw_slab(cx - 4, cy - 70 - far / 2, 8, size, 4, colour);
        }
        sw_tile(selection, cx, cy, 1);
    }
    if (count > SW_PER_HOME)
        for (u32 i = 0U; i * SW_PER_HOME < count; i++)
            sw_box(694, 210 + (int)i * 18, 12, 12,
                   i == selection / SW_PER_HOME ? sw_decks[sw_wall.deck].accent : SW_FAINT);
}

/* ---- the wall ---- */

/* The sticker already where the new one stands, if one is. */
static u32 sw_under(void) {
    for (u32 i = sw_wall.count; i--;) {
        int dx = sw_wall.stick[i].x - sw_wall.x, dy = sw_wall.stick[i].y - sw_wall.y;
        if (dx > -24 && dx < 24 && dy > -24 && dy < 24) return i;
    }
    return SW_STICKS;
}

static void sw_wall_bar(void) {
    int x = 14, on = sw_under() < sw_wall.count;
    sw_box(0, 448, SW_W, 32, sw_decks[sw_wall.deck].panel);
    sw_box(0, 446, SW_W, 2, SW_INK);
    x = sw_hint(x, "B", menu_word[WORD_BACK]);
    if (on || sw_wall.count < SW_STICKS)
        (void)sw_hint(x, "A", menu_word[on ? WORD_REMOVE : WORD_ADD]);
    /* Start: the next ones in the pile. */
    x = sw_key(330, 454, "START");
    for (u32 i = 0U; i < 3U; i++) {
        u32 id = (sw_wall.next + 1U + i) % SW_DECALS;
        sw_picture_of(x + (int)i * 34, 449, SW_SMALL_0 + id);
    }
    /* Select: the wall's colours. */
    x = sw_key(566, 454, "SELECT");
    for (u32 i = 0U; i < SW_DECKS && x < 712; i++, x += 12)
        sw_box(x, i == sw_wall.deck ? 456 : 460, 9, i == sw_wall.deck ? 18 : 10, sw_decks[i].accent);
}

static void sw_placing(void) {
    int x = sw_wall.x, y = sw_wall.y;
    u32 accent = sw_decks[sw_wall.deck].accent;
    /* corner marks round the one in the hand */
    for (int i = 0; i < 4; i++) {
        int sx = i & 1 ? 1 : -1, sy = i & 2 ? 1 : -1;
        sw_box(sx < 0 ? x - 40 : x + 24, sy < 0 ? y - 40 : y + 36, 16, 4, accent);
        sw_box(sx < 0 ? x - 40 : x + 36, sy < 0 ? y - 40 : y + 24, 4, 16, accent);
    }
    if (sw_under() >= sw_wall.count) sw_middle_of(x, y, SW_DECAL_0 + sw_wall.next);
}

/* ---- the lists ---- */

#define SW_LIST_Y 58
#define SW_ROW_H 41
#define SW_PANEL_W 298

static void sw_row(u32 index, int y, int x, int w, int height) {
    u32 item = item_on_row(index);
    const char *name = item_name(item), *value = 0;
    int lit = index == selection, end = x + w - 10, changes = 0;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 ink = lit ? SW_INK : muted ? SW_FAINT : SW_WHITE;
    char label[64];
    if (!name) return;
    if (lit) {
        sw_slab(x + 4, y + 5, w - 8, height - 5, 8, SW_INK);
        sw_slab(x, y + 1, w - 8, height - 5, 8, sw_decks[sw_wall.deck].accent);
        if (sw_anim.kind == SW_DASH && sw_anim.step) {
            int far = (int)sw_anim.step * 10;
            sw_slab(x + w - 6, y + 4, 40 - far / 2, 5, 3, sw_decks[sw_wall.deck].second);
            sw_slab(x + w - 2 + far / 4, y + 17, 56 - far, 5, 3, SW_WHITE);
            sw_slab(x + w - 8, y + 30, 36 - far / 2, 5, 3, sw_decks[sw_wall.deck].second);
        }
    }
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) {
            const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                               : info_text[node->target];
            u64 size = string_length(node->label);
            if (text[0] && size < string_length(text) && size < sizeof(label)) {
                for (u64 i = 0U; i < size; i++) label[i] = node->label[i];
                label[size] = 0;
                name = label;
                value = text + size;
                while (*value == ' ') value++;
                changes = node->kind == MENU_KIND_SETTING;
            }
        }
    }
    /* on the chosen row, on a white patch so that its colour shows */
    if (lit) sw_slab(x + 9, y + (height - 34) / 2, 32, 33, 4, SW_WHITE);
    sw_picture_of(x + 12, y + (height - 30) / 2, sw_icon_of(item));
    int middle = y + (height - 20) / 2;
    if (value) {
        if (changes) {
            sw_text_right(SW_M, end, middle, ">", ink, 30);
            end -= 18;
        }
        int width = sw_width(SW_M, value);
        if (width > 280) width = 280;
        sw_text_right(SW_M, end, middle, value, ink, width);
        end -= width;
        if (changes) {
            sw_text_right(SW_M, end - 6, middle, "<", ink, 30);
            end -= 20;
        }
        end -= 14;
    } else if (view == VIEW_MENU && !muted && item >= ITEM_NODE && item < ITEM_SYSTEM &&
               (menu_node[item & ITEM_INDEX].kind == MENU_KIND_PAGE ||
                menu_node[item & ITEM_INDEX].kind == MENU_KIND_LIST)) {
        sw_text_right(SW_M, end, middle, ">", ink, 30);
        end -= 24;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        sw_picture_of(end - 30, y + (height - 30) / 2, SW_ICON_STAR);
        end -= 36;
    }
    (void)sw_text(SW_M, x + 52, middle, name, ink, end - x - 52);
}

/* A page of settings needs its width; other pages have room for a panel. */
static int sw_has_values(u32 first, u32 count) {
    if (view != VIEW_MENU) return view == VIEW_ADD;
    for (u32 row = first; row < count && row < first + MENU_PAGE_ROWS; row++) {
        u32 item = item_on_row(row);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM &&
            (menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING ||
             menu_node[item & ITEM_INDEX].kind == MENU_KIND_INFO))
            return 1;
    }
    return 0;
}

/* The chosen thing's cover, big, at the right of its list. */
static void sw_panel(int x) {
    u32 item = item_on_row(selection);
    const char *name = item_name(item);
    int slide = sw_anim.kind == SW_PAGE && sw_anim.step ? (int)(SW_STEPS - sw_anim.step + 1U) * 6 : 0;
    int middle = x + SW_PANEL_W / 2;
    if (view == VIEW_MENU) {
        /* a page of the menu: the root it belongs to */
        u32 node = menu_page;
        while (node && menu_parent(node)) node = menu_parent(node);
        if (node && node <= MENU_NODE_COLLECTIONS)
            sw_middle_of(middle + slide, 220, SW_LIFT_PLAY + (node - 1U) * 2U);
        return;
    }
    if (!name) return;
    if (view_takes_pictures() && picture_width && picture_item == selected_game()) {
        int w = (int)picture_width, h = (int)picture_height;
        int px = (middle - w / 2) & ~1, py = 72;
        sw_box(px - 2, py - 2 + 8, w + 16, h + 16, 0x0c0a16U);
        sw_box(px - 8, py - 8, w + 16, h + 16, SW_WHITE);
        sw_slab(middle - 30, py - 18, 60, 18, 8, 0xe8e0c0U);
        sw_pic.x = (short)px, sw_pic.y = (short)py, sw_pic.w = (short)w, sw_pic.h = (short)h;
        sw_pic.item = picture_item;
        sw_told(x + 8, SW_PANEL_W - 16, sw_name_below(x + 8, SW_PANEL_W - 16, py + h + 20, name));
        return;
    }
    sw_cover(middle - 96 + slide, 78, 192, 232, name, SW_HUGE);
    sw_told(x + 8, SW_PANEL_W - 16, sw_name_below(x + 8, SW_PANEL_W - 16, 334, name));
}

static void sw_list(void) {
    u32 count = current_count(), first = viewport_first(view, selection), length;
    int w = 692, panel = view != VIEW_ADD && !sw_has_values(first, count) && count;
    char text[24];
    if (panel) w = 692 - SW_PANEL_W;
    if (!count && view != VIEW_MENU) {
        (void)sw_text(SW_M, 40, SW_LIST_Y + 14, menu_word[WORD_LOADING], SW_SOFT, 500);
    }
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        sw_row(first + i, SW_LIST_Y + (int)i * SW_ROW_H, 10, w, SW_ROW_H);
    if (count > MENU_PAGE_ROWS) {
        /* where in the list the page is */
        int high = (int)MENU_PAGE_ROWS * SW_ROW_H - 8, thumb = high * (int)MENU_PAGE_ROWS / (int)count;
        if (thumb < 18) thumb = 18;
        int top = (int)((u32)(high - thumb) * first / (count - MENU_PAGE_ROWS ? count - MENU_PAGE_ROWS : 1U));
        if (top > high - thumb) top = high - thumb;
        sw_box(w + 10, SW_LIST_Y + 2, 5, high, SW_INK);
        sw_box(w + 10, SW_LIST_Y + 2 + top, 5, thumb, sw_decks[sw_wall.deck].accent);
        length = append_number(text, 0U, selection + 1U);
        text[length++] = '/';
        length = append_number(text, length, count);
        text[length] = 0;
        sw_text_right(SW_S, 708, 430, text, SW_SOFT, 140);
    }
    if (panel) sw_panel(720 - SW_PANEL_W - 6);
}

/* What was typed, four finds and the keys. */
static void sw_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    sw_box(20, 58, 680, 36, SW_WHITE);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)sw_text(SW_M, 32, 66, text, SW_INK, 560);
    if (search_length && search_count) {
        length = append_number(text, 0U, search_count);
        text[length] = 0;
        sw_text_right(SW_M, 688, 66, text, 0x6c688cU, 100);
    } else {
        (void)sw_text(SW_S, 32, 112,
                      menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT], SW_SOFT, 640);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        sw_row(first + i, 98 + (int)i * 34, 10, 692, 34);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = 62 + (int)search_key_column(key) * 60;
        int top = 240 + (int)search_key_row(key) * 37;
        int w = wide ? 116 : 54;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        sw_slab(x + 3, top + 3, w - 6, 32, 6, SW_INK);
        sw_slab(x, top, w - 6, 32, 6, lit ? sw_decks[sw_wall.deck].accent : sw_decks[sw_wall.deck].panel);
        const char *label = !wide ? sw_keep(letter, 1U, 0)
                                  : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        sw_text_middle(wide ? SW_S : SW_M, x, w, top + (wide ? 9 : 6), label, lit ? SW_INK : SW_WHITE);
    }
}

/* A game's or a system's emulator and power. */
static void sw_choices(void) {
    const char *name = item_name(choices.item);
    if (name) sw_text_middle(SW_M, 20, 680, 86, name, SW_WHITE);
    for (u32 row = 0U; row < current_count(); row++) {
        int top = 150 + (int)row * 90, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 ink = lit ? SW_INK : fixed ? SW_FAINT : SW_WHITE;
        (void)sw_loud(SW_M, 40, top + 12, menu_word[row ? WORD_POWER : WORD_EMULATOR], SW_WHITE, SW_INK, 190);
        sw_slab(256, top + 5, 410, 44, 10, SW_INK);
        sw_slab(250, top, 410, 44, 10, lit ? sw_decks[sw_wall.deck].accent : sw_decks[sw_wall.deck].panel);
        sw_text_middle(SW_M, 290, 340, top + 12,
                       row ? choices_power_text() : choices_core_text(), ink);
        if (!fixed) {
            (void)sw_text(SW_M, 268, top + 12, "<", ink, 30);
            (void)sw_text(SW_M, 640, top + 12, ">", ink, 30);
        }
    }
}

/* "Replace what is queued?", over whatever is on the screen. */
static void sw_alert(void) {
    sw_box(128, 168, 480, 156, SW_INK);
    sw_box(120, 160, 480, 156, SW_WHITE);
    sw_box(126, 166, 468, 144, sw_decks[sw_wall.deck].panel);
    (void)sw_loud(SW_M, 148, 186, menu_word[WORD_REPLACE], sw_decks[sw_wall.deck].accent, SW_INK, 420);
    (void)sw_text(SW_M, 148, 220, pending_launch_name(&pending_launch), SW_WHITE, 420);
    sw_slab(160, 260, 160, 36, 8, SW_INK);
    sw_text_middle(SW_S, 164, 160, 271, menu_word[WORD_KEEP], SW_WHITE);
    sw_slab(380, 260, 190, 36, 8, sw_decks[sw_wall.deck].accent);
    sw_text_middle(SW_S, 384, 190, 271, menu_word[WORD_REPLACE], SW_INK);
}

/* ---- the screen ---- */

static int sw_bare; /* before the buttons work: nothing to press is shown */

static void sw_header(void) {
    char path[64];
    u32 length = current_breadcrumb(path, sizeof(path));
    path[length < sizeof(path) ? length : sizeof(path) - 1U] = 0;
    const char *title = view == VIEW_MENU ? menu_node[menu_page].label
                        : view == VIEW_SEARCH || view == VIEW_CHOICES ? menu_node[view_node()].label
                                                                      : current_sidebar_label();
    int slide = sw_anim.kind == SW_PAGE && sw_anim.step ? (int)(SW_STEPS - sw_anim.step + 1U) * 22 : 0;
    int width = sw_width(SW_L, title);
    if (width > 470) width = 470;
    sw_slab(10 - slide, 8, width + 34, 44, 12, SW_INK);
    sw_slab(6 - slide, 4, width + 34, 44, 12, sw_decks[sw_wall.deck].accent);
    (void)sw_text(SW_L, 26 - slide, 10, title, SW_INK, 470);
    /* the way here, small, when it says more than the title */
    int x = width + 60;
    const char *way = 0;
    if (view == VIEW_ADD) way = item_name(add_item);
    else
        for (u32 i = 0U; i < length; i++)
            if (path[i] == '/') way = path;
    if (way && x < 500) (void)sw_text(SW_S, x, 18, way, SW_SOFT, 540 - x);
    sw_status_bar(1);
}

static void sw_scene(void) {
    sw_op_count = 0U;
    sw_pool_used = 0U;
    sw_pic.w = 0;
    if (sw_bare) {
        sw_status_bar(0);
        return;
    }
    if (view == VIEW_MENU && !menu_page) {
        sw_status_bar(0);
        sw_home();
        if (sw_wall_on) {
            sw_placing();
            sw_wall_bar();
            return;
        }
        sw_status(150, 17, 320);
        sw_bottom_bar();
        /* Start: stickers of one's own. */
        if (menu_lock != MENU_LOCK_KIOSK && sw_root_of(item_on_row(selection)) && sw_wall.loaded &&
            pending_replacement != PENDING_REPLACEMENT_CONFIRM) {
            (void)sw_key(588, 454, "START");
            sw_picture_of(660, 449, SW_SMALL_0);
        }
    } else {
        sw_header();
        if (view == VIEW_SEARCH) sw_search();
        else if (view == VIEW_CHOICES) sw_choices();
        else sw_list();
        sw_status(20, 430, 520);
        sw_bottom_bar();
    }
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        sw_alert();
        sw_pic.w = 0;
    }
}

/* Writes down the screen and puts what changed on it. */
static void sw_draw(void) {
    sw_scene();
    sw_present();
    if (sw_pic.w &&
        (sw_pic.item != sw_pic_seen.item || sw_pic.x != sw_pic_seen.x || sw_pic.w != sw_pic_seen.w ||
         sw_pic.h != sw_pic_seen.h || !sw_pic_seen.w))
        art_draw((u32 *)(fb + (u64)(u32)sw_pic.y * RG34XX_FB_STRIDE) + sw_pic.x, RG34XX_FB_WIDTH,
                 picture_blocks, picture_width, picture_height);
    sw_pic_seen = sw_pic;
    framebuffer_barrier();
}

/* A number that differs between pages, and not between rows of one. */
static u32 sw_place(void) {
    u32 hash = sw_hash_step(2166136261U, view);
    hash = sw_hash_step(hash, view == VIEW_MENU ? menu_page : view_node());
    if (view == VIEW_GAMES) hash = sw_hash_step(hash, active_system);
    if (view == VIEW_MEDIA_ENTRIES) hash = sw_hash_step(hash, active_media_category);
    return hash;
}

/* The page again, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    u32 place;
    if (!look_screen()) return 0;
    if (!sw_wall.tried_run) {
        sw_wall.tried_run = 1;
        char text[512];
        (void)sw_read_wall(SW_WALL_RUN, text);
    }
    (void)sw_load(boot_ms());
    place = sw_place();
    if (view != VIEW_MENU || menu_page) sw_wall_on = 0;
    /* What moves starts with a press that moved; the first frame has it all. */
    if (SW_STEP_MS && sw_seen && look_may_animate() &&
        (place != sw_seen_place || selection != sw_seen_row)) {
        sw_anim.kind = place != sw_seen_place && (view != VIEW_MENU || menu_page) ? SW_PAGE
                       : view == VIEW_MENU && !menu_page ? SW_POP : SW_DASH;
        sw_anim.step = 1U;
        sw_anim.next_ms = boot_ms() + SW_STEP_MS;
    }
    sw_seen_place = place;
    sw_seen_row = selection;
    sw_seen = 1;
    sw_bare = 0;
    sw_draw();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* The whole frame follows at once when the buttons work. Before that, the wall
 * without anything on it. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    sw_bare = 1;
    sw_draw();
    sw_bare = 0;
    pending_render_invalid = 0U;
    return 1;
}

/* Home is a grid of three. Up and down stay in their column and go round it;
 * left and right go round all of them, as in the plain menu. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), cell = selection % SW_PER_HOME;
    if (view != VIEW_MENU || menu_page || !count || !look_screen()) return 0;
    if (sw_wall_on) {
        /* The shoulders must not turn a page under the wall. */
        if (code != H700_BTN_TL && code != H700_BTN_TR) return 0;
        *steps = 0U;
        return 1;
    }
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        *direction = code == BTN_DPAD_LEFT ? -1 : 1;
        *steps = 1U;
        return 1;
    }
    if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) return 0;
    u32 top = selection - cell + cell % 3U, low = top;
    while (low + 3U < count && low + 3U < selection - cell + SW_PER_HOME) low += 3U;
    u32 to = code == BTN_DPAD_UP ? (selection == top ? low : selection - 3U)
                                 : (selection == low ? top : selection + 3U);
    *direction = to < selection ? -1 : 1;
    *steps = to < selection ? selection - to : to - selection;
    return 1;
}

static void sw_move_hand(u32 code) {
    if (code == BTN_DPAD_LEFT && sw_wall.x > 40) sw_wall.x -= 32;
    if (code == BTN_DPAD_RIGHT && sw_wall.x < 680) sw_wall.x += 32;
    if (code == BTN_DPAD_UP && sw_wall.y > 40) sw_wall.y -= 32;
    if (code == BTN_DPAD_DOWN && sw_wall.y < 400) sw_wall.y += 32;
}

/* Start on Home takes a sticker in the hand; Start again the next one. Kiosk
 * mode changes nothing, so it has no wall; Kids mode keeps it, as it shows and
 * opens nothing. */
/* Menu closes this first, so the panel is not drawn before it is let go. */
#define LOOK_MENU_FIRST sw_wall_on
static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (!look_screen()) return 0;
    if (!sw_wall_on) {
        if (code != BTN_START || view != VIEW_MENU || menu_page || menu_lock == MENU_LOCK_KIOSK ||
            !sw_wall.loaded || pending_replacement == PENDING_REPLACEMENT_CONFIRM ||
            !sw_root_of(item_on_row(selection)))
            return 0;
        sw_wall_on = 1;
        sw_wall.x = 360;
        sw_wall.y = 240;
        sw_draw();
        return 1;
    }
    u64 held[12] = {0};
    /* The lock's chord (L1 L2 R1 R2 and Select) is not ours. */
    int chord = code == BTN_SELECT && sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 &&
                (held[H700_BTN_TL / 64] & (15UL << (H700_BTN_TL % 64))) == (15UL << (H700_BTN_TL % 64));
    if (code == BTN_EAST) { /* A: stick it on, or peel off the one there */
        u32 under = sw_under();
        if (under < sw_wall.count) {
            for (u32 i = under + 1U; i < sw_wall.count; i++) sw_wall.stick[i - 1U] = sw_wall.stick[i];
            sw_wall.count--;
            sw_wall.changed = 1;
            chime(CHIME_BACK);
        } else if (sw_wall.count < SW_STICKS) {
            sw_wall.stick[sw_wall.count++] =
                (struct sw_stick){(short)sw_wall.x, (short)sw_wall.y, (u8)sw_wall.next};
            sw_wall.changed = 1;
            chime(CHIME_SELECT);
        }
    } else if (code == BTN_START) {
        sw_wall.next = (sw_wall.next + 1U) % SW_DECALS;
        chime('1');
    } else if (code == BTN_SELECT && !chord) {
        sw_wall.deck = (sw_wall.deck + 1U) % SW_DECKS;
        sw_wall.changed = 1;
        chime(CHIME_VALUE);
    } else if (code >= BTN_DPAD_UP && code <= BTN_DPAD_RIGHT) {
        sw_move_hand(code);
        chime(CHIME_MOVE);
    } else if (code == BTN_SOUTH) { /* B: done. Shown first, then written. */
        sw_wall_on = 0;
        chime(CHIME_BACK);
        sw_draw();
        sw_save_wall();
        return 1;
    } else if (code == BTN_MODE || chord) {
        sw_wall_on = 0;
        sw_save_wall();
        sw_draw();
        return 0; /* the button does what it always does */
    } else {
        return 1;
    }
    sw_draw();
    return 1;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (storage_ready && !sw_wall.loaded) {
        wait = sw_wall.check_ms > now ? sw_wall.check_ms - now : 0U;
        if (wait < timeout_ms) timeout_ms = wait;
    }
    if (!sw_anim.step || saver) return timeout_ms; /* a game's page waits for a press */
    wait = sw_anim.next_ms > now ? sw_anim.next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now); /* only later presses move: nothing to redraw */
    if (sw_load(now) && !saver) sw_draw();
    if (!sw_anim.step || saver || now < sw_anim.next_ms) return;
    sw_anim.next_ms += SW_STEP_MS;
    if (++sw_anim.step > SW_STEPS) sw_anim.step = 0U;
    sw_draw();
}

/* For counting a whole screen's cost (tools/look/film.c). */
static void sw_redraw(void) {
    for (u32 i = 0U; i < SW_STRIPS; i++) sw_shown[i] = 0U;
    sw_draw();
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    const struct { int x, y, w, h; } at = {128, 56, 464, 368};
    const struct sw_deck *deck = &sw_decks[sw_wall.deck];
    u32 ops = sw_op_count, pool = sw_pool_used;
    int strip = sw_top;
    sw_slab(at.x + 4, at.y + 4, at.w - 16, at.h - 8, 6, SW_INK);
    sw_box(at.x + 16, at.y + 14, at.w - 40, at.h - 30, deck->panel);
    sw_slab(at.x + 28, at.y + 24, 190, 44, 10, SW_INK);
    (void)sw_loud(SW_L, at.x + 48, at.y + 30, v->title, deck->accent, deck->second, 160);
    if (v->battery[0])
        sw_text_right(SW_S, at.x + at.w - 36, at.y + 38, v->battery, SW_SOFT, 90);
    for (int i = 0; i < v->count; i++) {
        int pitch = v->count > 5 ? 40 : 46, y = at.y + 80 + i * pitch, lit = i == v->at;
        u32 ink = lit ? SW_INK : SW_WHITE;
        if (lit) sw_slab(at.x + 30, y, at.w - 64, pitch > 40 ? 40 : 38, 8, deck->accent);
        (void)sw_text(SW_M, at.x + 50, y + 10, v->label[i], ink, 250);
        if (i == v->light) {
            sw_text_right(SW_M, at.x + at.w - 72, y + 10, v->value, ink, 90);
            (void)sw_text(SW_M, at.x + at.w - 160, y + 10, "<", ink, 20);
            (void)sw_text(SW_M, at.x + at.w - 62, y + 10, ">", ink, 20);
        }
    }
    (void)sw_text(SW_S, at.x + 40, at.y + at.h - 42, "A", deck->accent, 30);
    (void)sw_text(SW_S, at.x + 64, at.y + at.h - 42, v->open, SW_SOFT, 100);
    (void)sw_text(SW_S, at.x + 190, at.y + at.h - 42, "B", deck->second, 30);
    (void)sw_text(SW_S, at.x + 214, at.y + at.h - 42, v->back, SW_SOFT, 100);
    for (int top = 0; top < SW_H; top += SW_STRIP) {
        if (top + SW_STRIP <= at.y || top >= at.y + at.h) continue;
        sw_top = top;
        sw_compose();
        for (int y = top; y < top + SW_STRIP; y++) {
            if (y < at.y || y >= at.y + at.h) continue;
            volatile u32 *to = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
            for (int x = at.x; x < at.x + at.w; x++) to[x] = sw_strip[(y - top) * SW_W + x];
        }
    }
    sw_op_count = ops, sw_pool_used = pool, sw_top = strip;
    return (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    sw_bare = 1;
    sw_scene();
    sw_text_middle(SW_M, 0, 720, 230, goodbye_word, 0xffffffU);
    sw_present();
}
#endif
