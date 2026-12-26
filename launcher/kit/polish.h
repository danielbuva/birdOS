/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Finished pieces that more than one look draws: smooth rounded boxes, soft
 * shadows, a chosen thing's ring, pills, and painted countries in chunky
 * pixels. After flock/kit.h. Nothing here keeps state or allocates. */
#ifndef BIRD_KIT_POLISH_H
#define BIRD_KIT_POLISH_H

/* The whole square root. The processor's own, set right where its rounding of a
 * large number went up to the next whole one: far quicker than bit by bit. */
static inline u32 pl_root(u32 value) {
    u32 root = (u32)ink_sqrt((float)value);
    while (root && (u64)root * root > value) root--;
    while ((u64)(root + 1U) * (root + 1U) <= value) root++;
    return root;
}

/* How far a pixel's middle lies outside a box with round corners, in 1/16
 * pixels; negative inside. */
static int pl_away(int x, int y, int x0, int y0, int x1, int y1, int r) {
    int px = x * 16 + 8, py = y * 16 + 8;
    int ax = (x0 + r) * 16 - px, bx = px - (x1 - r) * 16;
    int ay = (y0 + r) * 16 - py, by = py - (y1 - r) * 16;
    int dx = ax > bx ? ax : bx, dy = ay > by ? ay : by;
    if (dx > 0 && dy > 0) return (int)pl_root((u32)(dx * dx + dy * dy)) - r * 16;
    return (dx > dy ? dx : dy) - r * 16;
}

/* A box with smooth round corners, filled from `top` to `low`, `share` of 256. */
static __attribute__((unused)) void pl_box(int x0, int y0, int x1, int y1, int r, u32 top,
                                           u32 low, u32 share) {
    for (int y = y0 < ink_top ? ink_top : y0; y < y1 && y < ink_end && y < ink_h; y++) {
        if (y < 0) continue;
        u32 tone = top == low ? top : ink_mix(top, low, (u32)((y - y0) * 255 / (y1 - y0)));
        int corner = y < y0 + r || y >= y1 - r;
        if (!corner) {
            ink_fill(x0, y, x1, y + 1, tone, share);
            continue;
        }
        ink_fill(x0 + r, y, x1 - r, y + 1, tone, share);
        for (int side = 0; side < 2; side++)
            for (int i = 0; i < r; i++) {
                int x = side ? x1 - 1 - i : x0 + i;
                if (x < 0 || x >= ink_w) continue;
                int in = 8 - pl_away(x, y, x0, y0, x1, y1, r);
                if (in <= 0) continue;
                u32 part = in >= 16 ? share : share * (u32)in / 16U;
                ink_to[y * ink_w + x] = ink_mix(ink_to[y * ink_w + x], tone, part);
            }
    }
}

/* The soft shadow of such a box, dropped `drop` lower, fading over `blur`. */
/* A mask made larger once, with the same dots ink_mask would blend, so that
 * it can then be drawn several times at its own size. */
static __attribute__((unused)) void pl_grow(u8 *big, const u8 *mask, int mask_w, int mask_h,
                                            int w, int h) {
    u32 step_x = ((u32)mask_w << 16) / (u32)w, step_y = ((u32)mask_h << 16) / (u32)h;
    int left = mask_w, right = -1, top = mask_h, low = -1;
    for (int y = 0; y < mask_h; y++)
        for (int x = 0; x < mask_w; x++)
            if (mask[y * mask_w + x]) {
                if (x < left) left = x;
                if (x > right) right = x;
                if (y < top) top = y;
                low = y;
            }
    /* Cleared eight at a time (`big` is so aligned); volatile, since there is no
     * memset in the start and the compiler would ask for one. */
    for (int i = 0; i < (w * h + 7) / 8; i++) ((volatile u64 *)(void *)big)[i] = 0U;
    if (right < 0) return;
    for (int row = 0; row < h; row++) {
        u32 v = (u32)row * step_y, fy = v >> 8 & 255U;
        int y = (int)(v >> 16);
        if (y < top - 1 || y > low) continue; /* no dots near this line */
        const u8 *upper = mask + y * mask_w;
        const u8 *lower = y + 1 < mask_h ? upper + mask_w : upper;
        for (int column = 0; column < w; column++) {
            u32 u = (u32)column * step_x, fx = u >> 8 & 255U, x0 = u >> 16;
            if ((int)x0 < left - 1 || (int)x0 > right) continue;
            u32 x1 = x0 + 1U < (u32)mask_w ? x0 + 1U : x0;
            big[row * w + column] =
                (u8)(((upper[x0] * (256U - fx) + upper[x1] * fx) * (256U - fy) +
                      (lower[x0] * (256U - fx) + lower[x1] * fx) * fy) >>
                     16);
        }
    }
}

