/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Weaver: the menu as a technical drawing of the handheld it runs on
 * (apps/weaver/README.md). Home is the open clamshell, and each of the nine
 * roots is a balloon with a leader line to a part of it. Inside a root the rows
 * are a parts list, the chosen one is drawn large in a detail circle, and a
 * dimension line measures how far down the list you are. A opens a circle out
 * of the chosen part onto the next sheet; B draws it in again. Nothing wakes at
 * rest.
 *
 * A sheet is drawn once, out of sight. A frame of the circle copies whole spans
 * of the old and the new one. Only screen lines that differ from the last frame
 * are written. Built only as a look; part of bird-launcher.c. All drawing is our
 * own; the letters and icons are xmbird's generated tables. */

#define INK_PAPER 0x163a66U      /* the blue of the print */
#define INK_TEXT 0xe6f0faU
#define INK_SOFT 0x8fb0d4U
#define INK_BACK 0x102c50U
#include "../fantail/draw.h"

#ifndef WOPEN_MS
#define WOPEN_MS 170U       /* 0: every press cuts */
#endif
#define WFRAME_MS 16U
#define WGRID 0x1d4675U
#define WLINE 0xcfe0f3U
#define WDIM 0x6f95c2U
#define WRED 0xffc14dU      /* the draughtsman's markup: what is chosen */
#define WROW 34
#define WROWS 9
#define WTOP 72
#define WLIST 446           /* the right edge of the parts list */

static u32 wv_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 wv_next[INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 wv_old[INK_SW * INK_FOOT] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];
} wv_scratch;

static struct {
    int shown, flip;
    u32 view, page, place, level;
    int way;                    /* 1 the new sheet opens, -1 the old one closes */
    int cx, cy, px, py;         /* the circle's middle; where the chosen part is now */
    u64 started, next, foot;
} wv_at;

/* ---- drafting ---- */

/* The ordinary glyphs are drawn at their native mask size. The generic
 * sampler's bilinear coordinates reduce to the exact source pixel. */
static int wv_text(const struct ink_font *font, int x, int y, const char *text, u32 tone, int limit) {
    if (limit <= 0) return x;
    if (ink_coded(text)) return ink_text(font, x, y, text, tone, limit);
    text = look_said(text);
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x, cut = ink_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = ink_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        int left = pen + g->left, y0 = top + g->top;
        int from = left < 0 ? -left : 0;
        int to = left + g->width > ink_w ? ink_w - left : g->width;
        int first = y0 < ink_top ? ink_top - y0 : 0;
        int last = y0 + g->height > ink_end ? ink_end - y0 : g->height;
        for (int row = first; row < last; row++) {
            u32 *out = ink_to + (y0 + row) * ink_w;
            const u8 *in = font->bits + g->at + row * g->width;
            for (int col = from; col < to; col++)
                if (in[col]) out[left+col] = ink_mix(out[left+col], tone, in[col]);
        }
        pen += g->advance;
    }
    if (cut) pen = wv_text(font, pen, y, "...", tone, limit);
    return pen;
}

/* A thin diagonal leader occupies a short band on a row. Bound
 * conservatively by the vertical radius projected onto the line plus
 * the horizontal radius, then use the original round-ended distance
 * and antialiasing for every remaining pixel. */
static void wv_segment(float ax, float ay, float bx, float by, float r, u32 tone) {
    float dx = bx - ax, dy = by - ay;
    if (dy == 0.0f || dx == 0.0f) {
        ink_segment(ax, ay, bx, by, r, tone);
        return;
    }
    float len = dx * dx + dy * dy, inv = 1.0f / len;
    float slope = dx / dy;
    float reach = (r + 0.5f) * (1.0f + (slope < 0.0f ? -slope : slope)) + 2.0f;
    int x0 = (int)((ax < bx ? ax : bx) - r - 1.0f), x1 = (int)((ax > bx ? ax : bx) + r + 2.0f);
    int y0 = (int)((ay < by ? ay : by) - r - 1.0f), y1 = (int)((ay > by ? ay : by) + r + 2.0f);
    float in = r > 0.5f ? (r - 0.5f) * (r - 0.5f) : 0.0f, out = (r + 0.5f) * (r + 0.5f);
    if (x0 < 0) x0 = 0;
    if (y0 < ink_top) y0 = ink_top;
    if (x1 > ink_w) x1 = ink_w;
    if (y1 > ink_end) y1 = ink_end;
    for (int y = y0; y < y1; y++) {
        u32 *row = ink_to + y * ink_w;
        float py = (float)y + 0.5f - ay;
        float middle = ax + py * slope;
        int first = (int)(middle - reach) - 1, last = (int)(middle + reach) + 2;
        if (first < x0) first = x0;
        if (last > x1) last = x1;
        for (int x = first; x < last; x++) {
            float px = (float)x + 0.5f - ax;
            float t = (px * dx + py * dy) * inv;
            float ex, ey, d;
            t = t < 0.0f ? 0.0f : t > 1.0f ? 1.0f : t;
            ex = px - t * dx, ey = py - t * dy;
            d = ex * ex + ey * ey;
            if (d >= out) continue;
            if (d <= in) row[x] = tone;
            else row[x] = ink_mix(row[x], tone, (u32)((r + 0.5f - ink_sqrt(d)) * 256.0f));
        }
    }
}

