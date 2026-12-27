/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Condor: the menu as large as it can be and still say where you are
 * (apps/condor/README.md). One row fills the middle of the screen in letters up
 * to 128 pixels high, a row before and after it stand above and below, and every
 * word on the screen is at least 26 pixels high. Black, white and one bright
 * colour for each root; nothing moves by itself. Built only as a look
 * (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file only draws. A frame is first written down as a
 * list of boxes and words, then drawn into a strip of the screen at a time, and
 * a strip that would come out as it did last time is not drawn at all. Part of
 * bird-launcher.c. */

#include "assets.generated.h"

#define CONDOR_W 720
#define CONDOR_H 480
#define CONDOR_STRIP 48
#define CONDOR_STRIPS (CONDOR_H / CONDOR_STRIP)

/* The screen, top to bottom. */
#define CONDOR_HEAD 52
#define CONDOR_BAND 124
#define CONDOR_BAND_H 236
#define CONDOR_NEXT (CONDOR_BAND + CONDOR_BAND_H)
#define CONDOR_FOOT 430
#define CONDOR_LEFT 22
#define CONDOR_RIGHT 692 /* the place in a list is shown beside it */

#define CONDOR_BLACK 0x000000U
#define CONDOR_WHITE 0xffffffU
#define CONDOR_SOFT 0xbdbdbdU  /* the rows around the chosen one */
#define CONDOR_FAINT 0x767676U /* a row that does nothing */
#define CONDOR_LINE 0x3a3a3aU
#define CONDOR_YELLOW 0xffd400U

enum { CONDOR_BOX, CONDOR_WORDS, CONDOR_MARK };

struct condor_op {
    const char *text;
    u32 colour, back;
    short x, y, w, h; /* words: y is the top of the capitals, h the size */
    u16 length;
    u8 kind, size;
};

#define CONDOR_OPS 96U
#define CONDOR_POOL 1024U

static struct condor_op condor_op[CONDOR_OPS];
static u32 condor_op_count;
static char condor_pool[CONDOR_POOL];
static u32 condor_pool_used;
static u32 condor_strip[CONDOR_STRIP * CONDOR_W] __attribute__((aligned(16)));
static u32 condor_shown[CONDOR_STRIPS]; /* what each strip held, 0: unknown */
static u32 condor_picture_shown;

static __attribute__((noinline, minsize)) u32 letter_steps(int direction);

/* ---- letters ---- */

/* A byte of a name or a word, as a glyph of this size: how far it goes on, or
 * -1 when the size does not have it. Bytes of a language with letters of its
 * own (bird-launcher.c, draw_language_glyph) are drawn from its dots. */
static int condor_advance(u32 size, u8 c) {
    if (language_byte((char)c)) {
        if (c < 0x20U) return c > menu_glyphs[0] ? 0 : (int)(condor_cap[size] / 7U) * 6;
        return (int)(condor_cap[size] / 7U) * 11;
    }
    if (c < 32U || c > 126U) return (int)condor_cap[size] / 3;
    int advance = condor_glyphs[size][c - 32U].advance;
    return advance ? advance : -1;
}

static int condor_width(u32 size, const char *text, u32 length) {
    int width = 0;
    for (u32 i = 0U; i < length; i++) {
        int advance = condor_advance(size, (u8)text[i]);
        if (advance < 0) return 0x7fff; /* does not fit this size */
        width += advance;
    }
    return width;
}

/* ---- writing a frame down ---- */

static struct condor_op *condor_new(void) {
    static struct condor_op spare;
    return condor_op_count < CONDOR_OPS ? &condor_op[condor_op_count++] : &spare;
}

static void condor_box(int x, int y, int w, int h, u32 colour) {
    struct condor_op *op = condor_new();
    *op = (struct condor_op){0, colour, colour, (short)x, (short)y, (short)w, (short)h, 0,
                             CONDOR_BOX, 0};
}

/* A smooth mark (bird-marks.h). back says which shape, for the strip's sum. */
static void condor_mark_put(int x, int y, const u8 *mask, int w, int h, u32 colour) {
    struct condor_op *op = condor_new();
    *op = (struct condor_op){(const char *)mask, colour, (u32)(u64)mask, (short)x, (short)y,
                             (short)w, (short)h, 0, CONDOR_MARK, 0};
}

/* Text made here must outlive the frame's description. */
static const char *condor_keep(const char *text, u32 length) {
    char *to = condor_pool + condor_pool_used;
    if (length + 1U > CONDOR_POOL - condor_pool_used) return "";
    for (u32 i = 0U; i < length; i++) to[i] = text[i];
    to[length] = 0;
    condor_pool_used += length + 1U;
    return to;
}

static int condor_put(u32 size, int x, int y, const char *text, u32 length, u32 colour, u32 back) {
    struct condor_op *op = condor_new();
    int width = condor_width(size, text, length);
    *op = (struct condor_op){text, colour, back, (short)x, (short)y, (short)width, 0, (u16)length,
                             CONDOR_WORDS, (u8)size};
    return x + width;
}

static int condor_word(u32 size, int x, int y, const char *text, u32 colour, u32 back) {
    return condor_put(size, x, y, text, (u32)string_length(text), colour, back);
}

/* The size itself, or the next one down that has all the letters. */
static u32 condor_has(u32 size, const char *text) {
    u32 length = (u32)string_length(text);
    while (size < CONDOR_XS && condor_width(size, text, length) == 0x7fff) size++;
    return size;
}

/* One line, no wider than room. A name that is too long loses its middle, as
 * the end is what tells two discs of a game apart. Returns its width. */
static int condor_line(u32 size, int x, int y, const char *text, int room, u32 colour, u32 back) {
    u32 length = (u32)string_length(text);
    size = condor_has(size, text);
    if (condor_width(size, text, length) <= room) {
        (void)condor_put(size, x, y, text, length, colour, back);
        return condor_width(size, text, length);
    }
    int dots = condor_width(size, "...", 3U);
    u32 tail = length < 9U ? length / 3U : 9U;
    int end = condor_width(size, text + length - tail, tail);
    u32 head = 0U;
    int width = 0;
    while (head + tail < length) {
        int advance = condor_advance(size, (u8)text[head]);
        if (width + advance + dots + end > room) break;
        width += advance;
        head++;
    }
    while (head && text[head - 1U] == ' ') width -= condor_advance(size, ' '), head--;
    (void)condor_put(size, x, y, text, head, colour, back);
    (void)condor_put(size, x + width, y, "...", 3U, colour, back);
    (void)condor_put(size, x + width + dots, y, text + length - tail, tail, colour, back);
    return width + dots + end;
}

#define CONDOR_LINES 5U
struct condor_fit {
    u32 size, lines;
    u16 from[CONDOR_LINES], length[CONDOR_LINES];
    int cut; /* text is left over */
};

/* Breaks text into lines of this width. 0: it does not go into most lines
 * without breaking inside a word. */
static __attribute__((noinline)) int condor_wrap(struct condor_fit *fit, const char *text, u32 size,
                                                 int room, u32 most, int split) {
    u32 at = 0U, length = (u32)string_length(text);
    fit->size = size;
    fit->lines = 0U;
    fit->cut = 0;
    while (at < length && fit->lines < most) {
        u32 end = at, space = 0U;
        int width = 0;
        while (end < length) {
            int advance = condor_advance(size, (u8)text[end]);
            if (advance < 0) return 0;
            if (width + advance > room) break;
            width += advance;
            if (text[end] == ' ') space = end;
            else if (text[end] == '-' || text[end] == '_') space = end + 1U;
            end++;
        }
        if (end < length && text[end] != ' ') {
            if (space > at) end = space;
            else if (!split) return 0;
        }
        if (end == at) return 0;
        fit->from[fit->lines] = (u16)at;
        fit->length[fit->lines] = (u16)(end - at);
        fit->lines++;
        at = end;
        while (at < length && text[at] == ' ') at++;
    }
    fit->cut = at < length;
    return !fit->cut;
}

/* The largest size in which all of the text stands in a box of this size. */
static void condor_fit(struct condor_fit *fit, const char *text, int room, int height) {
    for (u32 size = CONDOR_XL; size <= CONDOR_S; size++) {
        u32 pitch = condor_cap[size] * 4U / 3U;
        /* The last line needs the capitals and the marks only. */
        u32 most = ((u32)height + pitch - condor_cap[size] - condor_cap[size] / 4U) / pitch;
        if (most > CONDOR_LINES) most = CONDOR_LINES;
        if (!most) continue;
        if (condor_wrap(fit, text, size, room, most, size == CONDOR_S)) return;
    }
}

/* Draws what condor_fit chose, in the middle of the box from top, height high. */
static void condor_block(const struct condor_fit *fit, const char *text, int x, int top, int height,
                         int room, u32 colour, u32 back) {
    int cap = condor_cap[fit->size], pitch = cap * 4 / 3;
    int y = top + (height - (cap + (int)(fit->lines - 1U) * pitch)) / 2;
    for (u32 i = 0U; i < fit->lines; i++, y += pitch) {
        const char *line = text + fit->from[i];
        if (fit->cut && i + 1U == fit->lines) /* all the rest, its middle left out */
            (void)condor_line(fit->size, x, y, condor_keep(line, (u32)string_length(line)), room,
                              colour, back);
        else
            (void)condor_put(fit->size, x, y, line, fit->length[i], colour, back);
    }
}

/* ---- drawing ---- */

/* Three colours of the way from back to colour are enough: the glyphs have
 * four levels. */
static void condor_glyph_rows(const struct condor_op *op, u32 top, int rows) {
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
        int advance = condor_advance(op->size, c);
        if (language_byte((char)c)) {
            static u32 lead;
            int dot = (int)condor_cap[op->size] / 7, wide = 0, tall = 8, first = -1;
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
                    wide = 12, tall = 12, first = 0, dot = (int)condor_cap[op->size] / 10;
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
                            if (px >= 0 && px < CONDOR_W)
                                condor_strip[at * CONDOR_W + px] = op->colour;
                        }
                    }
                }
            }
        } else if (c >= 32U && c <= 126U) {
            const struct condor_glyph *glyph = &condor_glyphs[op->size][c - 32U];
            int left = x + glyph->left, y = op->y + glyph->top - (int)top;
            if (glyph->width && y < rows && y + glyph->height > 0) {
                const u8 *ink = condor_ink + glyph->at;
                u32 count = (u32)glyph->width * glyph->height, column = 0U;
                for (u32 done = 0U; done < count && y < rows; ink++) {
                    u32 run = (u32)(*ink >> 4) + 1U, level = (*ink & 15U) / 5U;
                    done += run;
                    /* Split only at a glyph row, clip each span once and
                     * skip the transparent portion without visiting pixels. */
                    while (run && y < rows) {
                        u32 here = glyph->width - column < run ? glyph->width - column : run;
                        if (level && y >= 0) {
                            int first = left + (int)column, last = first + (int)here;
                            if (first < 0) first = 0;
                            if (last > CONDOR_W) last = CONDOR_W;
                            u32 *out = condor_strip + y * CONDOR_W;
                            u32 colour = lut[level];
                            for (int px = first; px < last; px++) out[px] = colour;
                        }
                        run -= here;
                        column += here;
                        if (column == glyph->width) column = 0U, y++;
                    }
                }
            }
        }
        x += advance > 0 ? advance : 0;
    }
}

