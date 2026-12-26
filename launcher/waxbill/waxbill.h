/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Waxbill: GamePal's soft, light menu for birdOS (apps/waxbill/README.md).
 * GamePal is by vacarotti, for muOS, under CC0
 * (github.com/vacarotti/muOS_GamePal_Theme): its colours, its Home of four
 * icons to a page with their faces, its quiet lists and its counter are theirs,
 * as are eight of the icons. Ours: the little hop of the chosen icon, a friendly
 * card for a game without a picture, and three icons drawn to match. Built only
 * as a look (launcher/bird-look.h).
 *
 * The menu itself is the launcher's. This file draws it and says where the
 * D-pad goes on Home. A frame is written down as boxes, words and icons and
 * drawn a strip at a time; a strip that would come out as before is not drawn.
 * A press is drawn at once, with the hop already begun. Part of
 * bird-launcher.c. */

#include "assets.generated.h"

#ifndef WAXBILL_MOTION
#define WAXBILL_MOTION 1 /* -DWAXBILL_MOTION=0: nothing moves, to measure against */
#endif

#define WX_W 720
#define WX_H 480
#define WX_STRIP 48
#define WX_STRIPS (WX_H / WX_STRIP)

#define WX_PAPER 0xd8d3d5U
#define WX_SOFT 0xcbc3c7U /* a card on the paper */
#define WX_PLUM 0x9b6482U
#define WX_INK 0x230012U
#define WX_ACCENT 0xb50b50U
#define WX_GREY 0xad9ea6U
#define WX_WHITE 0xffffffU
#define WX_COUNTER 0x100808U

#define WX_PAGE 4U /* icons to a page of Home */
#define WX_ROWS 7U /* rows of a list */
#define WX_ROW_Y 92
#define WX_ROW_H 46
#define WX_PANEL_X 440
#define WX_FOOT 436

#define WX_FRAME_MS 30U

enum { WX_BOX, WX_WORDS, WX_SYMBOL, WX_PIXELS, WX_MARK };

struct wx_op {
    const char *text; /* WX_SYMBOL: its runs, WX_PIXELS: the pixels */
    u32 colour, back; /* WX_PIXELS: colour is which picture it is */
    short x, y, w, h; /* words: y is the top of the capitals. WX_BOX: size is the corner */
    u16 length;
    u8 kind, size;
};

#define WX_OPS 160U
#define WX_POOL 1024U

