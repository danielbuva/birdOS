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
 * cloth. The unevenness is one small tile, made once and added four pixels at a
 * time, so a whole screen of it costs next to nothing at the start. */
#define FN_TILE_W 128 /* a multiple of 4 */
#define FN_TILE_H 32
typedef unsigned char fn_four __attribute__((vector_size(16), may_alias, aligned(4)));

static __attribute__((unused)) void fn_grain(int x0, int y0, int x1, int y1, int amount) {
    /* How far each pixel goes, in 1/16 of the amount, up or down. */
    static signed char tile[FN_TILE_H][FN_TILE_W];
    static int made;
    if (!made) {
        for (int y = 0; y < FN_TILE_H; y++)
            for (int x = 0; x < FN_TILE_W; x++)
                tile[y][x] = (signed char)((int)(fn_noise((u32)x / 2U, (u32)y) % 33U) - 16);
        made = 1;
    }
    /* The tile at the strength last asked for: cards ask for the same again. */
    static u32 up[FN_TILE_H][FN_TILE_W] __attribute__((aligned(16)));
    static u32 down[FN_TILE_H][FN_TILE_W] __attribute__((aligned(16)));
    static int strength;
    if (x0 < 0) x0 = 0;
    if (x1 > ink_w) x1 = ink_w;
    if (y0 < ink_top) y0 = ink_top;
    if (y1 > ink_end) y1 = ink_end;
    for (int y = 0; strength != amount && y < FN_TILE_H; y++)
        for (int x = 0; x < FN_TILE_W; x++) {
            int by = tile[y][x] * amount / 24;
            up[y][x] = by > 0 ? (u32)by * 0x010101U : 0U;
            down[y][x] = by < 0 ? (u32)-by * 0x010101U : 0U;
        }
    strength = amount;
    for (int y = y0; y < y1; y++) {
        u32 *out = ink_to + y * ink_w;
        const u32 *more = up[y % FN_TILE_H], *less = down[y % FN_TILE_H];
        int x = x0;
        for (; x + 4 <= x1; x += 4) {
            fn_four was = *(const fn_four *)(out + x);
            fn_four add = *(const fn_four *)(more + (x & (FN_TILE_W - 4)));
            fn_four take = *(const fn_four *)(less + (x & (FN_TILE_W - 4)));
            fn_four lit = was + add;
            lit |= (fn_four)(lit < was); /* no further than white */
            *(fn_four *)(out + x) = (lit - take) & (fn_four)(lit >= take); /* or black */
        }
        for (; x < x1; x++) {
            u32 was = out[x], add = more[x % FN_TILE_W] & 255U, take = less[x % FN_TILE_W] & 255U;
            u32 made_of = 0U;
            for (int shift = 0; shift < 24; shift += 8) {
                int c = (int)(was >> shift & 255U) + (int)add - (int)take;
                made_of |= (u32)(c < 0 ? 0 : c > 255 ? 255 : c) << shift;
            }
            out[x] = made_of;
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