static void wv_line(int x0, int y0, int x1, int y1, u32 tone, int thick) {
    if (y0 == y1)
        ink_fill(x0 < x1 ? x0 : x1, y0, (x0 < x1 ? x1 : x0) + 1, y0 + thick, tone, 256U);
    else if (x0 == x1)
        ink_fill(x0, y0 < y1 ? y0 : y1, x0 + thick, (y0 < y1 ? y1 : y0) + 1, tone, 256U);
    else
        wv_segment((float)x0, (float)y0, (float)x1, (float)y1, (float)thick * 0.5f + 0.2f, tone);
}

/* A rectangle's outline with cut corners of r. */
static void wv_frame(int x0, int y0, int x1, int y1, int r, u32 tone, int thick) {
    wv_line(x0 + r, y0, x1 - r, y0, tone, thick);
    wv_line(x0 + r, y1, x1 - r, y1, tone, thick);
    wv_line(x0, y0 + r, x0, y1 - r, tone, thick);
    wv_line(x1, y0 + r, x1, y1 - r, tone, thick);
    if (!r) return;
    wv_line(x0, y0 + r, x0 + r, y0, tone, thick);
    wv_line(x1 - r, y0, x1, y0 + r, tone, thick);
    wv_line(x0, y1 - r, x0 + r, y1, tone, thick);
    wv_line(x1 - r, y1, x1, y1 - r, tone, thick);
}

/* A circle's line, r to the middle of it. Only the pixels on the line are
 * visited: two short spans a screen line. */
static void wv_ring(int cx, int cy, int r, int thick, u32 tone) {
    float in = (float)r - (float)thick * 0.5f, out = (float)r + (float)thick * 0.5f;
    float far = out + 1.0f, near = in - 1.0f;
    int top = cy - r - thick - 2, bottom = cy + r + thick + 2;
    if (top < ink_top) top = ink_top;
    if (bottom > ink_end) bottom = ink_end;
    for (int y = top; y < bottom; y++) {
        float dy = (float)(y - cy), h = far * far - dy * dy, j;
        if (h <= 0.0f) continue;
        h = ink_sqrt(h);
        j = near > 0.0f ? near * near - dy * dy : 0.0f;
        j = j > 0.0f ? ink_sqrt(j) : 0.0f;
        int a = (int)j, b = (int)h + 1;
        for (int side = 0; side < 2; side++)
            for (int k = a; k <= b; k++) {
                int x = side ? cx + k : cx - k;
                float dx = (float)(x - cx), d, c;
                if (x < 0 || x >= ink_w || (side && !k)) continue;
                d = ink_sqrt(dx * dx + dy * dy);
                c = d < in ? d - in + 1.0f : d > out ? out + 1.0f - d : 1.0f;
                if (c <= 0.0f) continue;
                ink_to[y * ink_w + x] = c >= 1.0f ? tone
                                        : ink_mix(ink_to[y * ink_w + x], tone, (u32)(c * 256.0f));
            }
    }
}

/* The paper: a faint grid, the border and its zone marks. */
static void wv_paper(void) {
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
    for (int x = 24; x < INK_SW; x += 24) ink_fill(x, 0, x + 1, INK_FOOT, WGRID, 256U);
    for (int y = 24; y < INK_FOOT; y += 24) ink_fill(0, y, INK_SW, y + 1, WGRID, 256U);
    wv_frame(6, 6, INK_SW - 8, INK_FOOT - 6, 0, WDIM, 2);
    for (int i = 1; i < 6; i++) wv_line(i * 120, 0, i * 120, 6, WDIM, 2);
    for (int i = 1; i < 4; i++) {
        wv_line(0, i * 110, 6, i * 110, WDIM, 2);
        wv_line(INK_SW - 7, i * 110, INK_SW - 1, i * 110, WDIM, 2);
    }
}

static void wv_centre(const struct ink_font *font, int cx, int y, const char *text, u32 tone,
                      int limit) {
    int width = ink_width(font, text);
    if (width > limit) width = limit;
    (void)wv_text(font, cx - width / 2, y, text, tone, limit);
}