static struct wx_op wx_op[WX_OPS];
static u32 wx_op_count;
static char wx_pool[WX_POOL];
static u32 wx_pool_used;
static u32 wx_strip[WX_STRIP * WX_W] __attribute__((aligned(16)));
static u32 wx_shown[WX_STRIPS]; /* what each strip held, 0: unknown */
static u32 wx_art[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
static u32 wx_art_of, wx_first;
static int wx_drawn, wx_frames_left;
static u32 wx_hop_row = 0xffffffffU, wx_hop_page = 0xffffffffU;
static u64 wx_next_ms;

/* The hop: how far the chosen icon is up, frame by frame. */
static const signed char wx_rise[] = {0, 4, 9, 12, 11, 8};
#define WX_HOP_FRAMES ((int)sizeof(wx_rise) - 1)

/* ---- letters ---- */

/* A byte of a name or a word, as a glyph of this size: how far it goes on, or
 * -1 when the size does not have it. Bytes of a language with letters of its
 * own (bird-launcher.c, draw_language_glyph) are drawn from its dots. */
static int wx_advance(u32 size, u8 c) {
    if (language_byte((char)c)) {
        if (c < 0x20U) return c > menu_glyphs[0] ? 0 : (int)(wx_cap[size] / 7U) * 6;
        return (int)(wx_cap[size] / 7U) * 11;
    }
    if (c < 32U || c > 126U) return (int)wx_cap[size] / 3;
    int advance = wx_glyphs[size][c - 32U].advance;
    return advance ? advance : -1;
}

static int wx_width(u32 size, const char *text, u32 length) {
    int width = 0;
    for (u32 i = 0U; i < length; i++) {
        int advance = wx_advance(size, (u8)text[i]);
        if (advance < 0) return 0x7fff; /* does not fit this size */
        width += advance;
    }
    return width;
}

static struct wx_op *wx_new(void) {
    static struct wx_op spare;
    return wx_op_count < WX_OPS ? &wx_op[wx_op_count++] : &spare;
}

static void wx_box(int x, int y, int w, int h, int corner, u32 colour) {
    struct wx_op *op = wx_new();
    *op = (struct wx_op){0, colour, colour, (short)x, (short)y, (short)w, (short)h, 0, WX_BOX,
                         (u8)corner};
}

/* A smooth mark (bird-marks.h). back says which shape, for the strip's sum. */
static void wx_mark_put(int x, int y, const u8 *mask, int w, int h, u32 colour) {
    struct wx_op *op = wx_new();
    *op = (struct wx_op){(const char *)mask, colour, (u32)(u64)mask, (short)x, (short)y, (short)w,
                         (short)h, 0, WX_MARK, 0};
}

static void wx_symbol(int x, int y, u32 icon, u32 layer, u32 colour) {
    struct wx_op *op = wx_new();
    *op = (struct wx_op){(const char *)wx_icon_ink + wx_icon_at[icon][layer], colour, 0, (short)x,
                         (short)y, WX_ICON, WX_ICON, 0, WX_SYMBOL, 0};
}

/* An icon: all in one quiet colour, or ink with its accents. */
static void wx_icon(int x, int y, u32 icon, int lit) {
    wx_symbol(x, y, icon, 0U, lit ? WX_INK : WX_PLUM);
    wx_symbol(x, y, icon, 1U, lit ? WX_ACCENT : WX_PLUM);
}

/* Text made here must outlive the frame's description. */
static const char *wx_keep(const char *text, u32 length) {
    char *to = wx_pool + wx_pool_used;
    if (length + 1U > WX_POOL - wx_pool_used) return "";
    for (u32 i = 0U; i < length; i++) to[i] = text[i];
    to[length] = 0;
    wx_pool_used += length + 1U;
    return to;
}

static int wx_put(u32 size, int x, int y, const char *text, u32 length, u32 colour, u32 back) {
    struct wx_op *op = wx_new();
    int width = wx_width(size, text, length);
    *op = (struct wx_op){text, colour, back, (short)x, (short)y, (short)width, 0, (u16)length,
                             WX_WORDS, (u8)size};
    return x + width;
}

static int wx_word(u32 size, int x, int y, const char *text, u32 colour, u32 back) {
    return wx_put(size, x, y, text, (u32)string_length(text), colour, back);
}

/* The size itself, or the next one down that has all the letters. */
static u32 wx_has(u32 size, const char *text) {
    u32 length = (u32)string_length(text);
    while (size < WX_S && wx_width(size, text, length) == 0x7fff) size++;
    return size;
}

/* One line, no wider than room. A name that is too long loses its middle, as
 * the end is what tells two discs of a game apart. Returns its width. */
static int wx_line(u32 size, int x, int y, const char *text, int room, u32 colour, u32 back) {
    u32 length = (u32)string_length(text);
    size = wx_has(size, text);
    if (wx_width(size, text, length) <= room) {
        (void)wx_put(size, x, y, text, length, colour, back);
        return wx_width(size, text, length);
    }
    int dots = wx_width(size, "...", 3U);
    u32 tail = length < 9U ? length / 3U : 9U;
    int end = wx_width(size, text + length - tail, tail);
    /* A narrow place keeps a shorter end, so that the words stay inside it. */
    while (tail && end > (room - dots) / 2) tail--, end = wx_width(size, text + length - tail, tail);
    u32 head = 0U;
    int width = 0;
    while (head + tail < length) {
        int advance = wx_advance(size, (u8)text[head]);
        if (width + advance + dots + end > room) break;
        width += advance;
        head++;
    }
    while (head && text[head - 1U] == ' ') width -= wx_advance(size, ' '), head--;
    (void)wx_put(size, x, y, text, head, colour, back);
    (void)wx_put(size, x + width, y, "...", 3U, colour, back);
    (void)wx_put(size, x + width + dots, y, text + length - tail, tail, colour, back);
    return width + dots + end;
}

/* Three colours of the way from back to colour are enough: the glyphs have
 * four levels. */
static void wx_glyph_rows(const struct wx_op *op, u32 top, int rows) {
    const u8 *text = (const u8 *)op->text;
    int x = op->x;
    u32 lut[4];
    for (u32 level = 0U; level < 4U; level++) {
        u32 value = 0U;
        for (u32 shift = 0U; shift < 24U; shift += 8U)
            value |= ((op->back >> shift & 255U) * (3U - level) +
                      (op->colour >> shift & 255U) * level) / 3U << shift;
        lut[level] = value;
    }
    for (u32 i = 0U; i < op->length; i++) {
        u8 c = text[i];
        int advance = wx_advance(op->size, c);
        if (language_byte((char)c)) {
            static u32 lead;
            int dot = (int)wx_cap[op->size] / 7, wide = 0, tall = 8, first = -1;
            const u8 *dots = 0;
            if (c < 0x20U && c > menu_glyphs[0]) {
                lead = c - menu_glyphs[0];
            } else if (c < 0x20U) {
                dots = menu_glyphs + 1U + (c - 1U) * 8U, wide = 5;
            } else if (lead) {
                u32 glyph = (lead - 1U) * 128U + (c - 0x80U);
                lead = 0U;
                if (glyph < menu_wide_glyphs)
                    dots = menu_glyphs + 1U + menu_glyphs[0] * 8U + glyph * 24U,
                    wide = 12, tall = 12, first = 0, dot = (int)wx_cap[op->size] / 10;
            }
            for (int row = 0; dots && row < tall; row++) {
                u32 bits = wide == 5 ? dots[row] : (u32)(dots[row * 2] | dots[row * 2 + 1] << 8);
                for (int column = 0; column < wide; column++) {
                    if (!(bits >> (wide - 1 - column) & 1U)) continue;
                    for (int y = 0; y < dot; y++) {
                        int at = op->y + (row + first) * dot + y - (int)top;
                        if (at < 0 || at >= rows) continue;
                        for (int dx = 0; dx < dot; dx++) {
                            int px = x + column * dot + dx;
                            if (px >= 0 && px < WX_W)
                                wx_strip[at * WX_W + px] = op->colour;
                        }
                    }
                }
            }
        } else if (c >= 32U && c <= 126U) {
            const struct wx_glyph *glyph = &wx_glyphs[op->size][c - 32U];
            int left = x + glyph->left, y = op->y + glyph->top - (int)top;
            if (glyph->width && y < rows && y + glyph->height > 0) {
                const u8 *ink = wx_ink + glyph->at;
                u32 count = (u32)glyph->width * glyph->height, column = 0U;
                for (u32 done = 0U; done < count && y < rows; ink++) {
                    u32 run = (u32)(*ink >> 4) + 1U, level = (*ink & 15U) / 5U;
                    done += run;
                    while (run--) {
                        if (level && y >= 0 && (u32)(left + (int)column) < WX_W)
                            wx_strip[y * WX_W + left + (int)column] = lut[level];
                        if (++column == glyph->width) column = 0U, y++;
                    }
                }
            }
        }
        x += advance > 0 ? advance : 0;
    }
}

/* ---- drawing ---- */

/* How far a rounded corner's row starts in from the side, in sixteenths. */
static int wx_inset(int row, int h, int radius) {
    int d = row < radius ? radius - row : row >= h - radius ? row - (h - radius) + 1 : 0;
    int y, value, root = 0;
    if (!d) return 0;
    y = d * 16 - 8;
    value = radius * radius * 256 - y * y;
    for (int bit = 1 << 14; bit; bit >>= 2) {
        if (value >= root + bit) value -= root + bit, root = (root >> 1) + bit;
        else root >>= 1;
    }
    return radius * 16 - root;
}

static inline u32 wx_mix(u32 under, u32 over, u32 share) { /* share of 16 */
    u32 keep = 16U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 4;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 4;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void wx_box_rows(const struct wx_op *op, u32 top) {
    int from = op->y - (int)top, to = from + op->h, radius = op->size;
    if (from < 0) from = 0;
    if (to > WX_STRIP) to = WX_STRIP;
    for (int y = from; y < to; y++) {
        int in = radius ? wx_inset(y + (int)top - op->y, op->h, radius) : 0;
        int whole = (in + 15) >> 4, part = whole * 16 - in;
        u32 *row = wx_strip + y * WX_W;
        int left = op->x + whole, right = op->x + op->w - whole;
        if (left < 0) left = 0;
        if (right > WX_W) right = WX_W;
        for (int x = left; x < right; x++) row[x] = op->colour;
        if (part && op->x + whole - 1 >= 0 && op->x + op->w - whole < WX_W) {
            row[op->x + whole - 1] = wx_mix(row[op->x + whole - 1], op->colour, (u32)part);
            row[op->x + op->w - whole] = wx_mix(row[op->x + op->w - whole], op->colour, (u32)part);
        }
    }
}

/* One layer of an icon over what the strip holds. */
static void wx_symbol_rows(const struct wx_op *op, u32 top) {
    const u8 *ink = (const u8 *)op->text;
    int y = op->y - (int)top, column = 0;
    for (u32 done = 0U; done < WX_ICON * WX_ICON && y < WX_STRIP; ink++) {
        u32 run = (u32)(*ink >> 4) + 1U, level = *ink & 15U;
        done += run;
        while (run--) {
            if (level && y >= 0 && (u32)(op->x + column) < WX_W) {
                u32 *out = wx_strip + y * WX_W + op->x + column;
                *out = wx_mix(*out, op->colour, level == 15U ? 16U : level);
            }
            if (++column == WX_ICON) column = 0, y++;
        }
    }
}

static __attribute__((noinline)) void wx_strip_draw(u32 top) {
    for (u32 i = 0U; i < wx_op_count; i++) {
        const struct wx_op *op = &wx_op[i];
        if (op->kind == WX_WORDS) {
            /* Marks stand above the capitals, tails below. */
            int cap = wx_cap[op->size];
            if (op->y + cap * 3 / 2 > (int)top && op->y - cap / 2 < (int)top + WX_STRIP)
                wx_glyph_rows(op, top, WX_STRIP);
        } else if (op->y >= (int)top + WX_STRIP || op->y + op->h <= (int)top) {
            continue;
        } else if (op->kind == WX_MARK) {
            for (int y = 0; y < op->h; y++) {
                int row = op->y + y - (int)top;
                if (row >= 0 && row < WX_STRIP)
                    bar_blend_row(wx_strip + row * WX_W + op->x,
                                  (const u8 *)op->text + y * op->w, op->w, op->colour);
            }
        } else if (op->kind == WX_BOX) {
            wx_box_rows(op, top);
        } else if (op->kind == WX_SYMBOL) {
            wx_symbol_rows(op, top);
        } else {
            const u32 *pixel = (const u32 *)op->text;
            for (int y = 0; y < WX_STRIP; y++) {
                int row = y + (int)top - op->y;
                if (row < 0 || row >= op->h) continue;
                for (int x = 0; x < op->w; x++)
                    if ((u32)(op->x + x) < WX_W)
                        wx_strip[y * WX_W + op->x + x] = pixel[row * op->w + x];
            }
        }
    }
}

/* What a strip will hold, as one number. */
static __attribute__((noinline)) u32 wx_sum(u32 top) {
    u32 sum = 2166136261U;
#define WX_MIX(v) (sum = (sum ^ (u32)(v)) * 16777619U)
    for (u32 i = 0U; i < wx_op_count; i++) {
        const struct wx_op *op = &wx_op[i];
        int cap = op->kind == WX_WORDS ? wx_cap[op->size] : 0;
        int low = op->y - cap / 2;
        int high = op->kind == WX_WORDS ? op->y + cap * 3 / 2 : op->y + op->h;
        if (high <= (int)top || low >= (int)top + WX_STRIP) continue;
        WX_MIX((u32)(u16)op->x | (u32)(u16)op->y << 16);
        WX_MIX((u32)(u16)op->w | (u32)(u16)op->h << 16);
        WX_MIX(op->colour);
        WX_MIX(op->back ^ (u32)op->size << 24 ^ (u32)op->kind << 28);
        if (op->kind == WX_SYMBOL) WX_MIX((const u8 *)op->text - wx_icon_ink);
        for (u32 n = 0U; n < op->length; n++) WX_MIX((u8)op->text[n]);
    }
#undef WX_MIX
    return sum ? sum : 1U;
}

static void wx_flush(void) {
    for (u32 strip = 0U; strip < WX_STRIPS; strip++) {
        u32 top = strip * WX_STRIP, sum = wx_sum(top);
        if (sum == wx_shown[strip]) continue;
        wx_shown[strip] = sum;
        wx_strip_draw(top);
        volatile u64 *to = (volatile u64 *)(fb + (u64)top * RG34XX_FB_STRIDE);
        const u64 *from = (const u64 *)wx_strip;
        for (u32 i = 0U; i < WX_STRIP * WX_W / 2U; i++) to[i] = from[i];
        BIRD_PROFILE_RECTANGLE(0, (int)top, WX_W, WX_STRIP);
    }
    framebuffer_barrier();
}

/* ---- the parts of a frame ---- */

/* Words in the middle of a width, cut where they are longer. */
static void wx_middle(u32 size, int x, int y, int width, const char *text, u32 colour, u32 back) {
    int across = wx_width(size, text, (u32)string_length(text));
    if (across > width) across = width;
    (void)wx_line(size, x + (width - across) / 2, y, text, width, colour, back);
}

static u32 wx_length(u32 size, const char *text) {
    return (u32)wx_width(size, text, (u32)string_length(text));
}

/* The icon of anything that can stand on Home. */
static u32 wx_icon_of(u32 item) {
    static const struct { const char *key; u8 icon; } roots[] = {
        {"menu-play", WX_ICON_PLAY}, {"menu-listen", WX_ICON_LISTEN}, {"menu-read", WX_ICON_READ},
        {"menu-watch", WX_ICON_WATCH}, {"menu-create", WX_ICON_CREATE}, {"menu-tools", WX_ICON_TOOLS},
        {"menu-recent", WX_ICON_RECENT}, {"menu-manage", WX_ICON_MANAGE}, {"menu-quit", WX_ICON_SLEEP}};
    u32 node;
    if (item < ITEM_MEDIA || item >= ITEM_SYSTEM) return WX_ICON_PLAY;
    if (item < ITEM_NODE) return WX_ICON_LISTEN;
    node = item & ITEM_INDEX;
    if (string_equal(menu_node[node].key, "menu-quit-restart")) return WX_ICON_RESTART;
    while (menu_parent(node)) node = menu_parent(node);
    for (u32 i = 0U; i < sizeof(roots) / sizeof(roots[0]); i++)
        if (string_equal(menu_node[node].key, roots[i].key)) return roots[i].icon;
    return WX_ICON_STAR; /* favorites and collections */
}

static int wx_home(void) { return view == VIEW_MENU && !menu_page; }

/* A game's cover where its icon would be, on the flat paper. */
#define COVER_PIX 96U
#define COVER_SLOTS 8U
#define COVER_CORNER 16
#define COVER_BACK WX_PAPER
#include "../bird-covers.h"

#define WX_NAME 140 /* the room for a name under an icon */

static void wx_cover(int x, int y, u32 item, const u32 *pixel) {
    struct wx_op *op = wx_new();
    *op = (struct wx_op){(const char *)pixel, (u32)cover_key(item), 0, (short)x, (short)y,
                         COVER_PIX, COVER_PIX, 0, WX_PIXELS, 0};
}

/* A name under an icon: what doesn't fit goes from its end. 1: it was cut. */
static int wx_under(u32 size, int middle, const char *text, int room, u32 colour) {
    u32 length = (u32)string_length(text), head = length;
    u32 drawn = wx_has(size, text);
    int dots = 0;
    if (wx_width(drawn, text, length) > room) {
        dots = wx_width(drawn, "...", 3U);
        while (head && wx_width(drawn, text, head) + dots > room) head--;
        while (head && text[head - 1U] == ' ') head--;
    }
    int wide = wx_width(drawn, text, head), x = middle - (wide + dots) / 2;
    (void)wx_put(drawn, x, 266, text, head, colour, WX_PAPER);
    if (dots) (void)wx_put(drawn, x + wide, 266, "...", 3U, colour, WX_PAPER);
    return dots != 0;
}

/* Home: four icons to a page, and a dot for each page. */
static void wx_grid(void) {
    u32 count = current_count(), first, pages;
    if (selection >= count) return;
    first = selection / WX_PAGE * WX_PAGE;
    pages = (count + WX_PAGE - 1U) / WX_PAGE;
    /* One size for the row: the smaller one once any name on it is long. */
    u32 size = WX_M;
    for (u32 i = 0U; i < WX_PAGE && first + i < count; i++) {
        const char *name = item_name(item_on_row(first + i));
        if (name && (int)wx_length(WX_M, name) > WX_NAME) size = WX_S;
    }
    for (u32 i = 0U; i < WX_PAGE && first + i < count; i++) {
        u32 row = first + i, item = item_on_row(row);
        int middle = 138 + (int)i * 148, lit = row == selection;
        const char *name = item_name(item);
        int up = lit ? wx_rise[wx_frames_left] : 0;
        const u32 *cover = cover_of(item);
        if (cover)
            wx_cover(middle - (int)COVER_PIX / 2, 144 - up + (WX_ICON - (int)COVER_PIX) / 2, item,
                     cover);
        else
            wx_icon(middle - WX_ICON / 2, 144 - up, wx_icon_of(item), lit);
        if (name &&
            wx_under(size, middle, name, WX_NAME,
                     row_is_muted(row) ? WX_GREY : lit ? WX_INK : WX_PLUM) && lit)
            /* The chosen one's whole name, on the line below. */
            wx_middle(WX_M, 24, 304, WX_W - 48, name, WX_INK, WX_PAPER);
    }
    for (u32 i = 0U; pages > 1U && i < pages; i++)
        wx_box(WX_W / 2 - (int)pages * 8 + (int)i * 16 + 4, 344, 8, 8, 4,
               i == selection / WX_PAGE ? WX_INK : WX_PLUM);
}

/* A setting's or a fact's row is "LABEL VALUE" in one string. */
static const char *wx_value(u32 item, char *label, u32 room, int *changes) {
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    const struct menu_node *node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                       : info_text[node->target];
    u64 size = string_length(node->label);
    if (!text[0] || size >= string_length(text) || size >= room) return 0;
    for (u64 i = 0U; i < size; i++) label[i] = node->label[i];
    label[size] = 0;
    *changes = node->kind == MENU_KIND_SETTING;
    text += size;
    while (*text == ' ') text++;
    return text;
}

static int wx_favorite(u32 row) {
    if (view == VIEW_ADD) return add_row_is_member(row);
    return view != VIEW_FAVORITES && is_item_favorite(item_on_row(row));
}

/* Beside a list of games: the chosen one's picture, or a friendly card. */
static void wx_panel(void) {
    u32 game = selected_game();
    int width = 256, x = WX_PANEL_X;
    wx_box(x, WX_ROW_Y, width, 308, 14, WX_SOFT);
    if (game == ITEM_NONE) return;
    /* The menu's letters are capitals only. Its panel is narrow: the maker on
     * one line, the year and the genre under it. */
    struct game_facts facts;
    char second[40];
    int known = look_facts(&facts);
    if (known) raise_facts(&facts);
    if (known) (void)join_facts(second, sizeof(second), facts.year, ", ", facts.genre);
    if (picture_item == game && picture_width) {
        u32 h = picture_height < 292U ? picture_height : 292U;
        u32 w = picture_width;
        if (w <= (u32)width) {
            struct wx_op *op;
            if (wx_art_of != game + 1U) {
                art_draw(wx_art, w, picture_blocks, w, picture_height);
                wx_art_of = game + 1U;
            }
            op = wx_new();
            *op = (struct wx_op){(const char *)wx_art, wx_art_of, 0,
                                 (short)(x + (width - (int)w) / 2),
                                 (short)(WX_ROW_Y + (known && h <= 248U ? 8 : (308 - (int)h) / 2)), (short)w, (short)h, 0,
                                 WX_PIXELS, 0};
            if (known && h <= 248U) {
                const char *who = wx_keep(facts.maker, (u32)string_length(facts.maker));
                const char *what = wx_keep(second, (u32)string_length(second));
                wx_middle(WX_S, x + 8, WX_ROW_Y + 260, width - 16, who, WX_INK, WX_SOFT);
                wx_middle(WX_S, x + 8, WX_ROW_Y + 282, width - 16, what, WX_PLUM, WX_SOFT);
            }
            return;
        }
    }
    wx_icon(x + (width - WX_ICON) / 2, WX_ROW_Y + (known ? 56 : 84), WX_ICON_PLAY, 0);
    wx_middle(WX_S, x + 8, WX_ROW_Y + (known ? 184 : 212), width - 16,
              catalog_system_name(catalog_entry_system(game)), WX_PLUM, WX_SOFT);
    if (known) {
        const char *who = wx_keep(facts.maker, (u32)string_length(facts.maker));
        const char *what = wx_keep(second, (u32)string_length(second));
        wx_middle(WX_S, x + 8, WX_ROW_Y + 230, width - 16, who, WX_INK, WX_SOFT);
        wx_middle(WX_S, x + 8, WX_ROW_Y + 254, width - 16, what, WX_PLUM, WX_SOFT);
    }
}

/* Every page but Home: a quiet list, the chosen row dark with a mark. */
static void wx_list(void) {
    u32 count = current_count();
    int panel = view_takes_pictures() && view != VIEW_ADD;
    int right = panel ? WX_PANEL_X - 18 : 690;
    const char *note = selected_note();
    if (!count) {
        if (view != VIEW_MENU)
            wx_middle(WX_M, 0, 220, WX_W, menu_word[WORD_LOADING], WX_PLUM, WX_PAPER);
        return;
    }
    if (selection >= count) return;
    if (selection < wx_first) wx_first = selection;
    if (selection >= wx_first + WX_ROWS) wx_first = selection - WX_ROWS + 1U;
    if (count <= WX_ROWS) wx_first = 0U;
    else if (wx_first > count - WX_ROWS) wx_first = count - WX_ROWS;
    for (u32 i = 0U; i < WX_ROWS && wx_first + i < count; i++) {
        u32 row = wx_first + i, item = item_on_row(row);
        int y = WX_ROW_Y + (int)i * WX_ROW_H, lit = row == selection, end = right, changes = 0;
        const char *name = item_name(item), *value;
        u32 tone = view == VIEW_MENU && row_is_muted(row) ? WX_GREY : lit ? WX_INK : WX_PLUM;
        char label[64];
        if (!name) continue;
        if (lit) look_chosen(y + 4, y + 42);
        if (lit) wx_box(14, y + 8, 6, 30, 3, WX_ACCENT);
        value = wx_value(item, label, sizeof(label), &changes);
        if (value) {
            int arrow = changes ? (int)wx_length(WX_M, "<") + 10 : 0;
            int width = (int)wx_length(WX_M, value);
            if (width > 260) width = 260;
            if (changes) {
                (void)wx_word(WX_M, end - arrow + 10, y + 13, ">", WX_ACCENT, WX_PAPER);
                (void)wx_word(WX_M, end - arrow - width - arrow, y + 13, "<", WX_ACCENT,
                              WX_PAPER);
            }
            (void)wx_line(WX_M, end - arrow - width, y + 13, value, width, tone, WX_PAPER);
            end -= width + arrow * 2 + 24;
            name = wx_keep(label, (u32)string_length(label));
        }
        if (wx_favorite(row)) {
            end -= 22;
            wx_box(end + 8, y + 18, 10, 10, 5, WX_ACCENT);
        }
        (void)wx_line(WX_M, 34, y + 13, name, end - 34, tone, WX_PAPER);
    }
    if (panel) wx_panel();
    if (count > WX_ROWS) {
        char text[24];
        u32 length = append_number(text, 0U, selection + 1U);
        text[length++] = ' ', text[length++] = '/', text[length++] = ' ';
        length = append_number(text, length, count);
        int width = wx_width(WX_S, text, length);
        wx_box(696 - width - 20, 52, width + 20, 28, 4, WX_COUNTER);
        (void)wx_put(WX_S, 696 - width - 10, 58, wx_keep(text, length), length, WX_WHITE,
                     WX_COUNTER);
    }
    if (note) wx_middle(WX_S, 24, 414, WX_W - 48, note, WX_PLUM, WX_PAPER);
}

/* The Start page of a game or a system: its emulator and its power. */
static void wx_choices(void) {
    const char *name = item_name(choices.item), *note = choices_note();
    if (name) wx_middle(WX_L, 24, 76, WX_W - 48, name, WX_INK, WX_PAPER);
    for (u32 row = 0U; row < current_count(); row++) {
        int top = 136 + (int)row * 122, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 back = lit ? WX_SOFT : WX_PAPER, ink = fixed ? WX_GREY : lit ? WX_INK : WX_PLUM;
        const char *value = row ? choices_power_text() : choices_core_text();
        if (lit) wx_box(110, top, 500, 108, 16, WX_SOFT);
        wx_middle(WX_S, 130, top + 18, 460, menu_word[row ? WORD_POWER : WORD_EMULATOR], ink,
                  back);
        wx_middle(WX_L, 170, top + 56, 380, wx_keep(value, (u32)string_length(value)), ink, back);
        if (!fixed) {
            (void)wx_word(WX_L, 134, top + 56, "<", WX_ACCENT, back);
            (void)wx_word(WX_L, 566, top + 56, ">", WX_ACCENT, back);
        }
    }
    if (note) wx_middle(WX_S, 24, 396, WX_W - 48, note, WX_PLUM, WX_PAPER);
}

/* Typing: what was typed, the best match, and the keys, ten across. */
static void wx_typing(void) {
    char text[SEARCH_MAX + 2U];
    u32 length = 0U;
    const char *match = search_count ? item_name(item_on_row(0U)) : 0;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    wx_middle(WX_L, 24, 66, WX_W - 48, wx_keep(text, length), WX_INK, WX_PAPER);
    if (!search_count) match = menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT];
    if (match) wx_middle(WX_M, 24, 122, WX_W - 48, match, WX_PLUM, WX_PAPER);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key;
        int x = (int)search_key_column(key) * 66 + 30, y = 180 + (int)search_key_row(key) * 56;
        int width = wide ? 132 : 66;
        u32 back = lit ? WX_ACCENT : WX_SOFT, ink = lit ? WX_WHITE : WX_INK;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE]
                                : wx_keep(letter, 1U);
        wx_box(x + 3, y + 3, width - 6, 50, 10, back);
        wx_middle(wide ? WX_S : WX_M, x + 3, y + (wide ? 21 : 18), width - 6, word, ink, back);
    }
}