static __attribute__((noinline)) void condor_strip_draw(u32 top) {
    for (u32 i = 0U; i < condor_op_count; i++) {
        const struct condor_op *op = &condor_op[i];
        if (op->kind == CONDOR_BOX) {
            int from = op->y - (int)top, to = from + op->h;
            if (from < 0) from = 0;
            if (to > CONDOR_STRIP) to = CONDOR_STRIP;
            for (int y = from; y < to; y++)
                for (int x = op->x; x < op->x + op->w; x++)
                    condor_strip[y * CONDOR_W + x] = op->colour;
        } else if (op->kind == CONDOR_MARK) {
            for (int y = 0; y < op->h; y++) {
                int row = op->y + y - (int)top;
                if (row >= 0 && row < CONDOR_STRIP)
                    bar_blend_row(condor_strip + row * CONDOR_W + op->x,
                                  (const u8 *)op->text + y * op->w, op->w, op->colour);
            }
        } else {
            /* Marks stand above the capitals, tails of , and ( below. */
            int cap = condor_cap[op->size];
            if (op->y + cap * 3 / 2 > (int)top && op->y - cap / 2 < (int)top + CONDOR_STRIP)
                condor_glyph_rows(op, top, CONDOR_STRIP);
        }
    }
}

/* What a strip will hold, as one number. */
static __attribute__((noinline)) u32 condor_sum(u32 top) {
    u32 sum = 2166136261U;
#define CONDOR_MIX(v) (sum = (sum ^ (u32)(v)) * 16777619U)
    for (u32 i = 0U; i < condor_op_count; i++) {
        const struct condor_op *op = &condor_op[i];
        int cap = op->kind != CONDOR_WORDS ? 0 : condor_cap[op->size];
        int low = op->y - cap / 2;
        int high = op->kind != CONDOR_WORDS ? op->y + op->h : op->y + cap * 3 / 2;
        if (high <= (int)top || low >= (int)top + CONDOR_STRIP) continue;
        CONDOR_MIX((u32)(u16)op->x | (u32)(u16)op->y << 16);
        CONDOR_MIX((u32)(u16)op->w | (u32)(u16)op->h << 16);
        CONDOR_MIX(op->colour);
        CONDOR_MIX(op->back ^ (u32)op->size << 24);
        for (u32 n = 0U; n < op->length; n++) CONDOR_MIX((u8)op->text[n]);
    }
#undef CONDOR_MIX
    return sum ? sum : 1U;
}