/* The title block: the name of the sheet, the clock and the battery. */
static void wv_block(const char *name, const char *note) {
    int x0 = 468, x1 = INK_SW - 8, y0 = INK_FOOT - 90, y1 = INK_FOOT - 6;
    ink_fill(x0, y0, x1, y1, INK_PAPER, 256U);
    wv_frame(x0, y0, x1, y1, 0, WLINE, 2);
    wv_line(x0, y0 + 40, x1, y0 + 40, WLINE, 1);
    wv_line(x0, y0 + 62, x1, y0 + 62, WLINE, 1);
    (void)wv_text(ink_width(&ink_big, name) > x1 - x0 - 16 ? &ink_mid : &ink_big, x0 + 8, y0 + 21,
                   name, INK_TEXT, x1 - x0 - 16);
    (void)wv_text(&ink_small, x0 + 8, y0 + 52, note, INK_SOFT, x1 - x0 - 16);
    (void)ink_status(x1 - 8, y0 + 74, INK_TEXT);
}

/* The parts the leaders end on, from the top down on each side. */
static const struct { short x, y; } wv_part[2][5] = {
    {{282, 106}, {244, 222}, {262, 298}, {300, 364}, {344, 372}},
    {{438, 106}, {476, 222}, {456, 298}, {420, 364}, {380, 372}},
};

/* The balloons stand in two columns, the fuller one on the left. */
static u32 wv_count(void) { return menu_row_count > 10U ? 10U : menu_row_count; }
static u32 wv_left(u32 count) { return (count + 1U) / 2U; }

/* The handheld, open: the lid with its screen above the hinge, the pad, the
 * sticks and the buttons below. */
static void wv_handheld(void) {
    /* lid */
    wv_frame(224, 66, 496, 236, 14, WLINE, 2);
    wv_frame(266, 84, 454, 214, 0, WLINE, 2);
    wv_line(266, 214, 454, 84, WGRID, 1);
    wv_line(266, 84, 454, 214, WGRID, 1);
    for (int i = 0; i < 4; i++) wv_line(234 + i * 6, 206, 234 + i * 6, 226, WLINE, 2);
    for (int i = 0; i < 4; i++) wv_line(468 + i * 6, 206, 468 + i * 6, 226, WLINE, 2);
    /* hinge */
    wv_frame(246, 236, 316, 250, 0, WDIM, 2);
    wv_frame(404, 236, 474, 250, 0, WDIM, 2);
    wv_line(316, 243, 404, 243, WDIM, 1);
    /* base */
    wv_frame(224, 250, 496, 398, 16, WLINE, 2);
    /* d-pad */
    wv_frame(254, 274, 270, 322, 0, WLINE, 2);
    wv_frame(238, 290, 286, 306, 0, WLINE, 2);
    ink_fill(255, 291, 270, 306, INK_PAPER, 256U);
    wv_ring(456, 278, 9, 2, WLINE);
    wv_ring(456, 318, 9, 2, WLINE);
    wv_ring(436, 298, 9, 2, WLINE);
    wv_ring(476, 298, 9, 2, WLINE);
    /* sticks */
    wv_ring(300, 364, 20, 2, WLINE);
    wv_ring(300, 364, 10, 1, WDIM);
    wv_ring(420, 364, 20, 2, WLINE);
    wv_ring(420, 364, 10, 1, WDIM);
    /* select, start */
    wv_frame(334, 368, 354, 376, 3, WLINE, 2);
    wv_frame(370, 368, 390, 376, 3, WLINE, 2);
    /* a centre line, as a draughtsman marks what is the same on both sides */
    for (int y = 52; y < 412; y += 14) {
        wv_line(360, y, 360, y + 7, WDIM, 1);
        wv_line(360, y + 10, 360, y + 11, WDIM, 1);
    }
    /* the width, measured */
    wv_line(224, 402, 224, 424, WDIM, 1);
    wv_line(496, 402, 496, 424, WDIM, 1);
    wv_line(224, 416, 496, 416, WDIM, 1);
    wv_line(224, 416, 234, 412, WDIM, 1);
    wv_line(224, 416, 234, 420, WDIM, 1);
    wv_line(496, 416, 486, 412, WDIM, 1);
    wv_line(496, 416, 486, 420, WDIM, 1);
    ink_fill(318, 408, 402, 424, INK_PAPER, 256U);
    wv_centre(&ink_small, 360, 416, "FIG. 1", INK_SOFT, 120);
}