static __attribute__((unused)) void pl_shadow(int x0, int y0, int x1, int y1, int r, int drop,
                                              int blur, u32 share) {
    y0 += drop, y1 += drop;
    for (int y = y0 - blur; y < y1 + blur; y++) {
        if (y < ink_top || y >= ink_end || y < 0 || y >= ink_h) continue;
        u32 *row = ink_to + y * ink_w;
        int mid = y >= y0 + r && y < y1 - r;
        /* A box is alike left and right: each distance serves two pixels. */
        for (int x = x0 - blur, far = x1 - 1 + blur; x <= far; x++, far--) {
            int flat = x >= x0 + r && far < x1 - r; /* between the corners */
            if (mid && x >= x0 + r) break; /* under the box itself */
            int away = pl_away(x, y, x0, y0, x1, y1, r);
            u32 part = 0U;
            if (away < blur * 16) {
                u32 near =
                    away <= 0 ? 256U : (u32)(blur * 16 - away) * 256U / (u32)(blur * 16);
                part = share * (near * near >> 8) >> 8;
            }
            if (flat) { /* above and below, a row is one shade from here across */
                int from = x < 0 ? 0 : x, to = far + 1 > ink_w ? ink_w : far + 1;
                if (part)
                    for (int i = from; i < to; i++) row[i] = ink_mix(row[i], 0x000000U, part);
                break;
            }
            if (!part) continue;
            if (x >= 0 && x < ink_w) row[x] = ink_mix(row[x], 0x000000U, part);
            if (far != x && far >= 0 && far < ink_w)
                row[far] = ink_mix(row[far], 0x000000U, part);
        }
    }
}

/* A line round a box, `thick` pixels, smooth on both sides. */
static __attribute__((unused)) void pl_ring(int x0, int y0, int x1, int y1, int r, int thick,
                                            u32 tone, u32 share) {
    for (int y = y0; y < y1; y++) {
        if (y < ink_top || y >= ink_end || y < 0 || y >= ink_h) continue;
        /* From each side inwards until past the line; the sides are alike. */
        for (int x = x0, far = x1 - 1; x <= far; x++, far--) {
            int away = pl_away(x, y, x0, y0, x1, y1, r);
            int out = 8 - away, in = 8 + away + thick * 16;
            if (in <= 0) break; /* everything further in is further from the line */
            int part = out < in ? out : in;
            if (part <= 0) continue;
            u32 over = part >= 16 ? share : share * (u32)part / 16U;
            if (x >= 0 && x < ink_w)
                ink_to[y * ink_w + x] = ink_mix(ink_to[y * ink_w + x], tone, over);
            if (far != x && far >= 0 && far < ink_w)
                ink_to[y * ink_w + far] = ink_mix(ink_to[y * ink_w + far], tone, over);
        }
    }
}

/* A rounded label: a quiet outline, or filled when it is the chosen one. */
static __attribute__((unused)) void pl_pill(int x0, int cy, int w, int h, int chosen, u32 lit) {
    if (chosen) {
        pl_box(x0, cy - h / 2, x0 + w, cy + h / 2, h / 2, lit, ink_mix(lit, 0xffffffU, 40U), 256U);
    } else {
        pl_box(x0, cy - h / 2, x0 + w, cy + h / 2, h / 2, 0x000000U, 0x000000U, 90U);
        pl_ring(x0, cy - h / 2, x0 + w, cy + h / 2, h / 2, 1, 0xffffffU, 52U);
    }
}

/* A point of a picture `w` by `h`, between its four pixels. fx and fy are in
 * 1/256 pixels and are held inside the picture. */