static void wx_dot(int x, int y, int w, int h, u32 tone) { wx_box(x, y, w, h, 0, tone); }
/* A button's letter in a round mark, then what it does. */
static int wx_hint(int x, const char *button, const char *word) {
    int across = (int)wx_length(WX_S, button);
    int wide = across + 12 > 26 ? across + 12 : 26;
    wx_box(x, WX_FOOT + 1, wide, 26, 13, bird_key_fill(button, WX_ACCENT));
    (void)wx_word(WX_S, x + (wide - across) / 2, WX_FOOT + 7, bird_key_mark(button), bird_key_ink(button, WX_PAPER),
                  bird_key_fill(button, WX_ACCENT));
    bird_key_over(button, x + wide / 2, WX_FOOT + 14, 24, bird_key_ink(button, WX_PAPER), wx_dot);
    return wx_word(WX_S, x + wide + 8, WX_FOOT + 7, word, WX_ACCENT, WX_PAPER) + 22;
}

static void wx_footer(void) {
    int x = 20;
    const char *action = selected_action();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = wx_hint(x, "A", menu_word[WORD_REPLACE]);
        (void)wx_hint(x, "B", menu_word[WORD_KEEP]);
        return;
    }
    if (action) x = wx_hint(x, "A", action);
    if (view != VIEW_MENU || menu_page)
        x = wx_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                      selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    if (selected_can_be_favorite())
        x = wx_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
    if (random_scope() != RANDOM_NONE && x < 560) (void)wx_hint(x, "X", menu_word[WORD_RANDOM]);
}