static void wv_home(void) {
    u32 count = view == VIEW_MENU && !menu_page ? menu_row_count : 0U;
    char words[64];
    if (count > 10U) count = 10U;
    wv_handheld();
    (void)wv_text(&ink_big, 18, 30, ink_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24), INK_TEXT, 200);
    (void)wv_text(&ink_small, 130, 32, "GENERAL ARRANGEMENT", INK_SOFT, 260);
    (void)ink_status(INK_SW - 18, 30, INK_TEXT);
    for (u32 i = 0U; i < count; i++) {
        int left = i < wv_left(count), lit = i == selection;
        u32 k = left ? i : i - wv_left(count);
        u32 in_column = left ? wv_left(count) : count - wv_left(count);
        /* Spread over the parts, so that no two leaders cross. */
        u32 part = in_column > 1U ? (k * 4U + (in_column - 1U) / 2U) / (in_column - 1U) : 2U;
        int x = left ? 18 : 548, y = 58 + (int)k * 68, end = left ? x + 156 : x;
        int tx = wv_part[!left][part].x, ty = wv_part[!left][part].y;
        u32 node = menu_row[i];
        u32 tone = lit ? WRED : row_is_muted(i) ? WDIM : WLINE;
        int elbow = left ? end + 16 : end - 16;
        wv_line(end, y + 18, elbow, y + 18, tone, lit ? 3 : 1);
        wv_line(elbow, y + 18, tx, ty, tone, lit ? 3 : 1);
        ink_disc((float)tx, (float)ty, lit ? 6.0f : 3.0f, tone);
        ink_fill(x, y, x + 156, y + 36, lit ? WRED : INK_PAPER, 256U);
        wv_frame(x, y, x + 156, y + 36, 0, tone, 2);
        words[append_number(words, 0U, i + 1U)] = 0;
        (void)wv_text(&ink_mid, x + 9, y + 18, words, lit ? INK_PAPER : INK_SOFT, 20);
        wv_line(x + 28, y, x + 28, y + 35, tone, 1);
        (void)wv_text(&ink_mid, x + 36, y + 18, menu_node[node].label,
                       lit ? INK_PAPER : tone, 116);
        if (lit) {
            wv_ring(tx, ty, 16, 2, WRED);
            wv_at.px = tx, wv_at.py = ty;
        }
    }
    /* What the chosen part holds, under the right column, as far as it fits. */
    if (selection < count) {
        u32 node = menu_row[selection], muted = 0U, n = 0U;
        const struct menu_node *at = &menu_node[node];
        u8 behind[MENU_ROWS_MAX];
        int y = 58 + (int)(count - wv_left(count)) * 68 + 14;
        if (at->kind == MENU_KIND_PAGE) n = menu_page_rows(node, behind, &muted);
        else if (at->kind == MENU_KIND_LIST && list_known(at->target)) n = list_count(at->target);
        if (y > INK_FOOT - 30) return;
        (void)wv_text(&ink_small, 548, y, at->label, WRED, 160);
        if (at->kind == MENU_KIND_PAGE) {
            for (u32 j = 0U; j < n && y + 20 < INK_FOOT - 14; j++) {
                y += 20;
                (void)wv_text(&ink_small, 548, y, menu_node[behind[j]].label, INK_SOFT, 160);
            }
        } else if (n && y + 56 < INK_FOOT - 14) {
            u32 length = append_number(words, 0U, n);
            words[length] = 0;
            (void)wv_text(&ink_big, 548, y + 30, words, INK_TEXT, 160);
            (void)wv_text(&ink_small, 548, y + 56, "ON THIS SHEET", INK_SOFT, 160);
        }
    }
}