/* The picture of the chosen game, over the right end of the band. */
static int condor_picture_width(void) {
    if (!view_takes_pictures() || view == VIEW_ADD || !picture_width ||
        picture_item != selected_game())
        return 0;
    return (int)picture_width;
}

static void condor_flush(void) {
    u32 picture = 0U;
    int width = condor_picture_width();
    if (width) picture = picture_item + 1U;
    for (u32 strip = 0U; strip < CONDOR_STRIPS; strip++) {
        u32 top = strip * CONDOR_STRIP, sum = condor_sum(top);
        /* A picture lies over these strips: they go out again with it. */
        int under = top + CONDOR_STRIP > CONDOR_BAND && top < CONDOR_NEXT;
        if (under && picture != condor_picture_shown) condor_shown[strip] = 0U;
        if (sum == condor_shown[strip]) continue;
        condor_shown[strip] = sum;
        condor_strip_draw(top);
        volatile xrgb_quad *to = (volatile xrgb_quad *)(fb + (u64)top * RG34XX_FB_STRIDE);
        const xrgb_quad *from = (const xrgb_quad *)condor_strip;
        for (u32 i = 0U; i < CONDOR_STRIP * CONDOR_W / 4U; i += 2U) {
            to[i] = from[i];
            to[i + 1U] = from[i + 1U];
        }
        BIRD_PROFILE_RECTANGLE(0, (int)top, CONDOR_W, CONDOR_STRIP);
    }
    if (width) {
        u32 height = picture_height < CONDOR_BAND_H - 16U ? picture_height : CONDOR_BAND_H - 16U;
        u32 x = (u32)(CONDOR_RIGHT - width);
        u32 y = CONDOR_BAND + (CONDOR_BAND_H - height) / 2U;
        art_draw((u32 *)(fb + (u64)y * RG34XX_FB_STRIDE) + x, RG34XX_FB_WIDTH, picture_blocks,
                 picture_width, height);
    }
    condor_picture_shown = picture;
    framebuffer_barrier();
}