/* Where you are on the left, the battery on the right. */
static void wx_header(void) {
    int x, end = 696, percent = battery_percent;
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        x = wx_word(WX_M, 24, 16,
                    menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                 : WORD_QUEUED],
                    WX_ACCENT, WX_PAPER);
        (void)wx_line(WX_M, x + 14, 16, pending_launch_name(&pending_launch), 696 - x - 14,
                      WX_INK, WX_PAPER);
        return;
    }
    if (percent >= 0 && percent <= 100 && bar_battery()) {
        char text[8];
        u32 length = append_number(text, 0U, (u32)percent);
        u32 tone = charging_state == 1 ? 0x2e7d46U : percent <= 15 ? WX_ACCENT : WX_INK;
        text[length++] = '%';
        if (charging_state == 1) text[length++] = '+';
        if (bar_battery_icon()) {
            wx_box(end - 34, 17, 30, 17, 3, tone);
            wx_box(end - 4, 22, 3, 7, 0, tone);
            wx_box(end - 32, 19, 26, 13, 2, WX_PAPER);
            wx_box(end - 30, 21, 22 * percent / 100, 9, 0, tone);
            end -= 44;
        }
        if (bar_battery_percent()) {
            end -= wx_width(WX_S, text, length);
            (void)wx_put(WX_S, end, 18, wx_keep(text, length), length, tone, WX_PAPER);
            end -= 10;
        }
    }
    (void)draw_bar_smooth(wx_mark_put, end, 17, WX_INK, BAR_BOLD);
    if (view == VIEW_CHOICES || wx_home()) return;
    const char *title = view == VIEW_SEARCH ? menu_node[view_node()].label
                        : view == VIEW_MENU ? menu_node[menu_page].label : current_sidebar_label();
    if (title)
    {
        /* A long name steps down a size before it loses its middle. */
        int room = 300;
        u32 size = (int)wx_length(WX_M, title) > room ? WX_S : WX_M;
        (void)wx_line(size, 24, size == WX_M ? 16 : 18, title, room, WX_INK, WX_PAPER);
    }
}

