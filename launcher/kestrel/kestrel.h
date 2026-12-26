/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Kestrel: the menu as the computer of a film set (apps/kestrel/README.md). Thin
 * glowing frames that draw themselves in, readouts of the clock, the battery,
 * the card and the library, and a bright block that the D-pad moves. The idea
 * of a desk full of framed readouts is eDEX-UI's (GitSquared, GPL-3.0); the
 * code, the letters and the drawing here are our own. Built only as a look
 * (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file only draws. A frame is first written down as a
 * list of boxes, frame lines and words, then drawn into a strip of the screen at
 * a time, and a strip that would come out as it did last time is not drawn. A
 * readout changes when what it shows does and the menu draws again: nothing
 * here wakes for it. Part of bird-launcher.c. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* for the clock */

/* How long the frames of a new page take to draw themselves. 0: at once. The
 * words are there from the first, and any press finishes the frames. */
#ifndef KES_DRAW_MS
#define KES_DRAW_MS 180U
#endif
#define KES_TICK_MS 16U

#define KES_W 720
#define KES_H 480
#define KES_STRIP 24
#define KES_STRIPS (KES_H / KES_STRIP)
/* A strip is checked and written in pieces, so that a move writes little. */
#define KES_PIECE 144
#define KES_PIECES (KES_W / KES_PIECE)

#define KES_BACK 0x070502U
#define KES_DOT 0x2a1e08U
#define KES_LINE 0xb87a08U
#define KES_HALO 0x3a2602U
#define KES_CORNER 0xffd27aU
#define KES_INK 0xffd48aU
#define KES_SOFT 0xb08a45U
#define KES_FAINT 0x66522cU
#define KES_LIT 0xffb000U  /* the chosen block */
#define KES_LIT_INK 0x120b00U
#define KES_LIT_HALO 0x6b4700U
#define KES_WARN 0xff5a36U
#define KES_GOOD 0xd8ff8aU

/* The screen: three readouts, the page, the buttons. */
#define KES_LEFT 10
#define KES_RIGHT 710
#define KES_TOP_Y 10
#define KES_TOP_H 72
#define KES_PAGE_Y 92
#define KES_PAGE_H 344
#define KES_FOOT_Y 446
#define KES_FOOT_H 24
#define KES_ROW_Y (KES_PAGE_Y + 30)
#define KES_ROW_H 34
#define KES_SIDE_W 214

enum { KES_BOX, KES_FRAME, KES_WORDS, KES_MARK };

struct kes_op {
    const char *text;
    u32 colour;
    short x, y, w, h; /* words: y is the top of the capitals */
    u16 length;
    u8 kind, size; /* a frame's size: 1 it draws itself in */
};

#define KES_OPS 220U
#define KES_POOL 2048U

static struct kes_op kes_op[KES_OPS];
static u32 kes_op_count;
static char kes_pool[KES_POOL];
static u32 kes_pool_used;
static u32 kes_strip[KES_STRIP * KES_W] __attribute__((aligned(16)));
static u32 kes_shown[KES_STRIPS][KES_PIECES]; /* what each piece held, 0: unknown */
static u32 kes_sums[KES_STRIPS][KES_PIECES];  /* what it would hold now */
static u32 kes_picture_shown;
static u32 kes_part = 256U; /* how much of a new page's frames is drawn */
static u32 kes_page_id, kes_pressed;
static u64 kes_began_ms, kes_next_ms;

static struct {
    char zone[64];
    u8 known, twelve;
} kes_clock;

static struct {
    u64 size, free; /* bytes */
    u8 known;
} kes_card;

/* ---- writing a frame down ---- */

static struct kes_op *kes_new(void) {
    static struct kes_op spare;
    return kes_op_count < KES_OPS ? &kes_op[kes_op_count++] : &spare;
}

static void kes_box(int x, int y, int w, int h, u32 colour) {
    struct kes_op *op = kes_new();
    *op = (struct kes_op){0, colour, (short)x, (short)y, (short)w, (short)h, 0, KES_BOX, 0};
}

/* A smooth mark (bird-marks.h). size says which shape, for the piece's sum. */
static void kes_mark_put(int x, int y, const u8 *mask, int w, int h, u32 colour) {
    struct kes_op *op = kes_new();
    *op = (struct kes_op){(const char *)mask, colour, (short)x, (short)y, (short)w, (short)h, 0,
                          KES_MARK, (u8)(menu_marks >> MARK_STRENGTH & 3U)};
}

static void kes_frame_op(int x, int y, int w, int h, int draws) {
    struct kes_op *op = kes_new();
    *op = (struct kes_op){0, KES_LINE, (short)x, (short)y, (short)w, (short)h, 0, KES_FRAME,
                          (u8)draws};
}

/* Text made here must outlive the frame's description. */
static const char *kes_keep(const char *text, u32 length) {
    char *to = kes_pool + kes_pool_used;
    if (length + 1U > KES_POOL - kes_pool_used) return "";
    for (u32 i = 0U; i < length; i++) to[i] = text[i];
    to[length] = 0;
    kes_pool_used += length + 1U;
    return to;
}

/* How many places a text takes: a letter from a language file may take two. */
static u32 kes_places(const char *text, u32 length) {
    u32 places = 0U;
    for (u32 i = 0U; i < length; i++, places++)
        if (language_byte(text[i]) && (u8)text[i] < 0x20U && (u8)text[i] > menu_glyphs[0] &&
            i + 1U < length) {
            i++;
            places++;
        }
    return places;
}

static int kes_width(u32 size, const char *text) {
    return (int)kes_places(text, (u32)string_length(text)) * kes_advance[size];
}

static int kes_put(u32 size, int x, int y, const char *text, u32 length, u32 colour) {
    struct kes_op *op = kes_new();
    int width = (int)kes_places(text, length) * kes_advance[size];
    *op = (struct kes_op){text, colour, (short)x, (short)y, (short)width, 0, (u16)length,
                          KES_WORDS, (u8)size};
    return x + width;
}

/* One line, ".." where it does not fit. Returns where it ends. */
static int kes_line(u32 size, int x, int y, const char *text, int room, u32 colour) {
    u32 length = (u32)string_length(text), most = (u32)(room / kes_advance[size]);
    if (kes_places(text, length) <= most) return kes_put(size, x, y, text, length, colour);
    u32 n = 0U, places = 0U;
    while (n < length) {
        u32 step = kes_places(text + n, 2U) == 2U && language_byte(text[n]) &&
                   (u8)text[n] < 0x20U && (u8)text[n] > menu_glyphs[0] ? 2U : 1U;
        if (places + step + 2U > most) break;
        places += step == 2U ? 2U : 1U;
        n += step;
    }
    while (n && text[n - 1U] == ' ') n--;
    x = kes_put(size, x, y, text, n, colour);
    return kes_put(size, x, y, "..", 2U, colour);
}

static void kes_right(u32 size, int end, int y, const char *text, u32 colour) {
    (void)kes_put(size, end - kes_width(size, text), y, text, (u32)string_length(text), colour);
}

static void kes_word(u32 size, int x, int y, const char *text, u32 colour) {
    (void)kes_put(size, x, y, text, (u32)string_length(text), colour);
}

/* A long text over up to lines lines, broken at spaces where it has them. */
static void kes_wrap(u32 size, int x, int y, const char *text, int room, u32 lines, u32 colour) {
    u32 length = (u32)string_length(text), most = (u32)(room / kes_advance[size]), at = 0U;
    for (u32 line = 0U; line < lines && at < length; line++) {
        u32 end = at + most;
        if (end >= length) {
            end = length;
        } else if (line + 1U == lines || language_byte(text[0])) {
            (void)kes_line(size, x, y, text + at, room, colour);
            return;
        } else {
            u32 space = end;
            while (space > at && text[space] != ' ') space--;
            if (space > at) end = space;
        }
        (void)kes_put(size, x, y, text + at, end - at, colour);
        at = end;
        while (at < length && text[at] == ' ') at++;
        y += kes_cap[size] + 8;
    }
}

/* Numbers. */
static const char *kes_number(u32 value, const char *after) {
    char text[32];
    u32 length = append_number(text, 0U, value);
    while (*after && length < sizeof(text) - 1U) text[length++] = *after++;
    return kes_keep(text, length);
}

static const char *kes_pair(u32 a, const char *between, u32 b) {
    char text[32];
    u32 length = append_number(text, 0U, a);
    while (*between && length < 24U) text[length++] = *between++;
    length = append_number(text, length, b);
    return kes_keep(text, length);
}

/* ---- the drawing into a strip, or straight to the screen ---- */

struct kes_surface {
    volatile u32 *to;
    int top, bottom; /* rows of the screen it holds */
    int left, right; /* and the columns to draw */
};

static void kes_fill(const struct kes_surface *s, int x, int y, int w, int h, u32 colour) {
    if (x < s->left) w -= s->left - x, x = s->left;
    if (x + w > s->right) w = s->right - x;
    if (w <= 0) return;
    if (y < s->top) h -= s->top - y, y = s->top;
    if (y + h > s->bottom) h = s->bottom - y;
    for (int row = 0; row < h; row++) {
        volatile u32 *at = s->to + (u32)(y - s->top + row) * KES_W + (u32)x;
        u64 two = (u64)colour << 32 | colour;
        int i = 0;
        if ((x & 1) && w > 0) at[i++] = colour;
        for (; i + 1 < w; i += 2) *(volatile u64 *)(at + i) = two;
        if (i < w) at[i] = colour;
    }
}

/* A frame is drawn by two pens from its top left corner: one along the top and
 * down the right, one down the left and along the bottom. This draws what they
 * pass between two parts of 256. No two lines of it share a point. */
static void kes_side(const struct kes_surface *s, const struct kes_op *op, int pen, int from,
                     int to) {
    int x = op->x, y = op->y, w = op->w, h = op->h;
    int first = pen ? h : w, second = pen ? w : h;
    for (int leg = 0; leg < 2; leg++) {
        int length = leg ? second : first, start = leg ? first : 0;
        int a = from - start, b = to - start;
        int across = pen ? leg : !leg;
        if (a < 0) a = 0;
        if (b > length) b = length;
        if (a >= b) continue;
        if (across) {
            int row = pen ? y + h - 1 : y;
            int l = a > 1 ? a : 1, r = b < w - 1 ? b : w - 1;
            kes_fill(s, x + a, row, b - a, 1, op->colour);
            if (r > l) {
                kes_fill(s, x + l, row - 1, r - l, 1, KES_HALO);
                kes_fill(s, x + l, row + 1, r - l, 1, KES_HALO);
            }
            /* The corners stand out. */
            if (a < 9) kes_fill(s, x + a, row, (b < 9 ? b : 9) - a, 1, KES_CORNER);
            if (b > w - 9) {
                int c = a > w - 9 ? a : w - 9;
                kes_fill(s, x + c, row, b - c, 1, KES_CORNER);
            }
        } else {
            int column = pen ? x : x + w - 1;
            int t = a > 1 ? a : 1, e = b < h - 1 ? b : h - 1;
            if (e > t) kes_fill(s, column, y + t, 1, e - t, op->colour);
            if (t < 9 && e > t) kes_fill(s, column, y + t, 1, (e < 9 ? e : 9) - t, KES_CORNER);
            if (e > h - 9) {
                int c = t > h - 9 ? t : h - 9;
                if (e > c) kes_fill(s, column, y + c, 1, e - c, KES_CORNER);
            }
            t = a > 2 ? a : 2;
            e = b < h - 2 ? b : h - 2;
            if (e > t) {
                kes_fill(s, column - 1, y + t, 1, e - t, KES_HALO);
                kes_fill(s, column + 1, y + t, 1, e - t, KES_HALO);
            }
        }
    }
}

static void kes_outline(const struct kes_surface *s, const struct kes_op *op, u32 from, u32 to) {
    int whole = op->w + op->h;
    for (int pen = 0; pen < 2; pen++)
        kes_side(s, op, pen, (int)((u32)whole * from >> 8), (int)((u32)whole * to >> 8));
}

static u32 kes_mix(u32 under, u32 over, u32 level) {
    u32 rb = under & 0xff00ffU, g = under & 0x00ff00U;
    rb = (rb * (15U - level) + (over & 0xff00ffU) * level) * 17U >> 8;
    g = (g * (15U - level) + (over & 0x00ff00U) * level) * 17U >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* One of our letters into the strip. A letter over the edge of the piece being
 * drawn also writes beside it, which is not copied out. */
static void kes_glyph_draw(u32 top, const struct kes_glyph *g, int x, int y, u32 colour) {
    const u8 *from = kes_ink + g->at;
    u32 run = 0U, level = 0U;
    x += g->left;
    y += g->top - (int)top;
    if (y >= KES_STRIP || y + g->height <= 0) return;
    for (int row = 0; row < g->height && y + row < KES_STRIP; row++)
        for (int column = 0; column < g->width; column++) {
            if (!run) run = (u32)(*from >> 4) + 1U, level = *from++ & 15U;
            run--;
            if (level && y + row >= 0 && (u32)(x + column) < KES_W) {
                u32 *at = &kes_strip[(u32)(y + row) * KES_W + (u32)(x + column)];
                *at = level == 15U ? colour : kes_mix(*at, colour, level);
            }
        }
}

/* The words of a strip. A letter from the language file is its dots, doubled or
 * trebled. */
static void kes_words(const struct kes_surface *s, const struct kes_op *op) {
    u32 top = (u32)s->top;
    int x = op->x, advance = kes_advance[op->size];
    int scale = op->size == KES_XL ? 4 : op->size >= KES_L ? 3 : 2;
    int below = op->y + kes_cap[op->size] + 10;
    if (below <= (int)top || op->y - 14 >= (int)top + KES_STRIP) return;
    for (u32 i = 0U; i < op->length; i++, x += advance) {
        u8 c = (u8)op->text[i];
        if (language_byte((char)c)) {
            if (c >= 0x20U) continue;
            if (c > menu_glyphs[0]) {
                if (i + 1U >= op->length) return;
                u32 wide = (u32)(c - menu_glyphs[0] - 1U) * 128U + ((u8)op->text[++i] - 0x80U);
                if (wide < menu_wide_glyphs) {
                    const u8 *bits = menu_glyphs + 1U + menu_glyphs[0] * 8U + wide * 24U;
                    int dot = op->size >= KES_L ? 2 : 1;
                    for (int y = 0; y < 12; y++) {
                        u32 row = (u32)bits[y * 2] | (u32)bits[y * 2 + 1] << 8;
                        for (int b = 0; b < 12; b++)
                            if (row >> (11 - b) & 1U)
                                kes_fill(s, x + b * dot, op->y + y * dot, dot, dot, op->colour);
                    }
                }
                x += advance;
            } else {
                const u8 *rows = menu_glyphs + 1U + (c - 1U) * 8U;
                for (int y = 0; y < 8; y++)
                    for (int b = 0; b < 5; b++)
                        if (rows[y] >> (4 - b) & 1U)
                            kes_fill(s, x + b * scale, op->y + (y - 1) * scale, scale, scale,
                                     op->colour);
            }
            continue;
        }
        if (c >= 32U && c <= 126U && x < s->right && x + advance + 4 > s->left)
            kes_glyph_draw(top, &kes_glyphs[op->size][c - 32U], x, op->y, op->colour);
    }
}

/* One piece of one strip, from the list. */
static void kes_piece_draw(u32 top, int left) {
    struct kes_surface s = {(volatile u32 *)kes_strip, (int)top, (int)top + KES_STRIP, left,
                            left + KES_PIECE};
    u64 back = (u64)KES_BACK << 32 | KES_BACK;
    for (u32 y = 0U; y < KES_STRIP; y++) {
        u64 *row = (u64 *)(void *)&kes_strip[y * KES_W + (u32)left];
        for (u32 i = 0U; i < KES_PIECE / 2U; i++) row[i] = back;
    }
    /* A faint grid of points behind everything. */
    for (u32 y = (top + 23U) / 24U * 24U; y < top + KES_STRIP; y += 24U)
        for (u32 x = (u32)left + 12U; x < (u32)left + KES_PIECE; x += 24U)
            kes_strip[(y - top) * KES_W + x] = KES_DOT;
    for (u32 i = 0U; i < kes_op_count; i++) {
        const struct kes_op *op = &kes_op[i];
        if (op->kind == KES_BOX) {
            kes_fill(&s, op->x, op->y, op->w, op->h, op->colour);
        } else if (op->kind == KES_FRAME) {
            if (op->x - 1 < s.right && op->x + op->w + 1 > left)
                kes_outline(&s, op, 0U, op->size ? kes_part : 256U);
        } else if (op->kind == KES_MARK) {
            for (int y = 0; y < op->h; y++) {
                int row = op->y + y - s.top, from = op->x < s.left ? s.left - op->x : 0;
                int to = op->x + op->w > s.right ? s.right - op->x : op->w;
                if (row >= 0 && op->y + y < s.bottom && to > from)
                    bar_blend_row(kes_strip + row * KES_W + op->x + from,
                                  (const u8 *)op->text + y * op->w + from, to - from, op->colour);
            }
        } else if (op->x < s.right && op->x + op->w + 4 > left) {
            kes_words(&s, op);
        }
    }
}

/* What each piece would hold: all that reaches it. */
static void kes_sum(void) {
#define KES_HASH(to, value) ((to) = ((to) ^ (u32)(value)) * 16777619U)
    for (u32 strip = 0U; strip < KES_STRIPS; strip++)
        for (u32 piece = 0U; piece < KES_PIECES; piece++) kes_sums[strip][piece] = 2166136261U;
    for (u32 i = 0U; i < kes_op_count; i++) {
        const struct kes_op *op = &kes_op[i];
        int above = op->kind == KES_WORDS ? op->y - 14 : op->y - 1;
        int below = op->kind == KES_WORDS ? op->y + kes_cap[op->size] + 10 : op->y + op->h + 1;
        int left = op->x - 1, right = op->x + op->w + 4;
        u32 own = 2166136261U;
        KES_HASH(own, op->kind | op->size << 8);
        KES_HASH(own, (u16)op->x | (u32)(u16)op->y << 16);
        KES_HASH(own, (u16)op->w | (u32)(u16)op->h << 16);
        KES_HASH(own, op->colour);
        if (op->kind == KES_FRAME && op->size) KES_HASH(own, kes_part);
        for (u32 n = 0U; n < op->length; n++) KES_HASH(own, (u8)op->text[n]);
        if (above < 0) above = 0;
        if (below > KES_H - 1) below = KES_H - 1;
        if (left < 0) left = 0;
        if (right > KES_W - 1) right = KES_W - 1;
        for (int strip = above / KES_STRIP; strip <= below / KES_STRIP; strip++)
            for (int piece = left / KES_PIECE; piece <= right / KES_PIECE; piece++)
                KES_HASH(kes_sums[strip][piece], own);
    }
#undef KES_HASH
}

static int kes_picture_width(void) {
    if (!view_takes_pictures() || view == VIEW_ADD || !picture_width ||
        picture_item != selected_game())
        return 0;
    return (int)picture_width;
}

static void kes_flush(void) {
    int width = kes_picture_width();
    u32 picture = width ? picture_item + 1U : 0U;
    int x = KES_RIGHT - 8 - width, y = KES_PAGE_Y + 30, bottom = y + (int)picture_height;
    int covered = 0;
    kes_sum();
    for (u32 strip = 0U; strip < KES_STRIPS; strip++) {
        u32 top = strip * KES_STRIP;
        int beside = (int)top + KES_STRIP > KES_PAGE_Y && (int)top < KES_PAGE_Y + KES_PAGE_H;
        for (u32 piece = 0U; piece < KES_PIECES; piece++) {
            int left = (int)(piece * KES_PIECE);
            /* The pieces under a picture go out again when it changes. */
            u32 sum = kes_sums[strip][piece] | 1U;
            if (sum == kes_shown[strip][piece] && !(beside && picture != kes_picture_shown))
                continue;
            kes_shown[strip][piece] = sum;
            kes_piece_draw(top, left);
            for (u32 row = 0U; row < KES_STRIP; row++) {
                volatile u64 *to = (volatile u64 *)(fb + (u64)(top + row) * RG34XX_FB_STRIDE) +
                                   left / 2;
                const u64 *from = (const u64 *)(const void *)&kes_strip[row * KES_W + (u32)left];
                for (u32 i = 0U; i < KES_PIECE / 2U; i++) to[i] = from[i];
            }
            BIRD_PROFILE_RECTANGLE(left, top, KES_PIECE, KES_STRIP);
            if (width && left + KES_PIECE > x && (int)top < bottom && (int)top + KES_STRIP > y)
                covered = 1;
        }
    }
    if (covered)
        art_draw((u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE) + x, RG34XX_FB_WIDTH,
                 picture_blocks, picture_width, picture_height);
    kes_picture_shown = picture;
    framebuffer_barrier();
}

/* ---- the readouts ---- */

struct kes_date { u32 weekday, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct kes_date kes_date_of(long seconds, u32 *year) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct kes_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.weekday = (u32)((days + 4) % 7);
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    *year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    return date;
}

static long kes_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long kes_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = kes_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? kes_days((long)year + 1, 1, 1) : kes_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long kes_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]), year;
    const struct xmb_rule *rule;
    long start, end;
    int summer;
    for (const char *at = kes_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    (void)kes_date_of(utc + rule->std * 60L, &year);
    start = kes_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = kes_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and 12 or 24 hours, and how full the card is: asked once,
 * when the card is there. fstatfs answers from what the mount already counted. */
static void kes_read_card(void) {
    char text[1024];
    long count;
    if (!storage_ready) return;
    if (!kes_card.known) {
        u64 about[16];
        long fd = fixed_open(LIVE_STORAGE_ROOT "/bird-data", O_RDONLY);
        if (fd >= 0) {
            for (u32 i = 0U; i < 16U; i++) about[i] = 0U;
            /* struct statfs: type, block size, blocks, free, available. */
            if (!syscall6(44 /* fstatfs */, fd, (long)about, 0, 0, 0, 0) && about[2]) {
                kes_card.size = about[1] * about[2];
                kes_card.free = about[1] * about[4];
                kes_card.known = 1;
            }
            sys_close((int)fd);
        }
    }
    if (kes_clock.known) return;
    kes_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(kes_clock.zone) && line[5 + n] > ' ') {
                kes_clock.zone[n] = line[5 + n];
                n++;
            }
            kes_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) kes_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* A block with its name on the top line. */