/* ---- the parts of a frame ---- */

/* Each root has a colour, all light enough for black letters. */
static u32 condor_colour(void) {
    static const u32 colours[] = {
        CONDOR_YELLOW, 0xff9ecbU /* Listen */, 0x8fe3ffU /* Read */, 0xffb266U /* Watch */,
        0xb6f27aU /* Create */, 0xd0b8ffU /* Tools */, 0xc9d4e0U /* Recent */,
        0x7fe8c8U /* Manage */, 0xff9a8aU /* Quit */};
    u32 node = view_node(), place = 0U;
    if (!node && view == VIEW_MENU) {
        u32 item = item_on_row(selection);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = item & ITEM_INDEX;
    }
    while (node && menu_parent(node)) node = menu_parent(node);
    for (u32 i = 1U; i <= node && i < menu_node_count; i++)
        if (!menu_parent(i)) place++;
    return place && place <= 9U ? colours[place - 1U] : CONDOR_YELLOW;
}

/* A setting's or a fact's row is "LABEL VALUE" in one string. */
static const char *condor_value(u32 item, char *label, u32 room, int *changes) {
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

/* The row before or after the chosen one: one line, and its value. */
static void condor_peek(u32 index, int y) {
    u32 item = item_on_row(index);
    const char *name = item_name(item), *value;
    int changes, end = CONDOR_RIGHT;
    u32 tone = view == VIEW_MENU && row_is_muted(index) ? CONDOR_FAINT : CONDOR_SOFT;
    char label[64];
    if (!name) return;
    value = condor_value(item, label, sizeof(label), &changes);
    if (value) {
        u32 size = condor_has(CONDOR_S, value);
        int width = condor_width(size, value, (u32)string_length(value));
        name = condor_keep(label, (u32)string_length(label));
        if (width > 300) {
            width = 300;
            u32 length = (u32)string_length(value);
            u32 tail = length < 9U ? length / 3U : 9U;
            int dots = condor_width(size, "...", 3U);
            int suffix = condor_width(size, value + length - tail, tail);
            if (suffix + dots > width) {
                /* Keep the final whole glyphs that actually fit after the dots. */
                while (tail && suffix + dots > width) {
                    u32 start = length - tail;
                    u8 c = (u8)value[start];
                    tail--;
                    if (tail && language_byte((char)c) && c < 0x20U &&
                        c > menu_glyphs[0]) tail--;
                    suffix = condor_width(size, value + length - tail, tail);
                }
                if (tail && length > tail && language_byte(value[length - tail - 1U]) &&
                    (u8)value[length - tail - 1U] < 0x20U &&
                    (u8)value[length - tail - 1U] > menu_glyphs[0]) {
                    tail--;
                    suffix = condor_width(size, value + length - tail, tail);
                }
                int prefix = 0;
                u32 head = 0;
                while (head + tail < length) {
                    u8 c = (u8)value[head];
                    u32 bytes = language_byte((char)c) && c < 0x20U && c > menu_glyphs[0] ? 2U : 1U;
                    if (head + tail + bytes > length) break;
                    int step = condor_width(size, value + head, bytes);
                    if (prefix + step + dots + suffix > width) break;
                    prefix += step;
                    head += bytes;
                }
                while (head && value[head - 1U] == ' ') prefix -= condor_advance(size, ' '), head--;
                (void)condor_put(size, end - width, y, value, head, tone, CONDOR_BLACK);
                (void)condor_put(size, end - width + prefix, y, "...", 3U, tone, CONDOR_BLACK);
                (void)condor_put(size, end - width + prefix + dots, y, value + length - tail,
                                 tail, tone, CONDOR_BLACK);
            } else {
                (void)condor_line(size, end - width, y, value, width, tone, CONDOR_BLACK);
            }
        } else {
            (void)condor_put(size, end - width, y, value, (u32)string_length(value), tone, CONDOR_BLACK);
        }
        end -= width + 24;
    }
    (void)condor_line(CONDOR_S, CONDOR_LEFT, y, name, end - CONDOR_LEFT, tone, CONDOR_BLACK);
}

static int condor_favorite(u32 index) {
    if (view == VIEW_ADD) return add_row_is_member(index);
    return view != VIEW_FAVORITES && is_item_favorite(item_on_row(index));
}

/* The chosen row, filling the middle. */
static void condor_chosen(u32 back) {
    u32 item = item_on_row(selection);
    const char *name = item_name(item), *value, *note = selected_note();
    int changes = 0, height = CONDOR_BAND_H - 16, top = CONDOR_BAND + 8;
    int picture = condor_picture_width();
    int room = CONDOR_RIGHT - CONDOR_LEFT - (picture ? picture + 16 : 0);
    int muted = view == VIEW_MENU && row_is_muted(selection);
    u32 ink = CONDOR_BLACK;
    struct condor_fit fit;
    char label[64];
    if (muted) back = CONDOR_FAINT;
    condor_box(0, CONDOR_BAND, CONDOR_W, CONDOR_BAND_H, back);
    if (!name) return;
    if (note) {
        height -= 44;
        (void)condor_line(CONDOR_XS, CONDOR_LEFT, CONDOR_NEXT - 38, note, room, ink, back);
    }
    struct game_facts facts;
    if (look_facts(&facts)) {
        /* At the foot of the band, above a note: the year and the players,
         * then the kind of game, and the maker where no picture takes room. */
        char when[32], who[48];
        const char *line[3];
        int lines = 0;
        raise_facts(&facts);
        (void)join_facts(when, sizeof(when), facts.year, ", ", facts.players);
        (void)join_facts(who, sizeof(who), facts.maker, "", "");
        if (when[0]) line[lines++] = when;
        if (facts.genre[0]) line[lines++] = facts.genre;
        if (who[0] && !picture) line[lines++] = who;
        int y = CONDOR_NEXT - (note ? 40 : 2) - lines * 34;
        for (int i = 0; i < lines; i++)
            (void)condor_line(CONDOR_XS, CONDOR_LEFT, y + i * 34,
                              condor_keep(line[i], (u32)string_length(line[i])), room, ink, back);
        height -= lines * 34;
    }
    if (condor_favorite(selection)) {
        /* Its own line, so the name keeps the whole width. */
        int x = condor_word(CONDOR_XS, CONDOR_LEFT, top + 2, "*", ink, back);
        if (view != VIEW_ADD)
            (void)condor_line(CONDOR_XS, x + 10, top + 2, menu_node[MENU_NODE_FAVORITES].label,
                              room - x, ink, back);
        top += 36, height -= 36;
    }
    value = condor_value(item, label, sizeof(label), &changes);
    if (value) {
        u32 size = condor_has(CONDOR_S, label);
        const char *kept = condor_keep(label, (u32)string_length(label));
        int cap = condor_cap[size], arrows = changes ? 84 : 0;
        (void)condor_line(size, CONDOR_LEFT, top + 8, kept, room, ink, back);
        top += cap + 18, height -= cap + 18;
        condor_fit(&fit, value, room - arrows * 2, height);
        condor_block(&fit, value, CONDOR_LEFT + arrows, top, height, room - arrows * 2, ink, back);
        if (changes) {
            (void)condor_word(CONDOR_L, CONDOR_LEFT, top + (height - 84) / 2, "<", ink, back);
            (void)condor_word(CONDOR_L, CONDOR_RIGHT - condor_width(CONDOR_L, ">", 1U),
                              top + (height - 84) / 2, ">", ink, back);
        }
        return;
    }
    condor_fit(&fit, name, room, height);
    condor_block(&fit, name, CONDOR_LEFT, top, height, room, ink, back);
}

/* Where the chosen row is in its list: a bar down the right edge. */
static void condor_rail(u32 count) {
    int top = CONDOR_HEAD + 8, height = CONDOR_FOOT - CONDOR_HEAD - 16;
    int size = height / (int)count, y;
    if (count < 2U) return;
    if (size < 28) size = 28;
    y = top + (int)((u64)(u32)(height - size) * selection / (count - 1U));
    /* On the band the rail is black, above and below it grey. */
    condor_box(702, top, 14, CONDOR_BAND - top, CONDOR_LINE);
    condor_box(702, CONDOR_NEXT, 14, top + height - CONDOR_NEXT, CONDOR_LINE);
    condor_box(702, CONDOR_BAND, 14, CONDOR_BAND_H, 0x222222U);
    condor_box(702, y, 14, size, CONDOR_WHITE);
}

static void condor_list(u32 colour) {
    u32 count = current_count();
    if (!count) {
        if (view != VIEW_MENU) {
            struct condor_fit fit;
            const char *word = menu_word[WORD_LOADING];
            condor_fit(&fit, word, CONDOR_RIGHT - CONDOR_LEFT, CONDOR_BAND_H);
            condor_block(&fit, word, CONDOR_LEFT, CONDOR_BAND, CONDOR_BAND_H,
                         CONDOR_RIGHT - CONDOR_LEFT, CONDOR_WHITE, CONDOR_BLACK);
        }
        return;
    }
    if (selection >= count) return;
    if (selection) condor_peek(selection - 1U, CONDOR_HEAD + 18);
    condor_chosen(colour);
    if (selection + 1U < count) condor_peek(selection + 1U, CONDOR_NEXT + 16);
    condor_rail(count);
}

/* The keys, ten across, as large as the screen lets them be. */
static void condor_keyboard(void) {
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key;
        int x = (int)search_key_column(key) * 72, y = 214 + (int)search_key_row(key) * 54;
        int width = wide ? 144 : 72;
        u32 back = lit ? CONDOR_YELLOW : CONDOR_BLACK, ink = lit ? CONDOR_BLACK : CONDOR_WHITE;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE]
                                : condor_keep(letter, 1U);
        u32 size = wide ? CONDOR_XS : CONDOR_S;
        condor_box(x + 2, y + 1, width - 4, 52, back);
        int across = condor_width(size, word, (u32)string_length(word));
        (void)condor_word(size, x + (width - across) / 2, y + (54 - condor_cap[size]) / 2, word,
                          ink, back);
    }
}