static __attribute__((noinline)) void wx_frame(void) {
    wx_op_count = 0U;
    wx_pool_used = 0U;
    wx_box(0, 0, WX_W, WX_H, 0, WX_PAPER);
    wx_header();
    if (view == VIEW_CHOICES) wx_choices();
    else if (view == VIEW_SEARCH && selection == SEARCH_KEYS) wx_typing();
    else if (wx_home()) wx_grid();
    else wx_list();
    wx_footer();
    wx_flush();
}

/* ---- what the launcher calls ---- */

static int wx_may_move(void) { return WAXBILL_MOTION && look_may_animate(); }

static int look_frame(void) {
    if (!look_screen()) return 0;
    /* Another icon of Home is on: it hops, from this frame on. */
    if (wx_home() && wx_drawn && wx_may_move() &&
        (selection != wx_hop_row || menu_page != wx_hop_page)) {
        wx_frames_left = WX_HOP_FRAMES;
        wx_next_ms = boot_ms() + WX_FRAME_MS;
    } else if (!wx_home()) {
        wx_frames_left = 0;
    }
    wx_hop_row = wx_home() ? selection : 0xffffffffU;
    wx_hop_page = menu_page;
    wx_frame();
    wx_drawn = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the paper. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    for (u32 i = 0U; i < WX_STRIPS; i++) wx_shown[i] = 0U;
    if (input_fd >= 0) return 1; /* the whole grid follows at once */
    wx_op_count = 0U;
    wx_box(0, 0, WX_W, WX_H, 0, WX_PAPER);
    wx_flush();
    pending_render_invalid = 0U;
    return 1;
}