static inline u32 pl_sample(const u32 *from, int w, int h, int fx, int fy) {
    fx -= 128, fy -= 128;
    fx = fx < 0 ? 0 : fx > (w - 1) * 256 - 1 ? (w - 1) * 256 - 1 : fx;
    fy = fy < 0 ? 0 : fy > (h - 1) * 256 - 1 ? (h - 1) * 256 - 1 : fy;
    const u32 *p = from + (fy >> 8) * w + (fx >> 8);
    u32 ax = (u32)fx & 255U, ay = (u32)fy & 255U;
    return ink_mix(ink_mix(p[0], p[1], ax), ink_mix(p[w], p[w + 1], ax), ay);
}

/* The part sx, sy, sw, sh of a picture `w` by `h` in a box with round corners.
 * `smooth` blends its pixels; without it they stay square, as painted. */
static __attribute__((unused)) void pl_blit(int x0, int y0, int bw, int bh, int r, const u32 *from,
                                            int w, int h, int sx, int sy, int sw, int sh,
                                            int smooth) {
    for (int y = 0; y < bh; y++) {
        int ty = y0 + y;
        if (ty < ink_top || ty >= ink_end || ty < 0 || ty >= ink_h) continue;
        int fy = sy * 256 + (y * 2 + 1) * sh * 128 / bh, corner = y < r || y >= bh - r;
        u32 *out = ink_to + ty * ink_w;
        for (int x = 0; x < bw; x++) {
            int tx = x0 + x;
            if (tx < 0 || tx >= ink_w) continue;
            u32 part = 256U;
            if (corner && (x < r || x >= bw - r)) {
                int in = 8 - pl_away(tx, ty, x0, y0, x0 + bw, y0 + bh, r);
                if (in <= 0) continue;
                if (in < 16) part = (u32)in * 16U;
            }
            int fx = sx * 256 + (x * 2 + 1) * sw * 128 / bw;
            u32 tone = smooth ? pl_sample(from, w, h, fx, fy) : from[(fy >> 8) * w + (fx >> 8)];
            out[tx] = part == 256U ? tone : ink_mix(out[tx], tone, part);
        }
    }
}

/* A line of text with a soft dark edge under it, so it reads on a picture. */
static __attribute__((unused)) void pl_text(const struct ink_font *font, int cx, int cy,
                                            const char *words, u32 tone, int room) {
    (void)fk_text_c(font, cx + 2, cy + 2, words, 0x07080cU, room);
    (void)fk_text_c(font, cx, cy + 1, words, 0x07080cU, room);
    (void)fk_text_c(font, cx, cy, words, tone, room);
}

/* The small pill at lower left that says what Select gives. */
static __attribute__((unused)) void pl_hint(int x, int y, const char *words) {
    int w = ink_width(&ink_small, words) + 108;
    pl_box(x, y, x + w, y + 34, 17, 0x05060aU, 0x05060aU, 160U);
    pl_ring(x, y, x + w, y + 34, 17, 1, 0xffffffU, 46U);
    pl_box(x + 6, y + 6, x + 70, y + 28, 6, 0x3a4054U, 0x2a3042U, 256U);
    (void)fk_text_c(&ink_small, x + 38, y + 17, "SELECT", 0xf4f5f8U, 62);
    (void)ink_text(&ink_small, x + 80, y + 17, words, 0xf4f5f8U, w - 90);
}

/* A console's name where there is no logo for it: all capitals, everywhere. */
static __attribute__((unused)) const char *pl_console(u32 system, char *out, u32 size) {
    char words[96];
    const char *name = catalog_system_name(system);
    if (bs_named(name, "NES FAMICOM")) name = "NES";
    else name = ink_system(name, words, sizeof(words));
    u32 n = 0U;
    for (; name[n] && n + 1U < size; n++)
        out[n] = name[n] >= 'a' && name[n] <= 'z' ? (char)(name[n] - 32) : name[n];
    out[n] = 0;
    return out;
}

/* ---- painted countries, in pixels as large as they are drawn ---- */

static u32 pl_noise(u32 *seed) {
    *seed = *seed * 1103515245U + 12345U;
    return *seed >> 8;
}