/* The detail circle: what the chosen row is. */
static void wv_detail(u32 item) {
    int cx = 586, cy = 188, r = 112;
    char words[96];
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) {
        int high = 170, wide = (int)picture_width * high / (int)picture_height;
        if (wide > 200) wide = 200, high = (int)picture_height * wide / (int)picture_width;
        int px = cx - wide / 2, py = cy - high / 2;
        art_draw(wv_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
        u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
        for (int y = 0; y < high; y++) {
            const u32 *row = wv_scratch.art + (((u32)y * sy) >> 16) * picture_width;
            u32 *out = ink_to + (py + y) * ink_w + px;
            for (int x = 0; x < wide; x++) out[x] = row[((u32)x * sx) >> 16];
        }
        /* its sizes, marked as on any part */
        wv_frame(px - 5, py - 5, px + wide + 4, py + high + 4, 0, WRED, 1);
        wv_line(px - 5, py - 16, px + wide + 4, py - 16, WDIM, 1);
        wv_line(px - 5, py - 21, px - 5, py - 9, WDIM, 1);
        wv_line(px + wide + 4, py - 21, px + wide + 4, py - 9, WDIM, 1);
    } else {
        u32 count = 0U, muted = 0U;
        const struct menu_node *node = 0;
        u8 behind[MENU_ROWS_MAX];
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
        wv_ring(cx, cy, r, 2, WLINE);
        wv_line(cx - r - 10, cy, cx - r + 14, cy, WDIM, 1);
        wv_line(cx + r - 14, cy, cx + r + 10, cy, WDIM, 1);
        wv_line(cx, cy - r - 10, cx, cy - r + 14, WDIM, 1);
        wv_line(cx, cy + r - 14, cx, cy + r + 10, WDIM, 1);
        if (node && node->kind == MENU_KIND_PAGE)
            count = menu_page_rows(item & ITEM_INDEX, behind, &muted);
        if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
            list_known(node->target))
            count = list_count(node->target);
        if (count && node->kind == MENU_KIND_PAGE) {
            for (u32 i = 0U; i < count && i < 6U; i++) {
                int y = cy - (int)(count < 6U ? count : 6U) * 12 + 12 + (int)i * 24;
                wv_centre(&ink_small, cx, y, menu_node[behind[i]].label, INK_TEXT, 170);
            }
        } else {
            ink_icon(cx, cy - (count ? 22 : 0), ink_item_icon(item), count ? 76 : 104, WLINE);
            if (count) {
                u32 length = append_number(words, 0U, count);
                words[length] = 0;
                wv_centre(&ink_big, cx, cy + 52, words, WRED, 160);
            }
        }
    }
    struct look_lines details;
    if (ink_details(&details)) {
        /* The part's specification, where the circle's name stood. */
        wv_centre(&ink_small, cx, cy + r + 16, details.who, INK_TEXT, 240);
        wv_centre(&ink_small, cx, cy + r + 36, details.what, INK_SOFT, 240);
    } else {
        wv_centre(&ink_small, cx, cy + r + 22, "DETAIL A", INK_SOFT, 160);
        wv_line(cx - 40, cy + r + 34, cx + 40, cy + r + 34, WDIM, 1);
    }
}

/* The dimension line beside the list: the window's share of the whole. */
static void wv_measure(u32 first, u32 shown, u32 count) {
    int top = WTOP + 26, bottom = WTOP + 26 + WROWS * WROW - 2, span = bottom - top;
    int a = top, b = bottom;
    if (count > shown) {
        a = top + (int)((u64)span * first / count);
        b = top + (int)((u64)span * (first + shown) / count);
        if (b - a < 16) b = a + 16;
        if (b > bottom) a -= b - bottom, b = bottom;
    }
    wv_line(20, top, 20, bottom, WGRID, 1);
    wv_line(12, a, 29, a, WRED, 2);
    wv_line(12, b, 29, b, WRED, 2);
    wv_line(20, a, 20, b, WRED, 2);
    wv_line(20, a, 16, a + 8, WRED, 2);
    wv_line(20, a, 24, a + 8, WRED, 2);
    wv_line(20, b, 16, b - 8, WRED, 2);
    wv_line(20, b, 24, b - 8, WRED, 2);
}