/* On Home, Left and Right go from icon to icon, Up, Down, L1 and R1 a page.
 * Elsewhere every button means what it does in the plain menu. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count();
    if (!wx_home() || !look_screen()) return 0;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        *direction = code == BTN_DPAD_LEFT ? -1 : 1;
        *steps = count ? 1U : 0U;
    } else if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN || code == H700_BTN_TL ||
               code == H700_BTN_TR) {
        *direction = code == BTN_DPAD_UP || code == H700_BTN_TL ? -1 : 1;
        *steps = count > WX_PAGE ? WX_PAGE : 0U;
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

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (wx_drawn && cover_due()) return 0U;
    if (!wx_frames_left) return timeout_ms;
    wait = wx_next_ms > now ? wx_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    if (wx_drawn && cover_due()) { /* the presses are handled: one cover */
        cover_read();
        if (look_screen()) wx_frame();
        return;
    }
    if (!wx_frames_left || now < wx_next_ms) return;
    if (menu_dim_level || saver) {
        wx_frames_left = 0;
        return;
    }
    wx_frames_left--;
    wx_next_ms = now + WX_FRAME_MS;
    wx_frame();
}

/* For counting a whole frame's cost (tools/look/film.c). */
static void wx_redraw(void) {
    for (u32 i = 0U; i < WX_STRIPS; i++) wx_shown[i] = 0U;
    wx_frame();
}