static void kes_block(int x, int y, int w, int h, const char *name, int draws) {
    kes_frame_op(x, y, w, h, draws);
    if (name) kes_word(KES_S, x + 10, y + 8, name, KES_SOFT);
}

/* A bar of twenty cells, parts of a hundred of them lit. */
static void kes_bar(int x, int y, int w, int parts, u32 colour) {
    int cell = w / 20;
    for (int i = 0; i < 20; i++)
        kes_box(x + i * cell, y, cell - 2, 7, i * 5 < parts ? colour : KES_HALO);
}

static const char *kes_gigabytes(u64 bytes, const char *after) {
    char text[32];
    /* In thousands, as cards are sold. */
    u64 tenths = bytes / 100000000UL;
    u32 length = append_number(text, 0U, (u32)(tenths / 10U));
    if (tenths < 1000U) {
        text[length++] = '.';
        length = append_number(text, length, (u32)(tenths % 10U));
    }
    while (*after && length < sizeof(text) - 1U) text[length++] = *after++;
    return kes_keep(text, length);
}

static void kes_readouts(void) {
    static const char days[] = "SUNMONTUEWEDTHUFRISAT";
    static const char months[] = "JANFEBMARAPRMAYJUNJULAUGSEPOCTNOVDEC";
    struct timespec now = {0, 0};
    char text[24];
    u32 length = 0U, year;
    const int y = KES_TOP_Y;

    if (bar_clock()) {
        kes_block(KES_LEFT, y, 250, KES_TOP_H, "CLOCK", 0);
        (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
        struct kes_date date = kes_date_of((long)now.sec + kes_offset((long)now.sec), &year);
        u32 hour = date.hour;
        if (kes_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
        length = append_number(text, 0U, hour);
        text[length++] = ':';
        if (date.minute < 10U) text[length++] = '0';
        length = append_number(text, length, date.minute);
        kes_word(KES_XL, KES_LEFT + 10, y + 28, kes_keep(text, length), KES_INK);
        for (length = 0U; length < 3U; length++) text[length] = days[date.weekday * 3U + length];
        text[length++] = ' ';
        length = append_number(text, length, date.day);
        text[length++] = ' ';
        for (u32 i = 0U; i < 3U; i++) text[length++] = months[(date.month - 1U) * 3U + i];
        kes_right(KES_S, KES_LEFT + 240, y + 36, kes_keep(text, length), KES_INK);
        /* The town of the zone, in capitals. */
        length = 0U;
        for (const char *at = kes_clock.zone; *at; at++) {
            char c = *at;
            if (c == '/') {
                length = 0U;
                continue;
            }
            if (length < 8U) text[length++] = c == '_' ? ' ' : c >= 'a' && c <= 'z' ? (char)(c - 32) : c;
        }
        if (!length) text[0] = 'U', text[1] = 'T', text[2] = 'C', length = 3U;
        kes_right(KES_S, KES_LEFT + 240, y + 52, kes_keep(text, length), KES_SOFT);
    }

    int x = KES_LEFT + 258;
    kes_block(x, y, 214, KES_TOP_H, "POWER", 0);
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 tone = charging_state == 1 ? KES_GOOD : battery_percent <= 15 ? KES_WARN : KES_INK;
        if (bar_battery_percent()) kes_word(KES_XL, x + 10, y + 28, kes_number((u32)battery_percent, "%"), tone);
        kes_right(KES_S, x + 204, y + 8, charging_state == 1 ? "CHARGING" : "BATTERY", tone);
        /* Ten cells, upright. */
        for (int i = 0; i < 10 && bar_battery_icon(); i++)
            kes_box(x + 136 + i * 7, y + 28, 5, 36, i * 10 < battery_percent ? tone : KES_HALO);
    } else {
        kes_word(KES_XL, x + 10, y + 28, "--", KES_FAINT);
    }
    (void)draw_bar_smooth(kes_mark_put, x + 118, y + 2, KES_INK, BAR_REGULAR);

    x += 222;
    kes_block(x, y, KES_RIGHT - x, KES_TOP_H, "CARD", 0);
    if (kes_card.known) {
        u64 used = kes_card.size - (kes_card.free < kes_card.size ? kes_card.free : kes_card.size);
        kes_right(KES_S, KES_RIGHT - 10, y + 8, kes_gigabytes(kes_card.size, " GB"), KES_SOFT);
        kes_word(KES_L, x + 10, y + 27, kes_gigabytes(kes_card.free, " GB FREE"), KES_INK);
        kes_bar(x + 10, y + 56, KES_RIGHT - x - 20, (int)(used * 100U / kes_card.size), KES_LINE);
    } else {
        kes_word(KES_L, x + 10, y + 27, "--", KES_FAINT);
    }
}

/* ---- the pages ---- */

/* A row's name, and for a setting or a fact also its value. */
static const char *kes_split(u32 item, const char **value, u32 *kind) {
    const char *name = item_name(item);
    *value = 0;
    *kind = 0U;
    if (!name || item < ITEM_NODE || item >= ITEM_SYSTEM) return name;
    const struct menu_node *node = &menu_node[item & ITEM_INDEX];
    *kind = node->kind;
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return name;
    const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                       : info_text[node->target];
    u64 size = string_length(node->label);
    if (!text[0] || size >= string_length(text) || size >= 64U) return name;
    name = kes_keep(node->label, (u32)size);
    *value = text + size;
    while (**value == ' ') (*value)++;
    return name;
}

/* The bright frame around the chosen block. */
static void kes_chosen(int x, int y, int w, int h) {
    kes_box(x - 3, y - 3, w + 6, h + 6, KES_LIT_HALO);
    kes_box(x - 1, y - 1, w + 2, h + 2, KES_BACK);
    kes_box(x, y, w, h, KES_LIT);
    for (int side = 0; side < 4; side++) {
        int cx = side & 1 ? x + w + 3 : x - 6, cy = side & 2 ? y + h + 3 : y - 6;
        kes_box(side & 1 ? cx - 9 : cx, cy, 12, 3, KES_CORNER);
        kes_box(cx, side & 2 ? cy - 9 : cy, 3, 12, KES_CORNER);
    }
}

static void kes_row(u32 index, int y, int x, int w) {
    u32 item = item_on_row(index), kind;
    const char *value, *name = kes_split(item, &value, &kind);
    int lit = index == selection, end = x + w - 8;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 ink = lit ? KES_LIT_INK : muted ? KES_FAINT : KES_INK;
    u32 soft = lit ? KES_LIT_INK : muted ? KES_FAINT : KES_SOFT;
    if (!name) return;
    if (lit) kes_chosen(x, y + 3, w, KES_ROW_H - 6);
    else kes_box(x, y + KES_ROW_H - 1, w, 1, KES_HALO);
    y += 10;
    if (index < 999U) kes_word(KES_S, x + 8, y + 2, kes_number(index + 1U, ""), soft);
    if (value) {
        if (lit && kind == MENU_KIND_SETTING) {
            end -= kes_advance[KES_M];
            kes_word(KES_M, end, y, ">", ink);
        }
        kes_right(KES_M, end, y, value, ink);
        end -= kes_width(KES_M, value);
        if (lit && kind == MENU_KIND_SETTING) {
            end -= kes_advance[KES_M];
            kes_word(KES_M, end, y, "<", ink);
        }
        end -= 10;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        end -= kes_advance[KES_M];
        kes_word(KES_M, end, y, "*", ink);
        end -= 4;
    }
    (void)kes_line(KES_M, x + 42, y, name, end - x - 42, ink);
}

/* Home: a block for each root, three across. */
static void kes_home(void) {
    u32 count = current_count(), rows = (count + 2U) / 3U;
    const int across = 470, gap = 9;
    int w = (across - 2 * gap) / 3;
    if (!rows) return;
    if (rows > 3U) rows = 3U;
    int h = (KES_PAGE_H - (int)(rows - 1U) * gap) / (int)rows;
    for (u32 i = 0U; i < count && i < 9U; i++) {
        u32 item = item_on_row(i), kind;
        const char *value, *name = kes_split(item, &value, &kind);
        int x = KES_LEFT + (int)(i % 3U) * (w + gap), y = KES_PAGE_Y + (int)(i / 3U) * (h + gap);
        int lit = i == selection, muted = row_is_muted(i);
        u32 ink = lit ? KES_LIT_INK : muted ? KES_FAINT : KES_INK;
        if (!name) continue;
        kes_frame_op(x, y, w, h, 1);
        if (lit) look_chosen(y, y + h);
        if (lit) kes_chosen(x + 4, y + 4, w - 8, h - 8);
        kes_word(KES_S, x + 12, y + 12, kes_number(i + 1U, ""), lit ? KES_LIT_INK : KES_SOFT);
        u32 size = KES_L;
        while (size > KES_S && kes_width(size, name) > w - 16) size--;
        kes_word(size, x + (w - kes_width(size, name)) / 2, y + (h - kes_cap[size]) / 2 + 2, name,
                 ink);
        kes_box(x + 12, y + h - 14, w - 24, 2, lit ? KES_LIT_INK : KES_HALO);
    }

    int x = KES_LEFT + across + 8, side = KES_RIGHT - x, y = KES_PAGE_Y;
    kes_block(x, y, side, KES_PAGE_H, "LIBRARY", 1);
    static const char *const names[] = {"GAMES", "SYSTEMS", "MEDIA"};
    u32 numbers[3] = {catalog.entry_count, list_count(MENU_LIST_SYSTEMS), catalog.media_entry_count};
    for (u32 i = 0U; i < 3U; i++) {
        int top = y + 36 + (int)i * 66;
        kes_word(KES_S, x + 14, top, names[i], KES_SOFT);
        kes_word(KES_XL, x + 14, top + 16, kes_number(numbers[i], ""), KES_INK);
        kes_box(x + 14, top + 58, side - 28, 1, KES_HALO);
    }
    kes_word(KES_L, x + 14, y + KES_PAGE_H - 36, LOOK_SAYS("KESTREL"), KES_INK);
}

/* The list in its block, and beside it what is known about the chosen row. */
static void kes_list(void) {
    int picture = kes_picture_width();
    int side = picture > KES_SIDE_W - 16 ? picture + 16 : KES_SIDE_W;
    int w = KES_RIGHT - KES_LEFT - side - 8;
    u32 count = current_count(), first = viewport_first(view, selection);
    const char *title = view == VIEW_MENU ? menu_node[menu_page].label : current_sidebar_label();
    char path[64];
    u32 length = current_breadcrumb(path, sizeof(path));

    kes_frame_op(KES_LEFT, KES_PAGE_Y, w, KES_PAGE_H, 1);
    kes_box(KES_LEFT + 8, KES_PAGE_Y + 26, w - 16, 1, KES_LINE);
    int deep = 0;
    for (u32 i = 0U; i < length; i++)
        if (path[i] == '/') deep = 1;
    (void)kes_line(KES_S, KES_LEFT + 12, KES_PAGE_Y + 9, deep ? kes_keep(path, length) : title,
                   w - 120, KES_INK);
    if (count)
        kes_right(KES_S, KES_LEFT + w - 12, KES_PAGE_Y + 9, kes_pair(selection + 1U, "/", count),
                  KES_SOFT);
    else if (view != VIEW_MENU)
        kes_word(KES_M, KES_LEFT + 40, KES_ROW_Y + 24, menu_word[WORD_LOADING], KES_INK);
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        kes_row(first + i, KES_ROW_Y + (int)i * KES_ROW_H, KES_LEFT + 10, w - 20);

    int x = KES_RIGHT - side, y = KES_PAGE_Y;
    kes_block(x, y, side, KES_PAGE_H, picture ? "PICTURE" : "SELECTED", 1);
    u32 item = count ? item_on_row(selection) : 0U, kind = 0U;
    const char *value = 0, *name = count ? kes_split(item, &value, &kind) : 0;
    const char *note = selected_note();
    struct game_facts facts;
    int told = view != VIEW_ADD && look_facts(&facts);
    if (told) raise_facts(&facts);
    if (picture && told) {
        /* The list names the game; under the picture are its readouts. */
        char first[32];
        const char *line[3] = {join_facts(first, sizeof(first), facts.year, "  ", facts.players),
                               facts.genre, facts.maker};
        int under = y + 30 + (int)picture_height + 12;
        kes_box(x + 10, under - 6, side - 20, 1, KES_LINE);
        for (u32 i = 0U; i < 3U; i++) {
            if (!line[i][0] || under + 16 > y + KES_PAGE_H) continue;
            (void)kes_line(KES_S, x + 10, under, kes_keep(line[i], (u32)string_length(line[i])),
                           side - 20, i ? KES_SOFT : KES_INK);
            under += 19;
        }
    } else if (picture) {
        int under = y + 30 + (int)picture_height + 10;
        if (name && under + 40 < y + KES_PAGE_H)
            kes_wrap(KES_S, x + 10, under, name, side - 20,
                     (u32)((y + KES_PAGE_H - under - 6) / 20), KES_INK);
    } else {
        /* A game has nothing under its name: it may run further. */
        if (name)
            kes_wrap(KES_M, x + 12, y + 34, name, side - 24, told ? 3U : value || note ? 4U : 9U,
                     KES_INK);
        if (told) {
            /* One readout for each thing that is known. */
            static const char *const titles[4] = {"YEAR", "PLAYERS", "TYPE", "MAKER"};
            char count_of[4] = {facts.players[0], 0, 0, 0};
            if (facts.players[1] >= '0' && facts.players[1] <= '9') count_of[1] = facts.players[1];
            const char *fact[4] = {facts.year, count_of, facts.genre, facts.maker};
            int top = y + 108;
            for (u32 i = 0U; i < 4U; i++) {
                if (!fact[i][0]) continue;
                const char *kept = kes_keep(fact[i], (u32)string_length(fact[i]));
                kes_box(x + 12, top, side - 24, 1, KES_HALO);
                kes_word(KES_S, x + 12, top + 8, titles[i], KES_SOFT);
                if (i < 2U) kes_word(KES_L, x + 12, top + 26, kept, KES_INK);
                else (void)kes_line(KES_S, x + 12, top + 28, kept, side - 24, KES_INK);
                top += 54;
            }
        }
        if (value) kes_wrap(KES_M, x + 12, y + 140, value, side - 24, 2U, KES_LIT);
        if (note) kes_wrap(KES_S, x + 12, y + 190, note, side - 24, 3U, KES_SOFT);
        if (count > MENU_PAGE_ROWS) {
            kes_word(KES_S, x + 12, y + 270, menu_word[WORD_PAGE], KES_SOFT);
            kes_word(KES_XL, x + 12, y + 286,
                     kes_pair(first / MENU_PAGE_ROWS + 1U, "/",
                              (count + MENU_PAGE_ROWS - 1U) / MENU_PAGE_ROWS), KES_INK);
        }
    }
}

/* What was typed, four finds and the keys. */
static void kes_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    int w = KES_RIGHT - KES_LEFT;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    kes_frame_op(KES_LEFT, KES_PAGE_Y, w, KES_PAGE_H, 1);
    kes_word(KES_S, KES_LEFT + 12, KES_PAGE_Y + 12, menu_node[view_node()].label, KES_SOFT);
    kes_word(KES_L, KES_LEFT + 110, KES_PAGE_Y + 9, kes_keep(text, length), KES_INK);
    if (search_length && search_count)
        kes_right(KES_M, KES_RIGHT - 14, KES_PAGE_Y + 11, kes_number(search_count, ""), KES_SOFT);
    kes_box(KES_LEFT + 8, KES_PAGE_Y + 36, w - 16, 1, KES_LINE);
    if (!search_count)
        kes_word(KES_M, KES_LEFT + 52, KES_PAGE_Y + 56,
                 menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT], KES_SOFT);
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        kes_row(first + i, KES_PAGE_Y + 38 + (int)i * KES_ROW_H, KES_LEFT + 10, w - 20);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = KES_LEFT + 25 + (int)search_key_column(key) * 65;
        int y = KES_PAGE_Y + 182 + (int)search_key_row(key) * 40;
        int across = wide ? 119 : 54;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE]
                                : kes_keep(letter, 1U);
        if (lit) kes_chosen(x + 2, y + 2, across - 4, 30);
        else kes_frame_op(x, y, across, 34, 0);
        kes_word(KES_M, x + (across - kes_width(KES_M, word)) / 2, y + 9, word,
                 lit ? KES_LIT_INK : KES_INK);
    }
}