/* Typing: what was typed, the best match, and the keys. */
static void condor_typing(void) {
    char text[SEARCH_MAX + 2U];
    u32 length = 0U;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    (void)condor_line(CONDOR_M, CONDOR_LEFT, CONDOR_HEAD + 18,
                      condor_keep(text, length), 700 - CONDOR_LEFT, CONDOR_WHITE, CONDOR_BLACK);
    if (search_count) {
        const char *name = item_name(item_on_row(0U));
        if (name)
            (void)condor_line(CONDOR_S, CONDOR_LEFT, 156, name, 700 - CONDOR_LEFT, CONDOR_SOFT,
                              CONDOR_BLACK);
    } else {
        (void)condor_line(CONDOR_S, CONDOR_LEFT, 156,
                          menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT],
                          700 - CONDOR_LEFT, CONDOR_SOFT, CONDOR_BLACK);
    }
    condor_keyboard();
}

/* A game's or a system's emulator and power: two halves. */
static void condor_choices(u32 colour) {
    const char *note = choices_note();
    for (u32 row = 0U; row < current_count(); row++) {
        int top = CONDOR_HEAD + 6 + (int)row * 172, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 back = lit ? colour : CONDOR_BLACK;
        u32 ink = lit ? CONDOR_BLACK : fixed ? CONDOR_FAINT : CONDOR_WHITE;
        const char *value = row ? choices_power_text() : choices_core_text();
        struct condor_fit fit;
        value = condor_keep(value, (u32)string_length(value));
        condor_box(0, top, CONDOR_W, 166, back);
        (void)condor_line(CONDOR_S, CONDOR_LEFT, top + 16,
                          menu_word[row ? WORD_POWER : WORD_EMULATOR], 660, ink, back);
        condor_fit(&fit, value, 500, 100);
        condor_block(&fit, value, 108, top + 62, 100, 500, ink, back);
        if (!fixed) {
            (void)condor_word(CONDOR_L, CONDOR_LEFT, top + 70, "<", ink, back);
            (void)condor_word(CONDOR_L, 650, top + 70, ">", ink, back);
        }
    }
    if (note) (void)condor_line(CONDOR_XS, CONDOR_LEFT, 400, note, 680, CONDOR_SOFT, CONDOR_BLACK);
}