/* ---- the quick panel (bird-quick-style.h) ---- */

static void look_panel(struct quick_style *s) {
    s->back = s->title_bar = WX_PAPER;
    s->edge = WX_PLUM;
    s->edge_px = 2;
    s->radius = 22;
    s->line = WX_PAPER;
    s->title = s->badge = WX_ACCENT;
    s->text = WX_PLUM;
    s->lit = WX_WHITE;
    s->lit_ink = WX_INK;
    s->lit_bar = WX_ACCENT;
    s->row_radius = 10;
    s->row_h = 40;
    s->quiet = WX_ACCENT;
    s->badge_ink = WX_WHITE;
    s->badge_radius = 10;
}

static int look_panel_glyph(int small, u8 c, struct quick_glyph *g) {
    u32 size = small ? WX_S : WX_M;
    const struct wx_glyph *of;
    if (c < 32 || c > 126) return 0;
    of = &wx_glyphs[size][c - 32U];
    if (!of->advance) return 0;
    *g = (struct quick_glyph){wx_ink + of->at, 1, of->width, of->height, of->left,
                              of->top - wx_cap[size] / 2, of->advance};
    return 1;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    wx_op_count = 0U;
    wx_box(0, 0, WX_W, WX_H, 0, WX_PAPER);
    wx_middle(WX_L, 0, 210, WX_W, goodbye_word, WX_INK, WX_PAPER);
    wx_flush();
}
#endif