/* Sky from `a` through `b` to `c`, in bands that meet in a checked pattern. */
static void pl_sky(int h, u32 a, u32 b, u32 c) {
    static const u8 order[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
    for (int y = 0; y < h; y++) {
        u32 four[4];
        for (int x = 0; x < 4; x++) {
            int step = (y * 160 / h) + order[y & 3][x] - 8; /* 0..160, ten bands */
            u32 band = step < 0 ? 0U : (u32)step / 16U;
            four[x] = 0xff000000U |
                      (band < 5U ? ink_mix(a, b, band * 51U) : ink_mix(b, c, (band - 5U) * 63U));
        }
        for (int x = 0; x < ink_w; x++) ink_to[y * ink_w + x] = four[x & 3];
    }
}

/* A ridge line across, filled below: `base` of the height, `rise` how far its
 * peaks go, `wave` their width. Lit on the side that faces left. */
static void pl_ridge(u32 seed, int base, int rise, int wave, u32 tone, u32 lit) {
    int w = ink_w, h = ink_h, last = 0;
    u32 s = seed;
    int from = (int)(pl_noise(&s) % (u32)(rise + 1)), to = (int)(pl_noise(&s) % (u32)(rise + 1));
    for (int x = 0; x < w; x++) {
        int k = x % wave;
        if (x && !k) from = to, to = (int)(pl_noise(&s) % (u32)(rise + 1));
        int top = base - from - (to - from) * k / wave + (int)(pl_noise(&s) & 1U);
        ink_fill(x, top, x + 1, h, tone, 256U);
        if (x && top < last) ink_fill(x, top, x + 1, top + 2 + (int)(s >> 4 & 1U), lit, 200U);
        else ink_fill(x, top, x + 1, top + 1, lit, 60U);
        last = top;
    }
}

static void pl_pine(int x, int base, int tall, u32 tone, u32 lit) {
    for (int y = 0; y < tall; y++) {
        int half = y * tall / (tall * 5 / 2 + 1) + (y % 4 < 2 ? 1 : 0);
        ink_fill(x - half, base - tall + y, x + 1, base - tall + y + 1, lit, 256U);
        ink_fill(x + 1, base - tall + y, x + half + 1, base - tall + y + 1, tone, 256U);
    }
    ink_fill(x, base, x + 1, base + 2, tone, 256U);
}

static void pl_cloud(u32 *seed, int x, int y, int wide, u32 tone) {
    for (int k = 0; k < 5; k++) {
        int cx = x + (int)(pl_noise(seed) % (u32)wide), tall = 1 + (int)(pl_noise(seed) & 1U);
        ink_fill(cx - wide / 3, y + k, cx + wide / 3, y + k + tall, tone, 190U);
    }
}

static void pl_stars(u32 *seed, int count, int low) {
    for (int i = 0; i < count; i++) {
        int x = (int)(pl_noise(seed) % (u32)ink_w), y = (int)(pl_noise(seed) % (u32)low);
        ink_fill(x, y, x + 1, y + 1, 0xffffffU, 90U + (pl_noise(seed) % 160U));
    }
}

/* Still water under `from`: the picture above it again, broken into ripples. */
static void pl_water(u32 *seed, int from, u32 tint) {
    for (int y = from; y < ink_h; y++) {
        int up = from - 1 - (y - from), shift = (int)(pl_noise(seed) % 3U) - 1;
        if (up < 0) up = 0;
        for (int x = 0; x < ink_w; x++) {
            int sx = x + shift < 0 ? 0 : x + shift >= ink_w ? ink_w - 1 : x + shift;
            ink_to[y * ink_w + x] = 0xff000000U | ink_mix(ink_to[up * ink_w + sx], tint, 110U);
        }
        for (int i = 0; i < ink_w / 24; i++) {
            int x = (int)(pl_noise(seed) % (u32)ink_w);
            if ((y & 3) == 0) ink_fill(x, y, x + 3 + (y - from) / 6, y + 1, 0xffffffU, 46U);
        }
    }
}

/* The last coat: a warm glow along the horizon, a lit edge on every shape
 * against what is above it and a dark one under it, grain, and shade towards
 * the corners. */
static void pl_light(u32 *seed, u32 *to, int w, int h) {
    int across[512]; /* the column's part of the corner shade, worked out once */
    for (int x = 0; x < w && x < 512; x++) {
        int dx = (2 * x - w) * 128 / w;
        across[x] = dx * dx;
    }
    for (int y = h - 1; y >= 0; y--) {
        int dy = (2 * y - h) * 128 / h;
        int horizon = y - h * 9 / 16;
        if (horizon < 0) horizon = -horizon;
        u32 glow = horizon < h / 4 ? (u32)((h / 4 - horizon) * 56 / (h / 4)) : 0U;
        for (int x = 0; x < w; x++) {
            u32 tone = to[y * w + x] & 0xffffffU;
            if (y > 1) {
                u32 up = to[(y - 2) * w + x] & 0xffffffU;
                int now = (int)((tone >> 16) + (tone >> 8 & 255U) * 2U + (tone & 255U)),
                    above = (int)((up >> 16) + (up >> 8 & 255U) * 2U + (up & 255U));
                if (above - now > 90) tone = ink_mix(tone, up, 70U);
                else if (now - above > 90) tone = ink_mix(tone, 0x05060cU, 50U);
            }
            if (glow) tone = ink_mix(tone, 0xffc890U, glow);
            u32 grain = pl_noise(seed) & 7U;
            if (grain == 0U) tone = ink_mix(tone, 0xffffffU, 20U);
            else if (grain == 1U) tone = ink_mix(tone, 0x000000U, 26U);
            int far = (across[x] + dy * dy) >> 7;
            if (far > 90) tone = ink_mix(tone, 0x04040aU, (u32)(far - 90) / 2U + 8U);
            to[y * w + x] = 0xff000000U | tone;
        }
    }
}

#define PL_COUNTRIES 9U
/* One of nine countries, drawn into `to`, w by h: our own. */
static __attribute__((unused)) void pl_country(u32 kind, u32 *to, int w, int h) {
    u32 *keep = ink_to;
    int kw = ink_w, kh = ink_h, top = ink_top, end = ink_end;
    ink_to = to, ink_w = w, ink_h = h, ink_top = 0, ink_end = h;
    u32 seed = kind * 2654435761U + 4099U;
    int u = h / 16; /* the unit everything is sized by */
    switch (kind % PL_COUNTRIES) {
    case 0U: /* a lake under snow peaks */
        pl_sky(h, 0x2b3f7aU, 0x8a7fb5U, 0xf2b9a0U);
        pl_cloud(&seed, w / 10, u * 2, w / 2, 0xf7d9d0U);
        pl_ridge(11U, u * 9, u * 5, w / 5, 0x54548aU, 0xf0eaffU);
        pl_ridge(12U, u * 10, u * 3, w / 6, 0x343b66U, 0x8c8fc4U);
        pl_water(&seed, u * 10, 0x1d3458U);
        for (int i = 0; i < 9; i++) pl_pine((int)(pl_noise(&seed) % (u32)(w / 4)), u * 11 + (i & 3), u * 2 + i % u, 0x0f1a2eU, 0x1c3148U);
        for (int i = 0; i < 6; i++) pl_pine(w - (int)(pl_noise(&seed) % (u32)(w / 5)), u * 11 + (i & 1), u * 2 + i % u, 0x0f1a2eU, 0x1c3148U);
        break;
    case 1U: /* red mesas at evening */
        pl_sky(h, 0x1f3550U, 0x3f7187U, 0xe6a86aU);
        ink_disc((float)(w * 3 / 4), (float)(u * 3), (float)u, 0xfff3c4U);
        for (int i = 0; i < 3; i++) {
            int x = w * i * 2 / 5 + (int)(pl_noise(&seed) % (u32)(w / 8)) - w / 16, t = u * (4 + (i * 3) % 4);
            int p[4][2] = {{x - u, u * 11}, {x + u, t}, {x + w / 4, t + u / 2}, {x + w / 4 + u * 2, u * 11}};
            fk_poly(p, 4, 0xa4482fU, 256U);
            for (int c = x + u; c < x + w / 4; c += 2 + (int)(pl_noise(&seed) & 3U))
                ink_fill(c, t + 1, c + 1, t + u * 2 + (int)(pl_noise(&seed) % (u32)(u * 3)), 0x6e2b25U, 190U);
            ink_fill(x + u, t, x + w / 4, t + 2, 0xf08a52U, 256U);
        }
        pl_ridge(21U, u * 12, u, w / 3, 0x6d5a35U, 0xc09a55U);
        pl_ridge(22U, u * 14, u, w / 4, 0x3d3a26U, 0x7c6e3eU);
        for (int i = 0; i < w / 3; i++) {
            int x = (int)(pl_noise(&seed) % (u32)w), y = u * 12 + (int)(pl_noise(&seed) % (u32)(u * 4));
            ink_fill(x, y, x + 1, y + 2, i & 1 ? 0xd8b466U : 0x2a2a18U, 200U);
        }
        break;
    case 2U: /* a road through a night wood */
        pl_sky(h, 0x07061aU, 0x1c1650U, 0x3b2a72U);
        pl_stars(&seed, w / 3, u * 8);
        for (int i = 0; i < w / 4; i++) pl_pine((int)(pl_noise(&seed) % (u32)w), u * 11 + (int)(pl_noise(&seed) % (u32)u), u * 4 + (int)(pl_noise(&seed) % (u32)(u * 3)), 0x140f33U, 0x221b4dU);
        ink_fill(0, u * 11, w, h, 0x0d0b22U, 256U);
        {
            int p[4][2] = {{w / 2 - u / 2, u * 11}, {w / 2 + u / 2, u * 11}, {w * 4 / 5, h}, {w / 5, h}};
            fk_poly(p, 4, 0x2a2450U, 256U);
            for (int y = u * 12; y < h; y += u) ink_fill(w / 2, y, w / 2 + 1, y + u / 2 + 1, 0xd9c36aU, 256U);
        }
        for (int i = -1; i <= 1; i += 2) {
            int x = w / 2 + i * w / 5;
            ink_fill(x, u * 9, x + 1, u * 13, 0x0a0818U, 256U);
            ink_disc((float)x + 0.5f, (float)(u * 9), (float)u * 0.9f, 0xffcf6bU);
            for (int k = 1; k < 4; k++) ink_fill(x - k * u / 2, u * 13 + k, x + k * u / 2, u * 13 + k + 1, 0xffcf6bU, 60U);
        }
        for (int i = 0; i < 12; i++) pl_pine(i < 6 ? (int)(pl_noise(&seed) % (u32)(w / 5)) : w - (int)(pl_noise(&seed) % (u32)(w / 5)), h - (i % 3), u * 6 + i % (u * 2), 0x060412U, 0x0f0b28U);
        break;
    case 3U: /* a lighthouse over the sea */
        pl_sky(h, 0x2d6fbaU, 0x6fb4e0U, 0xd8efe8U);
        pl_cloud(&seed, w / 2, u * 2, w / 3, 0xffffffU);
        pl_cloud(&seed, w / 12, u * 5, w / 4, 0xffffffU);
        ink_fill(0, u * 9, w, h, 0x2470a0U, 256U);
        for (int y = u * 9 + 1; y < h; y += 2)
            for (int i = 0; i < w / 14; i++) {
                int x = (int)(pl_noise(&seed) % (u32)w);
                ink_fill(x, y, x + 2 + (y - u * 9) / 5, y + 1, i & 1 ? 0x8fd0e0U : 0x17557fU, 220U);
            }
        {
            int p[5][2] = {{0, h}, {0, u * 11}, {w / 5, u * 9}, {w * 2 / 5, u * 11}, {w / 2, h}};
            fk_poly(p, 5, 0x6b5846U, 256U);
            ink_fill(0, u * 11, w / 4, u * 12, 0x7fae58U, 256U);
            int x = w / 5;
            ink_fill(x - u, u * 3, x + u, u * 9, 0xf4ede0U, 256U);
            ink_fill(x, u * 3, x + u, u * 9, 0xc9bfb0U, 256U);
            for (int k = 0; k < 3; k++) ink_fill(x - u, u * (4 + 2 * k), x + u, u * (5 + 2 * k), 0xc0443cU, 256U);
            ink_fill(x - u, u * 2, x + u, u * 3, 0xffe27aU, 256U);
            ink_fill(x - u - 1, u * 2 - 2, x + u + 1, u * 2, 0x3a3038U, 256U);
        }
        break;
    case 4U: /* a town with its lights on */
        pl_sky(h, 0x141a4aU, 0x6a3b78U, 0xf08a63U);
        pl_stars(&seed, w / 8, u * 4);
        for (int layer = 0; layer < 2; layer++)
            for (int x = -2; x < w;) {
                int wide = u * 2 + (int)(pl_noise(&seed) % (u32)(u * 2));
                int t = u * (layer ? 9 : 6) + (int)(pl_noise(&seed) % (u32)(u * 4));
                ink_fill(x, t, x + wide, h, layer ? 0x17132eU : 0x3a2756U, 256U);
                ink_fill(x, t, x + wide, t + 1, layer ? 0x4a3a72U : 0x8a5a8cU, 256U);
                for (int y = t + 2; y < h - u * 2; y += 3)
                    for (int c = x + 1; c < x + wide - 1; c += 3)
                        if (pl_noise(&seed) % 5U < 2U) ink_fill(c, y, c + 1, y + 2, pl_noise(&seed) & 4U ? 0xffe28aU : 0x8fe3ffU, 230U);
                x += wide + (layer ? 1 : 0);
            }
        pl_water(&seed, h - u * 2, 0x10102aU);
        break;
    case 5U: /* a ringed world from a high window */
        pl_sky(h, 0x04040fU, 0x0e1434U, 0x1d2c5cU);
        pl_stars(&seed, w * 2 / 3, h);
        ink_disc((float)(w * 2 / 3), (float)(u * 6), (float)(u * 4), 0x4f8f9cU);
        ink_disc((float)(w * 2 / 3 - u), (float)(u * 5), (float)(u * 3), 0x7fc3bdU);
        for (int x = w / 4; x < w; x++) {
            int y = u * 8 - (x - w / 4) * u * 4 / (w * 3 / 4);
            ink_fill(x, y, x + 1, y + 1, 0xf2d7a0U, 210U);
            ink_fill(x, y + 2, x + 1, y + 3, 0xc9a06aU, 140U);
        }
        pl_ridge(51U, u * 14, u * 2, w / 4, 0x2a2440U, 0x6e648fU);
        for (int i = 0; i < 9; i++) {
            int x = (int)(pl_noise(&seed) % (u32)w), y = u * 14 + (int)(pl_noise(&seed) % (u32)(u * 2));
            ink_disc((float)x, (float)y, (float)(1 + i % 3), 0x171328U);
        }
        ink_fill(w / 6, u * 10, w / 6 + 1, u * 13, 0xc8c8d8U, 256U);
        ink_fill(w / 6 - u, u * 10, w / 6 + u, u * 10 + 2, 0xc8c8d8U, 256U);
        ink_fill(w / 6, u * 10 - 2, w / 6 + 1, u * 10 - 1, 0xff5a4aU, 256U);
        break;
    case 6U: /* a tent in a green clearing */
        pl_sky(h, 0x5fa3d8U, 0xa8d8d0U, 0xf4eec0U);
        pl_cloud(&seed, w / 6, u * 2, w / 3, 0xffffffU);
        pl_ridge(61U, u * 8, u * 3, w / 4, 0x6c9a8aU, 0xa9cbb0U);
        for (int i = 0; i < w / 5; i++) pl_pine((int)(pl_noise(&seed) % (u32)w), u * 10 + (int)(pl_noise(&seed) % (u32)u), u * 3 + (int)(pl_noise(&seed) % (u32)(u * 2)), 0x1f5043U, 0x35735aU);
        pl_ridge(62U, u * 11, u, w / 3, 0x4f8a45U, 0x9ccb62U);
        pl_ridge(63U, u * 14, u, w / 4, 0x39703aU, 0x6da84cU);
        {
            int x = w * 3 / 5, b = u * 13;
            int p[3][2] = {{x - u * 3, b}, {x, b - u * 4}, {x + u * 3, b}};
            fk_poly(p, 3, 0xd8743cU, 256U);
            int q[3][2] = {{x - u, b}, {x, b - u * 3}, {x + u, b}};
            fk_poly(q, 3, 0x4a2a22U, 256U);
        }
        for (int i = 0; i < w / 2; i++) {
            int x = (int)(pl_noise(&seed) % (u32)w), y = u * 12 + (int)(pl_noise(&seed) % (u32)(u * 4));
            ink_fill(x, y, x + 1, y + 1, i % 7 ? 0xc8e878U : i & 1 ? 0xffffffU : 0xffd35aU, 230U);
        }
        break;
    case 7U: /* a river in a canyon */
        pl_sky(h, 0x3f78c8U, 0x86bce8U, 0xf8e2b8U);
        pl_ridge(71U, u * 9, u * 4, w / 4, 0xb8825aU, 0xe8b47aU);
        {
            int p[6][2] = {{0, u * 3}, {w / 5, u * 4}, {w / 3, u * 9}, {w * 2 / 5, h}, {0, h}, {0, u * 3}};
            fk_poly(p, 5, 0x8a4f36U, 256U);
            int q[5][2] = {{w, u * 2}, {w * 3 / 4, u * 3}, {w * 2 / 3, u * 8}, {w * 3 / 5, h}, {w, h}};
            fk_poly(q, 5, 0x6e3a2cU, 256U);
            for (int y = u * 4; y < h; y += u) {
                ink_fill(0, y, w / 4 + (y - u * 4) / 4, y + 1, 0xc57a48U, 170U);
                ink_fill(w * 3 / 4 - (y - u * 4) / 5, y + u / 2, w, y + u / 2 + 1, 0xa86040U, 170U);
            }
            int r[4][2] = {{w / 2 - u / 2, u * 10}, {w / 2 + u / 2, u * 10}, {w * 3 / 5, h}, {w * 2 / 5, h}};
            fk_poly(r, 4, 0x3f9ac0U, 256U);
            for (int y = u * 10 + 2; y < h; y += 3) ink_fill(w / 2 - (y - u * 10) / 4, y, w / 2 + 2, y + 1, 0xbfefffU, 190U);
        }
        for (int i = 0; i < w / 8; i++) {
            int x = (int)(pl_noise(&seed) % (u32)(w / 3)) + (i & 1 ? 0 : w * 2 / 3), y = u * 13 + (int)(pl_noise(&seed) % (u32)(u * 3));
            ink_disc((float)x, (float)y, (float)(1 + i % 3), i & 2 ? 0x4f7a3cU : 0x36602fU);
        }
        break;
    default: /* a cabin under northern lights */
        pl_sky(h, 0x050b22U, 0x10284aU, 0x2d5070U);
        pl_stars(&seed, w / 3, u * 8);
        for (int x = 0; x < w; x++) {
            int y = u * 3 + (fk_sin(x * 65536 / w * 2 + 9000) * u * 2 >> 15) + (int)(pl_noise(&seed) & 1U);
            int tall = u * 3 + (fk_sin(x * 65536 / w * 5) * u >> 15);
            for (int k = 0; k < tall; k++) ink_fill(x, y + k, x + 1, y + k + 1, k < 2 ? 0xc8ffd8U : 0x4fe0a0U, (u32)((tall - k) * 170 / tall));
        }
        pl_ridge(81U, u * 11, u * 4, w / 3, 0x6f8fb8U, 0xe4f0ffU);
        pl_ridge(82U, u * 13, u, w / 3, 0xc4d8eeU, 0xffffffU);
        for (int i = 0; i < 10; i++) pl_pine((int)(pl_noise(&seed) % (u32)(w / 3)) + (i & 1 ? w * 2 / 3 : 0), u * 14 + i % u, u * 4 + i % (u * 2), 0x12263aU, 0x24435cU);
        {
            int x = w / 2, b = u * 14;
            ink_fill(x - u * 2, b - u * 2, x + u * 2, b, 0x5a3524U, 256U);
            int p[3][2] = {{x - u * 3, b - u * 2}, {x, b - u * 4}, {x + u * 3, b - u * 2}};
            fk_poly(p, 3, 0xeef6ffU, 256U);
            ink_fill(x - u, b - u - u / 2, x, b - u / 2, 0xffd36bU, 256U);
            ink_fill(x + u / 2, b - u - u / 2, x + u + u / 2, b, 0x2a160eU, 256U);
        }
        break;
    }
    pl_light(&seed, to, w, h);
    ink_to = keep, ink_w = kw, ink_h = kh, ink_top = top, ink_end = end;
}

#endif
