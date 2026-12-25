/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What passes outside Turnstone's window: our own, drawn by code on 240x160
 * pixels. Three strips that repeat (far roofs, nearer houses, the platform) are
 * painted once and then only read at another place, so a ride costs one look-up
 * per pixel of glass. 0 in a strip lets what is behind it show. */

#define TS_W 240
#define TS_H 160

/* The glass. */
#define TS_GX 8
#define TS_GY 26
#define TS_GW 224
#define TS_GH 108

#define TS_STOP 96 /* how far one press rides, in pixels of the nearest strip */
#define TS_FAR_W 480
#define TS_MID_W 384
#define TS_NEAR_W TS_STOP

static u32 ts_far[TS_FAR_W * TS_GH];
static u32 ts_mid[TS_MID_W * TS_GH];
static u32 ts_near[TS_NEAR_W * TS_GH];
static u32 ts_painted;

static void ts_put(u32 *to, int x, int y, u32 tone) {
    if ((u32)x < TS_W && (u32)y < TS_H) to[y * TS_W + x] = tone;
}

static u32 ts_mix(u32 a, u32 b, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((a & 0xff00ffU) * keep + (b & 0xff00ffU) * share) >> 8;
    u32 g = ((a & 0x00ff00U) * keep + (b & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void ts_box(u32 *to, int x, int y, int w, int h, u32 tone, u32 share) {
    for (int row = y < 0 ? 0 : y; row < y + h && row < TS_H; row++)
        for (int column = x < 0 ? 0 : x; column < x + w && column < TS_W; column++) {
            u32 *at = to + row * TS_W + column;
            *at = share >= 256U ? tone : ts_mix(*at, tone, share);
        }
}

static u32 ts_noise(u32 a) {
    u32 h = a * 0x9e3779b1U;
    h ^= h >> 15;
    h *= 0x2c1b3c6dU;
    return h ^ h >> 13;
}

/* A box in a strip, going round at its sides. */
static void ts_strip(u32 *strip, int wide, int x, int y, int w, int h, u32 tone) {
    for (int row = y < 0 ? 0 : y; row < y + h && row < TS_GH; row++)
        for (int column = x; column < x + w; column++)
            strip[row * wide + (column + wide) % wide] = tone;
}

static __attribute__((noinline, minsize)) void ts_paint(void) {
    /* Far: a blue-violet city against the evening, with a tower. */
    for (int x = 0, i = 0; x < TS_FAR_W; i++) {
        u32 n = ts_noise((u32)i + 3U);
        int wide = 8 + (int)(n % 13U), top = 52 + (int)((n >> 8) % 26U);
        if (x + wide > TS_FAR_W) wide = TS_FAR_W - x;
        ts_strip(ts_far, TS_FAR_W, x, top, wide, TS_GH - top, 0x7b5a8cU);
        for (int wy = top + 3; wy < 82; wy += 4)
            for (int wx = x + 2; wx < x + wide - 1; wx += 3)
                if (!(ts_noise((u32)(wx * 97 + wy)) % 6U))
                    ts_strip(ts_far, TS_FAR_W, wx, wy, 1, 1, 0xffd98aU);
        x += wide;
    }
    ts_strip(ts_far, TS_FAR_W, 133, 30, 2, 56, 0x6a4a80U);
    ts_strip(ts_far, TS_FAR_W, 128, 44, 12, 3, 0x6a4a80U);
    ts_strip(ts_far, TS_FAR_W, 130, 41, 8, 3, 0x8a66a0U);
    ts_strip(ts_far, TS_FAR_W, 134, 22, 1, 8, 0x6a4a80U);
    ts_strip(ts_far, TS_FAR_W, 134, 21, 1, 1, 0xff5a5aU);
    /* Nearer: houses with their windows lit, and a tree now and then. */
    static const u32 wall[] = {0x46355e, 0x533a5c, 0x3a3560, 0x5c4258};
    for (int x = 0, i = 0; x < TS_MID_W; i++) {
        u32 n = ts_noise((u32)i + 71U);
        int wide = 16 + (int)(n % 17U), top = 62 + (int)((n >> 7) % 22U);
        if (x + wide > TS_MID_W) wide = TS_MID_W - x;
        u32 tone = wall[(n >> 14) % 4U];
        ts_strip(ts_mid, TS_MID_W, x, top, wide, TS_GH - top, tone);
        ts_strip(ts_mid, TS_MID_W, x, top, wide, 2, ts_mix(tone, 0x000000U, 80U));
        for (int wy = top + 5; wy < 90; wy += 7)
            for (int wx = x + 3; wx < x + wide - 3; wx += 6) {
                u32 m = ts_noise((u32)(wx * 131 + wy));
                ts_strip(ts_mid, TS_MID_W, wx, wy, 3, 3,
                         m % 5U < 2U ? 0xffd27aU : ts_mix(tone, 0x0a0820U, 120U));
            }
        x += wide + 2 + (int)((n >> 20) % 3U) * 3;
    }
    for (int tree = 0; tree < 5; tree++) {
        int x = 37 + tree * 79;
        for (int r = -7; r <= 7; r++) {
            int half = 8 - (r < 0 ? -r : r) / 2;
            ts_strip(ts_mid, TS_MID_W, x - half, 84 + r, 2 * half, 1, r < 0 ? 0x2f6a62U : 0x245450U);
        }
    }
    /* Nearest: the wire, one pole a stop, the fence and the platform's edge. */
    ts_strip(ts_near, TS_NEAR_W, 0, 9, TS_NEAR_W, 1, 0x2a2038U);
    ts_strip(ts_near, TS_NEAR_W, 4, 4, 2, 92, 0x2a2038U);
    ts_strip(ts_near, TS_NEAR_W, 4, 9, 14, 1, 0x2a2038U);
    ts_strip(ts_near, TS_NEAR_W, 0, 89, TS_NEAR_W, 1, 0x241a30U);
    for (int x = 0; x < TS_NEAR_W; x += 8) ts_strip(ts_near, TS_NEAR_W, x, 89, 1, 7, 0x241a30U);
    ts_strip(ts_near, TS_NEAR_W, 0, 96, TS_NEAR_W, 2, 0xf2d24aU);
    ts_strip(ts_near, TS_NEAR_W, 0, 98, TS_NEAR_W, 10, 0x6a6478U);
    for (int x = 0; x < TS_NEAR_W; x += 16) ts_strip(ts_near, TS_NEAR_W, x, 100, 1, 8, 0x565064U);
    ts_painted = 1U;
}

/* The evening sky of a row of glass, two shades in turn so no steps show. */
static u32 ts_sky(int y, int x) {
    static const u32 stop[] = {0x2f3f7a, 0x5a5590, 0x9a6794, 0xd9818a, 0xf6a777, 0xfdc98a};
    int at = y * 5 * 256 / 88 + ((x ^ y) & 1) * 96;
    if (at > 5 * 256) at = 5 * 256;
    return at >= 5 * 256 ? stop[5] : ts_mix(stop[at >> 8], stop[(at >> 8) + 1], (u32)at & 255U);
}

/* The window as it is after riding `pos` pixels. lean: the strap's swing. */
static void ts_window(u32 *to, int pos, int lean) {
    if (!ts_painted) ts_paint();
    u32 far = (u32)(pos >> 2) % TS_FAR_W, mid = (u32)(pos >> 1) % TS_MID_W,
        near = (u32)pos % TS_NEAR_W;
    for (int y = 0; y < TS_GH; y++) {
        u32 *out = to + (TS_GY + y) * TS_W + TS_GX;
        const u32 *f = ts_far + y * TS_FAR_W, *m = ts_mid + y * TS_MID_W,
                  *n = ts_near + y * TS_NEAR_W;
        u32 a = far, b = mid, c = near;
        for (int x = 0; x < TS_GW; x++) {
            u32 tone = n[c];
            if (!tone) tone = m[b];
            if (!tone) tone = f[a];
            if (!tone) {
                tone = ts_sky(y, x);
                /* A low sun, a little right of the middle. */
                int dx = x - 166, dy = y - 58;
                if (dx * dx + dy * dy < 130) tone = 0xffe7a8U;
            }
            out[x] = tone;
            if (++a == TS_FAR_W) a = 0U;
            if (++b == TS_MID_W) b = 0U;
            if (++c == TS_NEAR_W) c = 0U;
        }
    }
    /* Two streaks on the glass. */
    for (int i = 0; i < 40; i++) {
        u32 *at = to + (TS_GY + 46 - i) * TS_W + TS_GX + 176 + i;
        at[0] = ts_mix(at[0], 0xffffffU, 34U);
        at[9] = ts_mix(at[9], 0xffffffU, 24U);
    }
    /* A hanging strap that lags behind the train. */
    for (int y = 0; y < 26; y++)
        ts_box(to, 214 - lean * y / 26, TS_GY + y, 2, 1, 0xd8cbb8U, 256U);
    for (int y = -6; y <= 6; y++)
        for (int x = -6; x <= 6; x++) {
            int d = x * x + y * y;
            if (d <= 40 && d >= 18) ts_put(to, 215 - lean + x, TS_GY + 31 + y, 0xf4ead8U);
        }
}

/* The car around the window: wall, frame and sill. */
static void ts_car(u32 *to) {
    ts_box(to, 0, 0, TS_W, TS_H, 0x1d3a44U, 256U);
    ts_box(to, 0, 0, TS_W, 12, 0x142a32U, 256U);
    ts_box(to, TS_GX - 5, TS_GY - 5, TS_GW + 10, TS_GH + 10, 0xcfd8d6U, 256U);
    ts_box(to, TS_GX - 3, TS_GY - 3, TS_GW + 6, TS_GH + 6, 0x7f9294U, 256U);
    for (int corner = 0; corner < 4; corner++)
        ts_box(to, corner & 1 ? TS_GX + TS_GW + 2 : TS_GX - 5,
               corner & 2 ? TS_GY + TS_GH + 2 : TS_GY - 5, 3, 3, 0x1d3a44U, 256U);
    ts_box(to, 0, TS_GY + TS_GH + 5, TS_W, 1, 0x0f2128U, 256U);
    ts_box(to, 0, 148, TS_W, 12, 0x102026U, 256U);
}