static int condor_gap; /* between two button hints */

/* A button's letter in a white square, then what it does. */
static int condor_hint(int x, const char *button, const char *word) {
    int wide = condor_width(CONDOR_XS, button, (u32)string_length(button)) + 18;
    if (wide < 36) wide = 36;
    condor_box(x, CONDOR_FOOT + 7, wide, 38, bird_key_fill(button, CONDOR_WHITE));
    (void)condor_word(CONDOR_XS, x + 9, CONDOR_FOOT + 13, bird_key_mark(button), bird_key_ink(button, CONDOR_BLACK),
                      bird_key_fill(button, CONDOR_WHITE));
    bird_key_over(button, x + wide / 2, CONDOR_FOOT + 26, 30, bird_key_ink(button, CONDOR_BLACK),
                  condor_box);
    x += wide + 8;
    if (word[0]) x = condor_word(CONDOR_XS, x, CONDOR_FOOT + 13, word, CONDOR_WHITE, CONDOR_BLACK);
    return x + condor_gap;
}

static int condor_hint_width(const char *button, const char *word) {
    int wide = condor_width(CONDOR_XS, button, (u32)string_length(button)) + 18;
    if (wide < 36) wide = 36;
    return wide + 8 + condor_width(CONDOR_XS, word, (u32)string_length(word)) + condor_gap;
}