/* A game's or a system's emulator and power. */
static void kes_choices(void) {
    const char *note = choices_note(), *name = item_name(choices.item);
    int w = KES_RIGHT - KES_LEFT;
    kes_frame_op(KES_LEFT, KES_PAGE_Y, w, KES_PAGE_H, 1);
    kes_word(KES_S, KES_LEFT + 14, KES_PAGE_Y + 12, menu_node[view_node()].label, KES_SOFT);
    if (name) (void)kes_line(KES_L, KES_LEFT + 14, KES_PAGE_Y + 32, name, w - 28, KES_INK);
    for (u32 row = 0U; row < CHOICES_ROWS; row++) {
        int y = KES_PAGE_Y + 76 + (int)row * 104, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 ink = lit ? KES_LIT_INK : fixed ? KES_FAINT : KES_INK;
        kes_block(KES_LEFT + 14, y, w - 28, 84, menu_word[row ? WORD_POWER : WORD_EMULATOR], 1);
        if (lit) kes_chosen(KES_LEFT + 26, y + 30, w - 52, 42);
        (void)kes_line(KES_L, KES_LEFT + 62, y + 40,
                       row ? choices_power_text() : choices_core_text(), w - 124, ink);
        if (!fixed) {
            kes_word(KES_L, KES_LEFT + 36, y + 40, "<", ink);
            kes_word(KES_L, KES_RIGHT - 52, y + 40, ">", ink);
        }
    }
    if (note) kes_wrap(KES_S, KES_LEFT + 14, KES_PAGE_Y + 298, note, w - 28, 2U, KES_SOFT);
}