static void wv_list(u32 level) {
    u32 count = current_count(), first = 0U, shown = 0U;
    char words[96], number[16];
    wv_frame(36, WTOP, WLIST, WTOP + 24 + WROWS * WROW, 0, WLINE, 2);
    wv_line(36, WTOP + 24, WLIST, WTOP + 24, WLINE, 2);
    wv_line(84, WTOP, 84, WTOP + 24 + WROWS * WROW, WDIM, 1);
    (void)wv_text(&ink_small, 46, WTOP + 12, "ITEM", INK_SOFT, 40);
    (void)wv_text(&ink_small, 96, WTOP + 12, "DESCRIPTION", INK_SOFT, 200);
    if (selection >= 4U) first = selection - 4U;
    if (count > WROWS && first > count - WROWS) first = count - WROWS;
    if (count <= WROWS) first = 0U;
    for (u32 n = 0U; n < WROWS && first + n < count; n++) {
        u32 row = first + n, item = item_on_row(row), length;
        int y = WTOP + 24 + (int)n * WROW, middle = y + WROW / 2;
        int lit = row == selection, muted, star, right = WLIST - 10;
        const char *name = item_name(item), *value;
        u32 ink;
        shown++;
        wv_line(36, y + WROW, WLIST, y + WROW, WGRID, 1);
        if (!name) continue;
        muted = view == VIEW_MENU && row_is_muted(row);
        value = ink_row_value(item, &name);
        star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
        if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) name = ink_system(name, words, sizeof(words));
        else if (!(item >= ITEM_NODE && item < ITEM_SYSTEM)) name = ink_name(name, words, sizeof(words));
        if (lit) {
            look_chosen(y, y + WROW);
            ink_fill(38, y + 2, WLIST - 1, y + WROW - 1, WRED, 256U);
            wv_at.px = 240, wv_at.py = middle;
            /* The leader from the row to its detail. */
            wv_line(WLIST + 1, middle, WLIST + 14, middle, WRED, 2);
            wv_line(WLIST + 14, middle, 478, 188, WRED, 2);
            ink_disc(478.0f, 188.0f, 4.0f, WRED);
        }
        ink = lit ? INK_PAPER : muted ? WDIM : INK_TEXT;
        length = append_number(number, 0U, row + 1U);
        number[length] = 0;
        (void)wv_text(&ink_small, 74 - ink_width(&ink_small, number), middle, number,
                       lit ? INK_PAPER : INK_SOFT, 48);
        if (value) {
            char value_words[64];
            const char *text = ink_title(value, value_words, sizeof(value_words));
            int width = ink_width(&ink_mid, text);
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            if (width > 160) width = 160;
            if (chevrons) {
                (void)wv_text(&ink_mid, right - 12, middle, ">", ink, 16);
                (void)wv_text(&ink_mid, right - 30 - width, middle, "<", ink, 16);
                right -= 15;
            }
            (void)wv_text(&ink_mid, right - width, middle, text, ink, width + 4);
            right -= width + (chevrons ? 26 : 12);
        } else if (item >= ITEM_SYSTEM ||
                   (item >= ITEM_NODE && (menu_node[item & ITEM_INDEX].kind == MENU_KIND_PAGE ||
                                          menu_node[item & ITEM_INDEX].kind == MENU_KIND_LIST))) {
            /* A section mark: more sheets behind. */
            wv_line(right - 12, middle - 7, right - 4, middle, ink, 2);
            wv_line(right - 12, middle + 7, right - 4, middle, ink, 2);
            right -= 22;
        }
        {
            int end = wv_text(&ink_mid, 96, middle, name, ink, right - 96 - (star ? 24 : 0));
            if (star) ink_icon(end + 14, middle, XI_STAR, 16, lit ? INK_PAPER : WRED);
        }
    }
    wv_measure(first, shown, count);
    if (selection < count) wv_detail(item_on_row(selection));
    (void)level;
}

/* The sheet on screen, whole, into `to`. */
static void wv_compose(u32 *to) {
    u32 root, level, count = current_count();
    int sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH;
    char words[96], note[96];
    u32 length;
    ink_where(&root, &level);
    ink_into(to, INK_SW, INK_FOOT);
    wv_paper();
    wv_at.px = INK_SW / 2, wv_at.py = INK_FOOT / 2;
    if (!level) {
        wv_home();
        return;
    }
    if (sheet) {
        ink_sheet(wv_scratch.sheet, 384, WRED);
        ink_into(to, INK_SW, INK_FOOT);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(28 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = wv_scratch.sheet[y * INK_W + x];
        wv_frame((INK_SW - INK_W) / 2 - 6, 22, (INK_SW + INK_W) / 2 + 5, 418, 0, WLINE, 2);
        return;
    }
    if (level > 1U) {
        int end = wv_text(&ink_mid, 36, 40, menu_node[root].label, INK_SOFT, 180) + 10;
        end = wv_text(&ink_mid, end, 40, "/", INK_SOFT, 20) + 10;
        (void)wv_text(&ink_big, end, 38, ink_place(root, words, sizeof(words)), INK_TEXT,
                       WLIST - end);
    } else {
        (void)wv_text(&ink_big, 36, 38, ink_place(root, words, sizeof(words)), INK_TEXT, WLIST - 36);
    }
    wv_list(level);
    if (!count && view != VIEW_MENU)
        (void)wv_text(&ink_mid, 100, WTOP + 60,
                       ink_note(menu_word[WORD_LOADING], words, sizeof(words)), INK_SOFT, 300);
    length = append_number(note, 0U, count ? selection + 1U : 0U);
    note[length++] = ' ', note[length++] = 'O', note[length++] = 'F', note[length++] = ' ';
    length = append_number(note, length, count);
    note[length] = 0;
    wv_block(ink_place(root, words, sizeof(words)), note);
    {
        const char *told = selected_note();
        if (told) {
            const char *shown = ink_note(told, words, sizeof(words));
            (void)wv_text(&ink_small, 36, INK_FOOT - 20, shown, WRED, 420);
        }
    }
}

/* A frame of the circle: t of 256. The inside of it shows `in`, the rest `out`. */
static void wv_open(int t) {
    u32 *to = wv_back[!wv_at.flip];
    int ease = 256 - ((256 - t) * (256 - t) >> 8);
    const u32 *out = wv_at.way > 0 ? wv_old : wv_next;
    const u32 *in = wv_at.way > 0 ? wv_next : wv_old;
    int k = wv_at.way > 0 ? ease : 256 - ease;
    int fx = wv_at.cx > INK_SW / 2 ? wv_at.cx : INK_SW - wv_at.cx;
    int fy = wv_at.cy > INK_FOOT / 2 ? wv_at.cy : INK_FOOT - wv_at.cy;
    int r = (int)(ink_sqrt((float)(fx * fx + fy * fy)) * (float)k / 256.0f);
    for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)out)[i];
    ink_into(to, INK_SW, INK_FOOT);
    for (int y = 0; y < INK_FOOT; y++) {
        int dy = y - wv_at.cy, half;
        if (dy <= -r || dy >= r) continue;
        half = (int)ink_sqrt((float)(r * r - dy * dy));
        int a = wv_at.cx - half, b = wv_at.cx + half;
        if (a < 0) a = 0;
        if (b > INK_SW) b = INK_SW;
        for (int x = a; x < b; x++) to[y * INK_SW + x] = in[y * INK_SW + x];
    }
    if (r > 4) wv_ring(wv_at.cx, wv_at.cy, r, 3, WRED);
}