static void condor_footer(void) {
    const char *button[5], *word[5], *action = selected_action();
    u32 count = 0U;
    int x = 8;
    condor_box(0, CONDOR_FOOT, CONDOR_W, 2, CONDOR_LINE);
#define CONDOR_HINT(b, w) (button[count] = (b), word[count] = (w), count++)
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        CONDOR_HINT("A", menu_word[WORD_REPLACE]);
        CONDOR_HINT("B", menu_word[WORD_KEEP]);
    } else {
        /* The most wanted first: the last ones lose their words, then go. */
        if (action) CONDOR_HINT("A", action);
        if (view != VIEW_MENU || menu_page)
            CONDOR_HINT("B", menu_word[view == VIEW_SEARCH && search_length &&
                                       selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite())
            CONDOR_HINT("Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) CONDOR_HINT("X", menu_word[WORD_RANDOM]);
    }
#undef CONDOR_HINT
    int total = 0;
    for (condor_gap = 18;; condor_gap -= 4) {
        total = 0;
        for (u32 i = 0U; i < count; i++) total += condor_hint_width(button[i], word[i]);
        if (total - condor_gap <= CONDOR_W - 16 || condor_gap <= 10) break;
    }
    /* As the plain menu does when room runs out: X keeps a "?". */
    for (u32 i = 0U; total - condor_gap > CONDOR_W - 16 && i < count; i++)
        if (word[i] == menu_word[WORD_RANDOM]) {
            total -= condor_hint_width(button[i], word[i]) - condor_hint_width(button[i], "?");
            word[i] = "?";
        }
    for (u32 i = count; total - condor_gap > CONDOR_W - 16 && i > 2U; i--) {
        total -= condor_hint_width(button[i - 1U], word[i - 1U]) -
                 condor_hint_width(button[i - 1U], "");
        word[i - 1U] = "";
    }
    for (u32 i = 0U; i < count; i++) {
        if (x + condor_hint_width(button[i], word[i]) - condor_gap > CONDOR_W) break;
        x = condor_hint(x, button[i], word[i]);
    }
}

/* Where you are on the left, the place in the list and the battery on the right.
 * Something queued, or a question about it, takes the whole line. */
static void condor_header(u32 colour) {
    char text[24];
    const char *title;
    int end = 708;
    u32 length, count;
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *head = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                         ? WORD_REPLACE : WORD_QUEUED];
        condor_box(0, 0, CONDOR_W, CONDOR_HEAD - 4, CONDOR_YELLOW);
        int x = condor_word(CONDOR_XS, CONDOR_LEFT, 12, head, CONDOR_BLACK, CONDOR_YELLOW);
        (void)condor_line(CONDOR_XS, x + 18, 12, pending_launch_name(&pending_launch),
                          708 - x - 18, CONDOR_BLACK, CONDOR_YELLOW);
        return;
    }
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        if (charging_state == 1) text[length++] = '+';
        end -= condor_width(CONDOR_XS, text, length);
        (void)condor_put(CONDOR_XS, end, 12, condor_keep(text, length), length,
                         charging_state == 1 ? 0x7dff8aU : battery_percent <= 15 ? 0xff7a6bU
                                                                               : CONDOR_WHITE,
                         CONDOR_BLACK);
        end -= 28;
    }
    end = draw_bar_smooth(condor_mark_put, end + 12, 16, CONDOR_WHITE, BAR_LARGE) - 16;
    count = current_count();
    if (view != VIEW_CHOICES && !(view == VIEW_SEARCH && selection == SEARCH_KEYS) && count > 1U &&
        selection < count) {
        length = append_number(text, 0U, selection + 1U);
        text[length++] = '/';
        length = append_number(text, length, count);
        end -= condor_width(CONDOR_XS, text, length);
        (void)condor_put(CONDOR_XS, end, 12, condor_keep(text, length), length, CONDOR_WHITE,
                         CONDOR_BLACK);
        end -= 28;
    } else if (view == VIEW_SEARCH && search_count) {
        length = append_number(text, 0U, search_count);
        end -= condor_width(CONDOR_XS, text, length);
        (void)condor_put(CONDOR_XS, end, 12, condor_keep(text, length), length, CONDOR_WHITE,
                         CONDOR_BLACK);
        end -= 28;
    }
    title = view == VIEW_CHOICES ? item_name(choices.item)
                        : view == VIEW_SEARCH ? menu_node[view_node()].label
                        : view == VIEW_MENU ? menu_node[menu_page].label : current_sidebar_label();
    /* What Left and Right do here, where the title leaves room for it. */
    if ((view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES) && count > 1U && title &&
        condor_width(CONDOR_XS, title, (u32)string_length(title)) <
            end - CONDOR_LEFT - condor_width(CONDOR_XS, "< > A-Z", 7U) - 28) {
        end -= condor_width(CONDOR_XS, "< > A-Z", 7U);
        (void)condor_word(CONDOR_XS, end, 12, "< > A-Z", CONDOR_SOFT, CONDOR_BLACK);
        end -= 28;
    }
    if (title)
        (void)condor_line(CONDOR_XS, CONDOR_LEFT, 12, title, end - CONDOR_LEFT, colour,
                          CONDOR_BLACK);
}

