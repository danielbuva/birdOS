/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pictures packed by tools/flock/sprites.py: unpacked, and put on the screen
 * straight, or turned and scaled. Part of a look. */

struct fk_sprite {
    u16 w, h;
    const u32 *pal;
    const u8 *runs; /* (length, colour) pairs, left to right and down */
    u32 size;
};

/* out: w*h colours, premultiplied ARGB. */
#define FK_KEEP 2

static __attribute__((unused)) void fk_unpack(const struct fk_sprite *p, u32 *out) {
    for (u32 i = 0U; i + 1U < p->size; i += 2U) {
        u32 colour = p->pal[p->runs[i + 1U]];
        for (u32 n = p->runs[i]; n; n--) *out++ = colour;
    }
}

/* The same, as the palette's own numbers. */
static __attribute__((unused)) void fk_unpack_index(const struct fk_sprite *p, u8 *out) {
    for (u32 i = 0U; i + 1U < p->size; i += 2U)
        for (u32 n = p->runs[i]; n; n--) *out++ = p->runs[i + 1U];
}

/* One premultiplied colour over what is there. */
static inline void fk_over(u32 *out, u32 from) {
    u32 rest = 255U - (from >> 24);
    if (rest == 255U) return;
    if (!rest) {
        *out = from & 0xffffffU;
        return;
    }
    u32 under = *out;
    u32 rb = ((under & 0xff00ffU) * rest >> 8) & 0xff00ffU;
    u32 g = ((under & 0xff00U) * rest >> 8) & 0xff00U;
    *out = (from & 0xffffffU) + rb + g;
}

/* Straight from the runs, its top left at (x0,y0): clear runs cost nothing. */
static __attribute__((unused)) void fk_stamp(const struct fk_sprite *p, int x0, int y0) {
    int w = p->w, at = 0;
    for (u32 i = 0U; i + 1U < p->size; i += 2U) {
        int n = p->runs[i];
        u32 colour = p->pal[p->runs[i + 1U]];
        if (!(colour >> 24)) {
            at += n;
            continue;
        }
        for (; n; n--, at++) {
            int x = x0 + at % w, y = y0 + at / w;
            if (x >= 0 && x < ink_w && y >= ink_top && y < ink_end) fk_over(ink_to + y * ink_w + x, colour);
        }
    }
}

/* An unpacked picture with its point (px,py) at (x,y), turned by `turn` (65536 to
 * a full one, clockwise) and `scale` 256ths of its size; `smooth` is for a picture
 * that will stand still, the nearest colour alone for one that is moving. With
 * FK_KEEP the smoothed colours are stored as they are, alpha and all, so that a
 * turned picture can be made once on a clear buffer and copied from then on. */
static __attribute__((unused)) void fk_turned(const u32 *from, int w, int h, int px, int py, int x, int y,
                                              int turn, int scale, int smooth) {
    int co = fk_cos(turn), si = fk_sin(turn);
    /* Where its corners land: only that box is walked. */
    int x0 = 1 << 20, y0 = 1 << 20, x1 = -(1 << 20), y1 = -(1 << 20);
    for (int k = 0; k < 4; k++) {
        int dx = ((k & 1 ? w : 0) - px) * scale / 256, dy = ((k & 2 ? h : 0) - py) * scale / 256;
        int cx = x + ((dx * co - dy * si) >> 15), cy = y + ((dx * si + dy * co) >> 15);
        x0 = cx < x0 ? cx : x0, x1 = cx > x1 ? cx : x1;
        y0 = cy < y0 ? cy : y0, y1 = cy > y1 ? cy : y1;
    }
    x0 = x0 < 0 ? 0 : x0, y0 = y0 < ink_top ? ink_top : y0;
    x1 = x1 + 2 > ink_w ? ink_w : x1 + 2, y1 = y1 + 2 > ink_end ? ink_end : y1 + 2;
    /* Source steps for one pixel right and down, in 1/256. */
    int ux = co * 2 / scale, vx = -si * 2 / scale, uy = si * 2 / scale, vy = co * 2 / scale;
    for (int row = y0; row < y1; row++) {
        int u = (px << 8) + (x0 - x) * ux + (row - y) * uy;
        int v = (py << 8) + (x0 - x) * vx + (row - y) * vy;
        u32 *out = ink_to + row * ink_w + x0;
        for (int column = x0; column < x1; column++, out++, u += ux, v += vx) {
            int iu = u >> 8, iv = v >> 8;
            if ((u32)iu >= (u32)(w - 1) || (u32)iv >= (u32)(h - 1)) continue;
            const u32 *at = from + iv * w + iu;
            if (!smooth) {
                fk_over(out, at[0]);
                continue;
            }
            u32 a = at[0], b = at[1], c = at[w], d = at[w + 1];
            if (!(a | b | c | d)) continue;
            u32 fu = (u32)u & 255U, fv = (u32)v & 255U;
            if (a == b && a == c && a == d) {
                if (smooth == FK_KEEP) *out = a;
                else fk_over(out, a);
                continue;
            }
#define FK_HALF(p, q, f) \
    (((((p) & 0xff00ffU) * (256U - (f)) + ((q) & 0xff00ffU) * (f)) >> 8 & 0xff00ffU) | \
     (((((p) >> 8) & 0xff00ffU) * (256U - (f)) + (((q) >> 8) & 0xff00ffU) * (f)) & 0xff00ff00U))
            u32 top = FK_HALF(a, b, fu), low = FK_HALF(c, d, fu);
            if (smooth == FK_KEEP) *out = FK_HALF(top, low, fv);
            else fk_over(out, FK_HALF(top, low, fv));
#undef FK_HALF
        }
    }
}
