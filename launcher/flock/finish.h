/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Light and surface for the flat shapes of the looks in this folder: grain, a
 * bevelled edge, a soft shadow, and copying what was drawn once. Part of
 * bird-launcher.c, after kit.h. */

static __attribute__((unused)) u32 fn_noise(u32 x, u32 y) {
    u32 h = x * 73856093U ^ y * 19349663U;
    h = (h ^ h >> 13) * 0x5bd1e995U;
    return h >> 24;
}

/* Every pair of pixels a little lighter or darker than it was: paper, plaster,
 * cloth. In pairs because it costs half and the eye does not tell. */
static __attribute__((unused)) void fn_grain(int x0, int y0, int x1, int y1, int amount) {
    if (x0 < 0) x0 = 0;
    if (x1 > ink_w) x1 = ink_w;
    if (y0 < ink_top) y0 = ink_top;
    if (y1 > ink_end) y1 = ink_end;
    for (int y = y0; y < y1; y++) {
        u32 *out = ink_to + y * ink_w;
        for (int x = x0; x < x1; x += 2) {
            int by = (int)(fn_noise((u32)x / 2U, (u32)y) % (u32)(2 * amount + 1)) - amount;
            u32 share = (u32)(by < 0 ? -by : by);
            u32 tone = by < 0 ? 0x000000U : 0xffffffU;
            out[x] = ink_mix(out[x], tone, share);
            if (x + 1 < x1) out[x + 1] = ink_mix(out[x + 1], tone, share);
        }
    }
}

/* An edge `t` wide inside the box, lit from the upper left: the top and left
 * sides take `light`, the others `dark`, mitred at the corners. */
static __attribute__((unused)) void fn_bevel(int x0, int y0, int x1, int y1, int t, u32 light,
                                             u32 dark, u32 share) {
    for (int k = 0; k < t; k++) {
        ink_fill(x0 + k, y0 + k, x1 - k - 1, y0 + k + 1, light, share);
        ink_fill(x0 + k, y0 + k + 1, x0 + k + 1, y1 - k - 1, light, share * 3U / 4U);
        ink_fill(x0 + k + 1, y1 - k - 1, x1 - k, y1 - k, dark, share);
        ink_fill(x1 - k - 1, y0 + k + 1, x1 - k, y1 - k - 1, dark, share * 3U / 4U);
    }
}

/* The shadow a box throws down and to the right, `spread` soft steps wide. Only
 * what shows past the box is touched. */
static __attribute__((unused)) void fn_shadow(int x0, int y0, int x1, int y1, int offset,
                                              int spread, u32 share) {
    u32 step = share / (u32)spread;
    for (int k = 0; k < spread; k++) {
        int l = x0 + offset + k - spread / 2, r = x1 + offset - k + spread / 2;
        int t = y0 + offset + k - spread / 2, b = y1 + offset - k + spread / 2;
        ink_fill(x1, t, r, y1 < b ? y1 : b, 0x000000U, step);
        ink_fill(l, y1 > t ? y1 : t, r, b, 0x000000U, step);
    }
}

/* A picture `w` by `h`, drawn once, put with its corner at (x,y); `skip` pixels
 * in from each side nothing is copied when there is a hole. */
static __attribute__((unused)) void fn_copy(const u32 *from, int w, int h, int x, int y, int skip) {
    for (int row = 0; row < h; row++) {
        int at = y + row;
        if (at < ink_top || at >= ink_end) continue;
        u32 *out = ink_to + at * ink_w + x;
        const u32 *in = from + row * w;
        int a = x < 0 ? -x : 0, b = x + w > ink_w ? ink_w - x : w;
        if (skip && row >= skip && row < h - skip) {
            for (int c = a; c < b && c < skip; c++) out[c] = in[c];
            for (int c = a > w - skip ? a : w - skip; c < b; c++) out[c] = in[c];
        } else
            for (int c = a; c < b; c++) out[c] = in[c];
    }
}

/* A thin line with soft edges, two pixels a step (after Xiaolin Wu): for long
 * slanted lines, where fk_line measures every pixel of the box around them. */
static __attribute__((unused)) void fn_line(int ax, int ay, int bx, int by, u32 tone, u32 share) {
    int dx = bx - ax, dy = by - ay;
    int steep = (dy < 0 ? -dy : dy) > (dx < 0 ? -dx : dx);
    int a = steep ? ay : ax, b = steep ? by : bx, c = steep ? ax : ay, d = steep ? bx : by;
    if (a > b) {
        int t = a;
        a = b, b = t, t = c, c = d, d = t;
    }
    long at = (long)c << 8, step = b > a ? ((long)(d - c) << 8) / (b - a) : 0;
    for (; a <= b; a++, at += step) {
        int lo = (int)(at >> 8);
        u32 part = (u32)(at & 255);
        for (int k = 0; k < 2; k++) {
            int x = steep ? lo + k : a, y = steep ? a : lo + k;
            u32 cover = k ? part : 255U - part;
            if (x < 0 || x >= ink_w || y < ink_top || y >= ink_end || !cover) continue;
            u32 *out = ink_to + y * ink_w + x;
            *out = ink_mix(*out, tone, cover * share >> 8);
        }
    }
}