/* The next button and what it does. Returns where the one after it goes. */
static int kes_hint(int x, const char *button, const char *word) {
    int y = KES_FOOT_Y + 5;
    if (x + 30 + kes_width(KES_S, word) > KES_RIGHT) return x;
    kes_box(x, y - 2, 18, 17, bird_key_fill(button, KES_LINE));
    kes_word(KES_S, x + 5, y, bird_key_mark(button), bird_key_ink(button, KES_LIT_INK));
    bird_key_over(button, x + 9, y + 6, 16, bird_key_ink(button, KES_LIT_INK), kes_box);
    kes_word(KES_S, x + 26, y, word, KES_INK);
    return x + 26 + kes_width(KES_S, word) + 22;
}

static void kes_footer(void) {
    const char *action = selected_action();
    int x = KES_LEFT + 10;
    kes_frame_op(KES_LEFT, KES_FOOT_Y, KES_RIGHT - KES_LEFT, KES_FOOT_H, 0);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = kes_hint(x, "B", menu_word[WORD_KEEP]);
        x = kes_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (view != VIEW_MENU || menu_page)
            x = kes_hint(x, "B",
                         menu_word[view == VIEW_SEARCH && search_length &&
                                   selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (action) x = kes_hint(x, "A", action);
        if (selected_can_be_favorite())
            x = kes_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) x = kes_hint(x, "X", menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *head = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                         ? WORD_REPLACE : WORD_QUEUED];
        int room = KES_RIGHT - 10 - x - kes_width(KES_S, head) - 10;
        kes_word(KES_S, x, KES_FOOT_Y + 5, head, KES_GOOD);
        if (room > 60)
            (void)kes_line(KES_S, x + kes_width(KES_S, head) + 10, KES_FOOT_Y + 5,
                           pending_launch_name(&pending_launch), room, KES_INK);
    } else if (view != VIEW_MENU || menu_page) {
        /* Lists show the note in their side block. */
    } else {
        const char *note = selected_note();
        if (note && KES_RIGHT - 10 - x > 60)
            (void)kes_line(KES_S, x, KES_FOOT_Y + 5, note, KES_RIGHT - 10 - x, KES_GOOD);
    }
}