/* Compare exact scanline damage in eight-pixel groups. */
static int wv_same_line(const u32 *a, const u32 *b) {
    const xrgb_quad *left = (const xrgb_quad *)a, *right = (const xrgb_quad *)b;
    for (int i = 0; i < INK_SW / 4; i += 2)
        if ((left[i] ^ right[i]) | (left[i+1] ^ right[i+1])) return 0;
    return 1;
}

static void wv_draw_changed(const u32 *to, const u32 *was, int shown) {
    for (int y = 0; y < INK_FOOT;) {
        if (shown && wv_same_line(to + y * INK_SW, was + y * INK_SW)) {
            y++;
            continue;
        }
        int from = y++;
        while (y < INK_FOOT &&
               (!shown || !wv_same_line(to + y * INK_SW, was + y * INK_SW))) y++;
        const xrgb_quad *in = (const xrgb_quad *)(to + from * INK_SW);
        volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)from * RG34XX_FB_STRIDE);
        for (int i = 0; i < INK_SW * (y - from) / 4; i += 2) {
            out[i] = in[i]; out[i+1] = in[i+1];
        }
        BIRD_PROFILE_RECTANGLE(0, from, INK_SW, y - from);
    }
    framebuffer_barrier();
}

static void wv_present(int shown) {
    wv_draw_changed(wv_back[!wv_at.flip], wv_back[wv_at.flip], shown);
    wv_at.flip = !wv_at.flip;
}

static void wv_frame_at(u64 now) {
    int shown = wv_at.shown;
#ifdef WEAVER_ALWAYS_WHOLE /* for the test: every line written */
    shown = 0;
#endif
    if (wv_at.way && now < wv_at.started + WOPEN_MS) {
        wv_open((int)((now - wv_at.started) * 256U / (WOPEN_MS ? WOPEN_MS : 1U)));
    } else {
        u32 *to = wv_back[!wv_at.flip];
        if (wv_at.way) {
            for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)wv_next)[i];
            wv_at.way = 0;
        } else {
            wv_compose(to);
        }
    }
    wv_present(shown);
}