static __attribute__((noinline)) void condor_compose(void) {
    u32 colour = condor_colour();
    condor_op_count = 0U;
    condor_pool_used = 0U;
    condor_box(0, 0, CONDOR_W, CONDOR_H, CONDOR_BLACK);
    condor_header(colour);
    if (view == VIEW_CHOICES) condor_choices(colour);
    else if (view == VIEW_SEARCH && selection == SEARCH_KEYS) condor_typing();
    else condor_list(colour);
    condor_footer();
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    condor_compose();
    condor_flush();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* The whole frame follows at once when the buttons work, so there is nothing to
 * draw here then. Before that, plain black. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    for (u32 i = 0U; i < CONDOR_STRIPS; i++) condor_shown[i] = 0U;
    if (input_fd >= 0) return 1;
    condor_op_count = 0U;
    condor_box(0, 0, CONDOR_W, CONDOR_H, CONDOR_BLACK);
#ifdef BIRD_GOODBYE
    (void)condor_word(CONDOR_L, CONDOR_LEFT, 198, LOOK_SAYS("HOME"), CONDOR_WHITE, CONDOR_BLACK);
#endif
    condor_flush();
    pending_render_invalid = 0U;
    return 1;
}

/* Every button does what it does in the plain menu, */
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

/* but that Left and Right, which only repeat Up and Down there, jump to the
 * last or the next letter in a list of games or media. L2 and R2 still do. */
static int look_move(u32 code, int *direction, u32 *steps) {
    if ((view != VIEW_GAMES && view != VIEW_MEDIA_ENTRIES) ||
        (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT))
        return 0;
    *direction = code == BTN_DPAD_LEFT ? -1 : 1;
    *steps = letter_steps(*direction);
    return 1;
}

static void look_input(void) {}
static u64 look_poll_timeout(u64 timeout_ms) { return timeout_ms; }
static void look_service(void) {}

/* For counting a whole frame's cost (tools/look/film.c). */
static void condor_redraw(void) {
    for (u32 i = 0U; i < CONDOR_STRIPS; i++) condor_shown[i] = 0U;
    condor_compose();
    condor_flush();
}

/* ---- the quick panel (bird-quick-style.h) ---- */

static void look_panel(struct quick_style *s) {
    s->back = s->title_bar = CONDOR_BLACK;
    s->edge = CONDOR_WHITE;
    s->edge_px = 4;
    s->line = CONDOR_LINE;
    s->title = CONDOR_YELLOW;
    s->text = s->quiet = CONDOR_WHITE;
    s->lit = s->lit_bar = CONDOR_YELLOW;
    s->lit_ink = CONDOR_BLACK;
    s->badge = CONDOR_WHITE;
    s->badge_ink = CONDOR_BLACK;
    s->badge_radius = 0;
    s->width = 620;
    s->row_h = 56;
    s->title_h = 56;
    s->foot_h = 48;
    s->button = 34;
}

static int look_panel_glyph(int small, u8 c, struct quick_glyph *g) {
    u32 size = small ? CONDOR_XS : CONDOR_S;
    const struct condor_glyph *of;
    if (c < 32 || c > 126) return 0;
    of = &condor_glyphs[size][c - 32U];
    if (!of->advance) return 0;
    *g = (struct quick_glyph){condor_ink + of->at, 1, of->width, of->height, of->left,
                              of->top - condor_cap[size] / 2, of->advance};
    return 1;
}