static void kes_compose(void) {
    kes_op_count = 0U;
    kes_pool_used = 0U;
    kes_readouts();
    if (view == VIEW_MENU && !menu_page) kes_home();
    else if (view == VIEW_SEARCH) kes_search();
    else if (view == VIEW_CHOICES) kes_choices();
    else kes_list();
    kes_footer();
}

static void kes_claim(void) {
    for (u32 strip = 0U; strip < KES_STRIPS; strip++)
        for (u32 piece = 0U; piece < KES_PIECES; piece++) kes_shown[strip][piece] = 0U;
    kes_picture_shown = 0U;
}

/* The screen again, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    u32 id;
    if (!look_screen()) return 0;
    kes_read_card();
    /* A new page draws its frames. Anything that changes on it meanwhile, a
     * press above all, shows them whole at once. */
    id = view | menu_page << 4 |
         (view == VIEW_GAMES ? active_system : view == VIEW_MEDIA_ENTRIES ? active_media_category
          : view == VIEW_MENU || view == VIEW_CHOICES ? 0U : media_section) << 12;
    if (id != kes_page_id && KES_DRAW_MS != 0U && kes_pressed && look_may_animate()) {
        kes_part = 0U;
        kes_began_ms = boot_ms();
        kes_next_ms = kes_began_ms + KES_TICK_MS;
    } else {
        kes_part = 256U;
    }
    kes_page_id = id;
    kes_compose();
    kes_flush();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* The whole frame follows at once when the buttons work, so there is nothing to
 * draw here then. Before that, the name in its frame. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    kes_claim();
    kes_op_count = 0U;
    kes_pool_used = 0U;
    kes_frame_op(KES_LEFT, KES_PAGE_Y, KES_RIGHT - KES_LEFT, KES_PAGE_H, 0);
    kes_word(KES_XL, 255, 250, LOOK_SAYS("KESTREL"), KES_INK);
    kes_flush();
    pending_render_invalid = 0U;
    return 1;
}