static int look_frame(void) {
    u32 root, level, place;
    u64 now = boot_ms();
    int may, same;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = wv_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = wv_at.shown && view == wv_at.view && menu_page == wv_at.page && place == wv_at.place;
    wv_at.way = 0;
    if (!same) {
        int sheet = view == VIEW_ADD || wv_at.view == VIEW_ADD || view == VIEW_CHOICES ||
                    wv_at.view == VIEW_CHOICES;
        if (may && !sheet && level != wv_at.level) {
            int px = wv_at.px, py = wv_at.py; /* the chosen part, before */
            wv_at.way = level > wv_at.level ? 1 : -1;
            for (int i = 0; i < INK_SW * INK_FOOT / 2; i++)
                ((u64 *)wv_old)[i] = ((const u64 *)wv_back[wv_at.flip])[i];
            wv_compose(wv_next);
            /* Out of what was chosen; back into what is chosen again. */
            wv_at.cx = wv_at.way > 0 ? px : wv_at.px;
            wv_at.cy = wv_at.way > 0 ? py : wv_at.py;
            /* One step already, so the first frame shows the press. */
            wv_at.started = now - WFRAME_MS;
        }
    }
    wv_at.view = view, wv_at.page = menu_page, wv_at.place = place, wv_at.level = level;
    wv_frame_at(now);
    ink_show_foot(&wv_at.foot, wv_at.shown, level);
    wv_at.shown = 1;
    wv_at.next = now + WFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the drawing, with no names on it. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(wv_back[1], INK_SW, INK_FOOT);
    wv_paper();
    wv_handheld();
    ink_show(wv_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* The d-pad on Home: up and down a column of balloons, left and right across. */
static int look_press(u32 code, int *redraw) {
    u32 count = wv_count(), left = wv_left(count), next = selection;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || !count) return 0;
    u32 first = selection < left ? 0U : left, size = selection < left ? left : count - left;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        if (count > left) {
            u32 k = selection - first, there = first ? 0U : left;
            u32 other = first ? left : count - left;
            next = there + (k < other ? k : other - 1U);
        }
    } else if (code == BTN_DPAD_UP) next = first + (selection - first + size - 1U) % size;
    else if (code == BTN_DPAD_DOWN) next = first + (selection - first + 1U) % size;
    else return 0;
    if (next == selection) return 1;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, menu_row[next]);
    *redraw = 1;
    chime(code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT ? '1' : CHIME_MOVE);
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!wv_at.way || saver || menu_dim_level) return timeout_ms;
    wait = wv_at.next > now ? wv_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (!wv_at.way || saver || menu_dim_level || now < wv_at.next) return;
    wv_at.next = now + WFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    wv_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A detail of the drawing: a parts list on its own sheet, numbered balloons,
 * and a leader line to the chosen part. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    char number[2];
    int h = 112 + v->count * 42, x0 = 130, x1 = 590, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_fill(x0, top, x1, bottom, INK_PAPER, 256U);
    for (int x = x0 + 24; x < x1; x += 24) ink_fill(x, top, x + 1, bottom, WGRID, 256U);
    for (int y = top + 24; y < bottom; y += 24) ink_fill(x0, y, x1, y + 1, WGRID, 256U);
    for (int in = 0; in <= 8; in += 8) {
        int t = in ? 1 : 3;
        ink_fill(x0 + in, top + in, x1 - in, top + in + t, WLINE, 256U);
        ink_fill(x0 + in, bottom - in - t, x1 - in, bottom - in, WLINE, 256U);
        ink_fill(x0 + in, top + in, x0 + in + t, bottom - in, WLINE, 256U);
        ink_fill(x1 - in - t, top + in, x1 - in, bottom - in, WLINE, 256U);
    }
    wv_text(&ink_mid, x0 + 26, top + 34, v->title, INK_TEXT, 280);
    if (v->battery[0])
        wv_text(&ink_small, x1 - 26 - ink_width(&ink_small, v->battery), top + 34, v->battery, WDIM, 80);
    ink_fill(x0 + 8, top + 56, x1 - 8, top + 58, WLINE, 256U);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 42, lit = row == v->at;
        u32 tone = lit ? WRED : INK_TEXT;
        number[0] = (char)('1' + row), number[1] = 0;
        ink_disc((float)(x0 + 48), (float)mid, 15.0f, lit ? WRED : WLINE);
        if (!lit) ink_disc((float)(x0 + 48), (float)mid, 13.0f, INK_PAPER);
        wv_text(&ink_small, x0 + 48 - ink_width(&ink_small, number) / 2, mid, number,
                 lit ? INK_PAPER : WLINE, 20);
        if (lit) { /* the leader line, its dot on the part */
            wv_segment((float)(x0 + 64), (float)mid, (float)(x0 + 82), (float)(mid + 17), 1.0f, WRED);
            ink_segment((float)(x0 + 82), (float)(mid + 17), (float)(x1 - 40), (float)(mid + 17), 1.0f, WRED);
            ink_disc((float)(x1 - 40), (float)(mid + 17), 4.0f, WRED);
        }
        wv_text(&ink_mid, x0 + 92, mid, v->label[row], tone, 250);
        if (row == v->light) {
            int at = x1 - 50 - ink_width(&ink_small, v->value);
            wv_text(&ink_small, at, mid, v->value, tone, 80);
            wv_text(&ink_small, at - 16, mid, "<", tone, 20);
            wv_text(&ink_small, x1 - 44, mid, ">", tone, 20);
        }
    }
    int x = x0 + 26, y = bottom - 26;
    x = wv_text(&ink_small, x, y, "A  ", WRED, 40);
    x = wv_text(&ink_small, x, y, v->open, WDIM, 150) + 24;
    x = wv_text(&ink_small, x, y, "B  ", WRED, 40);
    wv_text(&ink_small, x, y, v->back, WDIM, 150);
    return (struct quick_rect){x0, top, x1, bottom};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(wv_back[1], INK_SW, INK_FOOT);
    (void)wv_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 34, goodbye_title(), INK_TEXT, 640);
    ink_show(wv_back[1], 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