/* Home's blocks stand three across: the D-pad moves between them. Elsewhere it
 * means what it does in the plain menu. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count();
    if (view != VIEW_MENU || menu_page || !look_screen() || !count) return 0;
    *direction = 0;
    *steps = 0U;
    if (code == BTN_DPAD_LEFT) {
        *direction = -1;
        *steps = selection % 3U ? 1U : 0U;
    } else if (code == BTN_DPAD_RIGHT) {
        *direction = 1;
        *steps = selection % 3U < 2U && selection + 1U < count ? 1U : 0U;
    } else if (code == BTN_DPAD_UP) {
        *direction = -1;
        *steps = selection >= 3U ? 3U : 0U;
    } else if (code == BTN_DPAD_DOWN) {
        /* From above a short last row, to its end. */
        *direction = 1;
        *steps = selection + 3U < count ? 3U
                 : selection / 3U < (count - 1U) / 3U ? count - 1U - selection : 0U;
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

static void look_input(void) { kes_pressed = 1U; }

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (kes_part >= 256U) return timeout_ms;
    wait = kes_next_ms > now ? kes_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* The next piece of the frames' lines, drawn onto the screen: the pens only add
 * points, so nothing else is written again. */
static void look_service(void) {
    u64 now = boot_ms();
    u32 part, from = kes_part;
    (void)look_hold_over(now); /* only later pages draw in: nothing to redraw */
    if (kes_part >= 256U || now < kes_next_ms) return;
    part = (u32)((now - kes_began_ms) * 256U / (KES_DRAW_MS ? KES_DRAW_MS : 1U));
    kes_part = part < 256U ? part : 256U;
    kes_next_ms = now + KES_TICK_MS;
    struct kes_surface screen = {(volatile u32 *)fb, 0, KES_H, 0, KES_W};
    for (u32 i = 0U; i < kes_op_count; i++)
        if (kes_op[i].kind == KES_FRAME && kes_op[i].size)
            kes_outline(&screen, &kes_op[i], from, kes_part);
    framebuffer_barrier();
    kes_sum();
    for (u32 strip = 0U; strip < KES_STRIPS; strip++)
        for (u32 piece = 0U; piece < KES_PIECES; piece++)
            kes_shown[strip][piece] = kes_sums[strip][piece] | 1U;
}

/* For counting a whole screen's cost (tools/look/film.c). */
static void kes_redraw(void) {
    kes_claim();
    kes_part = 256U;
    kes_compose();
    kes_flush();
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    const struct { int x, y, w, h; } at = {120, 60, 480, 360};
    u32 ops = kes_op_count;
#define KQ_BOX(x, y, w, h, ink) \
    (*kes_new() = (struct kes_op){0, ink, (short)(x), (short)(y), (short)(w), (short)(h), 0, KES_BOX, 0})
#define KQ_WORDS(s, x, y, text, ink) \
    (void)kes_put(s, x, y, text, (u32)string_length(text), ink)
    KQ_BOX(at.x, at.y, at.w, at.h, KES_BACK);
    /* a frame with brighter corners */
    KQ_BOX(at.x, at.y, at.w, 2, KES_LINE);
    KQ_BOX(at.x, at.y + at.h - 2, at.w, 2, KES_LINE);
    KQ_BOX(at.x, at.y, 2, at.h, KES_LINE);
    KQ_BOX(at.x + at.w - 2, at.y, 2, at.h, KES_LINE);
    for (int side = 0; side < 4; side++) {
        int x = side & 1 ? at.x + at.w - 22 : at.x, y = side & 2 ? at.y + at.h - 6 : at.y;
        KQ_BOX(x, y, 22, 6, KES_CORNER);
        KQ_BOX(side & 1 ? x + 16 : x, side & 2 ? y - 16 : y, 6, 22, KES_CORNER);
    }
    KQ_WORDS(KES_L, at.x + 24, at.y + 20, v->title, KES_INK);
    if (v->battery[0]) KQ_WORDS(KES_M, at.x + at.w - 24 - kes_width(KES_M, v->battery), at.y + 24, v->battery, KES_SOFT);
    for (int i = 0; i < v->count; i++) {
        int pitch = v->count > 5 ? 44 : 50, y = at.y + 62 + i * pitch, lit = i == v->at;
        u32 ink = lit ? KES_BACK : KES_INK;
        if (lit) KQ_BOX(at.x + 20, y, at.w - 40, pitch - 4, KES_LIT);
        else KQ_BOX(at.x + 20, y + pitch - 7, at.w - 40, 1, KES_FAINT);
        KQ_WORDS(KES_L, at.x + 36, y + 11, v->label[i], ink);
        if (i == v->light) {
            int end = at.x + at.w - 54, x = end - kes_width(KES_L, v->value);
            KQ_WORDS(KES_L, x, y + 11, v->value, ink);
            KQ_WORDS(KES_L, x - 24, y + 11, "<", ink);
            KQ_WORDS(KES_L, end + 10, y + 11, ">", ink);
        }
    }
    KQ_WORDS(KES_M, at.x + 24, at.y + at.h - 32, "A", KES_LIT);
    KQ_WORDS(KES_M, at.x + 48, at.y + at.h - 32, v->open, KES_SOFT);
    KQ_WORDS(KES_M, at.x + 170, at.y + at.h - 32, "B", KES_LIT);
    KQ_WORDS(KES_M, at.x + 194, at.y + at.h - 32, v->back, KES_SOFT);
#undef KQ_WORDS
#undef KQ_BOX
    for (int top = 0; top < KES_H; top += KES_STRIP) {
        if (top + KES_STRIP <= at.y || top >= at.y + at.h) continue;
        for (int left = 0; left < KES_W; left += KES_PIECE) {
            if (left + KES_PIECE <= at.x || left >= at.x + at.w) continue;
            kes_piece_draw((u32)top, left);
            /* at once: a later piece's letters reach beside it */
            for (int y = top; y < top + KES_STRIP; y++) {
                if (y < at.y || y >= at.y + at.h) continue;
                volatile u32 *to = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
                for (int x = left; x < left + KES_PIECE; x++)
                    if (x >= at.x && x < at.x + at.w) to[x] = kes_strip[(y - top) * KES_W + x];
            }
        }
    }
    kes_op_count = ops;
    return (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h};
}
