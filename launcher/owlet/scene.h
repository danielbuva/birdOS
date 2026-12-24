/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Owlet's room: a window onto a rainy street, an owl, a mug and a plant on the
 * sill, a desk with a lamp. Drawn by code on 240x160 pixels, our own, with no
 * picture to load. The still part is made once for each ten minutes of the day;
 * the moving part goes over it. */

#define OW_W 240
#define OW_H 160

/* The window: everything that moves is inside this box. */
#define OW_VIEW_X 154
#define OW_VIEW_Y 8
#define OW_VIEW_W 84
#define OW_VIEW_H 100
#define OW_SILL 104

static u32 ow_still[OW_W * OW_H];
static u32 ow_still_for = 0xffffffffU; /* the ten minutes it was made for */
static u32 ow_dark;                    /* 0 noon .. 230 night */

static void ow_put(u32 *to, int x, int y, u32 tone) {
    if ((u32)x < OW_W && (u32)y < OW_H) to[y * OW_W + x] = tone;
}

static u32 ow_mix(u32 a, u32 b, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((a & 0xff00ffU) * keep + (b & 0xff00ffU) * share) >> 8;
    u32 g = ((a & 0x00ff00U) * keep + (b & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void ow_box(u32 *to, int x, int y, int w, int h, u32 tone, u32 share) {
    for (int row = y < 0 ? 0 : y; row < y + h && row < OW_H; row++)
        for (int column = x < 0 ? 0 : x; column < x + w && column < OW_W; column++) {
            u32 *at = to + row * OW_W + column;
            *at = share >= 256U ? tone : ow_mix(*at, tone, share);
        }
}

static u32 ow_noise(u32 a) {
    u32 h = a * 0x9e3779b1U;
    h ^= h >> 15;
    h *= 0x2c1b3c6dU;
    return h ^ h >> 13;
}

/* The day: the sky above and at the roofs, and how dark it is. */
static const struct { u16 minute, dark; u32 top, low; } ow_day[] = {
    {0, 230, 0x0a0e2a, 0x1d2652},    {330, 210, 0x141a40, 0x3a3466},
    {420, 100, 0x56649e, 0xeea08a},  {540, 20, 0x8298b8, 0xc8d4de},
    {990, 20, 0x8298b8, 0xc8d4de},   {1080, 90, 0x57528c, 0xf29a6e},
    {1200, 185, 0x1a2050, 0x5e4a78}, {1320, 230, 0x0a0e2a, 0x1d2652},
    {1440, 230, 0x0a0e2a, 0x1d2652},
};

/* A colour of the room: as it is by day, dimmed and bluer by night. */
static u32 ow_room(u32 tone) { return ow_mix(tone, 0x0c0a1cU, ow_dark * 150U / 230U); }

/* What stands on the sill, by the window: dimmed less than the room. */
static u32 ow_near(u32 tone) { return ow_mix(tone, 0x0c0a1cU, ow_dark * 80U / 230U); }

/* Warm light from the lamp, fading with the square of the distance. */
static void ow_glow(int cx, int cy, int radius) {
    for (int y = cy - radius; y <= cy + radius; y++)
        for (int x = cx - radius; x <= cx + radius; x++) {
            int d = (x - cx) * (x - cx) + (y - cy) * (y - cy), r = radius * radius;
            if (d < r && (u32)x < OW_W && (u32)y < OW_H)
                ow_still[y * OW_W + x] =
                    ow_mix(ow_still[y * OW_W + x], 0xffb45cU, (u32)((r - d) * 110 / r));
        }
}

static void ow_outside(u32 top, u32 low) {
    int night = ow_dark > 100U;
    for (int y = OW_VIEW_Y; y < OW_SILL; y++)
        ow_box(ow_still, OW_VIEW_X, y, OW_VIEW_W, 1,
               ow_mix(top, low, (u32)(y - OW_VIEW_Y) * 256U / (OW_SILL - OW_VIEW_Y)), 256U);
    /* A thin moon at night. */
    if (ow_dark > 150U)
        for (int y = -5; y <= 5; y++)
            for (int x = -5; x <= 5; x++)
                if (x * x + y * y <= 26 && (x - 3) * (x - 3) + (y + 1) * (y + 1) > 22)
                    ow_put(ow_still, 222 + x, 24 + y, 0xf2ecc8U);
    /* Far roofs, then nearer ones, with their windows. */
    for (u32 layer = 0U; layer < 2U; layer++) {
        u32 wall = ow_mix(low, 0x131228U, layer ? 205U : 125U);
        int x = OW_VIEW_X;
        for (u32 i = 0U; x < OW_VIEW_X + OW_VIEW_W; i++) {
            u32 n = ow_noise(i + layer * 77U + 5U);
            int wide = 9 + (int)(n % 9U);
            int roof = (layer ? 66 : 44) + (int)((n >> 8) % 20U);
            ow_box(ow_still, x, roof, wide, OW_SILL - roof, wall, 256U);
            if (n & 0x10000U) ow_box(ow_still, x + wide / 2, roof - 4, 1, 4, wall, 256U);
            for (int wy = roof + 3; wy < OW_SILL - 2; wy += 5)
                for (int wx = x + 2; wx + 2 < x + wide; wx += 4) {
                    u32 m = ow_noise((u32)(wx * 211 + wy) + layer);
                    u32 glass = night ? (m % 100U < 34U ? (layer ? 0xffd27aU : 0xc79a72U) : 0U)
                                      : (m % 3U ? 0U : ow_mix(wall, low, 120U));
                    if (glass) ow_box(ow_still, wx, wy, 2, 2, glass, 256U);
                }
            x += wide + (int)((n >> 20) % 2U);
        }
    }
    /* The sign's board; its letters are the moving part's. */
    ow_box(ow_still, 160, 40, 29, 13, 0x1a1226U, 256U);
    ow_box(ow_still, 173, 53, 2, 13, 0x1a1226U, 256U);
}

static __attribute__((noinline, minsize)) void ow_make_still(u32 minute) {
    u32 i = 0U, share, top, low;
    while (ow_day[i + 1U].minute <= minute) i++;
    share = (minute - ow_day[i].minute) * 256U / (u32)(ow_day[i + 1U].minute - ow_day[i].minute);
    top = ow_mix(ow_day[i].top, ow_day[i + 1U].top, share);
    low = ow_mix(ow_day[i].low, ow_day[i + 1U].low, share);
    ow_dark = (ow_day[i].dark * (256U - share) + ow_day[i + 1U].dark * share) >> 8;

    /* The wall, papered in faint stripes, and the floor of the picture. */
    for (int x = 0; x < OW_W; x++)
        ow_box(ow_still, x, 0, 1, OW_H, ow_room(x % 12 < 2 ? 0x7c5a62U : 0x8a6670U), 256U);
    ow_outside(top, low);

    /* A shelf with books under the sill, and the desk. */
    ow_box(ow_still, 0, 136, OW_W, 24, ow_room(0x8a5a3cU), 256U);
    ow_box(ow_still, 0, 136, OW_W, 2, ow_room(0xb98058U), 256U);
    static const u32 spine[] = {0x4f7a8a, 0xc0604e, 0xd9b25a, 0x6a8f5a, 0x8a6aa8};
    for (int b = 0, x = 158; b < 7; b++) {
        u32 n = ow_noise((u32)b + 40U);
        int wide = 3 + (int)(n % 3U), high = 12 + (int)((n >> 8) % 9U);
        ow_box(ow_still, x, 136 - high, wide, high, ow_room(spine[n % 5U]), 256U);
        ow_box(ow_still, x, 138 - high, wide, 1, ow_room(0xf0e0c0U), 256U);
        x += wide + 1;
    }
    /* The lamp: its light first, so that it lies on wall, books and desk. */
    if (ow_dark > 100U) ow_glow(219, 124, 34);
    u32 shade = ow_dark > 100U ? 0xffcf7aU : ow_room(0xc85a4aU);
    for (int row = 0; row < 8; row++)
        ow_box(ow_still, 213 - row / 2, 116 + row, 13 + row, 1, shade, 256U);
    ow_box(ow_still, 218, 124, 3, 11, ow_room(0x3c3040U), 256U);
    ow_box(ow_still, 213, 134, 13, 2, ow_room(0x3c3040U), 256U);
    ow_still_for = minute / 10U;
}

static void ow_owl(u32 *to, u32 tick) {
    const int x = 205, y = OW_SILL - 22;
    u32 body = ow_near(0xa87752U), back = ow_near(0x7a5238U), belly = ow_near(0xe8cfa8U);
    /* Body as a rounded stack of rows: half widths from the ears down. */
    static const u8 half[22] = {0, 0, 6, 8, 9, 9, 9, 9, 8, 8, 9, 9, 10, 10, 10, 10, 10, 9, 9, 8, 6, 4};
    for (int row = 2; row < 22; row++)
        ow_box(to, x + 10 - half[row], y + row, 2 * half[row], 1, row < 11 ? body : back, 256U);
    ow_box(to, x + 2, y, 2, 3, back, 256U);
    ow_box(to, x + 4, y + 1, 2, 2, back, 256U);
    ow_box(to, x + 16, y, 2, 3, back, 256U);
    ow_box(to, x + 14, y + 1, 2, 2, back, 256U);
    for (int row = 12; row < 21; row++) {
        int wide = row < 14 || row > 18 ? 4 : 6;
        ow_box(to, x + 10 - wide, y + row, 2 * wide, 1, belly, 256U);
        if (row & 1)
            for (int dot = x + 11 - wide; dot < x + 9 + wide; dot += 3)
                ow_put(to, dot + (row / 2 & 1), y + row, body);
    }
    /* Awake at night, with a blink now and then; asleep by day. */
    int shut = ow_dark <= 100U || tick % 47U < 2U || (tick % 131U - 60U) < 1U;
    for (int eye = 0; eye < 2; eye++) {
        int ex = x + 3 + eye * 8;
        ow_box(to, ex, y + 4, 6, 6, belly, 256U);
        if (shut) {
            ow_box(to, ex + 1, y + 7, 4, 1, back, 256U);
        } else {
            ow_box(to, ex + 1, y + 5, 4, 4, ow_dark > 100U ? 0xffc94aU : belly, 256U);
            ow_box(to, ex + 2, y + 6, 2, 2, 0x1a1018U, 256U);
        }
    }
    ow_box(to, x + 9, y + 9, 2, 3, ow_near(0xf0a23cU), 256U);
    ow_box(to, x + 5, y + 21, 3, 1, ow_near(0xf0a23cU), 256U);
    ow_box(to, x + 12, y + 21, 3, 1, ow_near(0xf0a23cU), 256U);
}

/* What stands in front of the rain: the window's wood, the sill and what is
 * on it. */
static void ow_front(u32 *to, u32 tick) {
    u32 wood = ow_room(0xd8b890U), shadow = ow_room(0x9a7458U);
    ow_box(to, OW_VIEW_X, OW_VIEW_Y, OW_VIEW_W, 3, wood, 256U);
    ow_box(to, OW_VIEW_X, OW_VIEW_Y, 3, OW_SILL - OW_VIEW_Y, wood, 256U);
    ow_box(to, OW_VIEW_X + OW_VIEW_W - 3, OW_VIEW_Y, 3, OW_SILL - OW_VIEW_Y, wood, 256U);
    ow_box(to, OW_VIEW_X + 40, OW_VIEW_Y, 2, OW_SILL - OW_VIEW_Y, wood, 256U);
    ow_box(to, OW_VIEW_X, 56, OW_VIEW_W, 2, wood, 256U);
    ow_box(to, 151, OW_SILL, 89, 4, wood, 256U);
    ow_box(to, 151, OW_SILL + 4, 89, 2, shadow, 256U);
    /* The mug. */
    ow_box(to, 160, OW_SILL - 11, 11, 11, ow_near(0x4f8a9aU), 256U);
    ow_box(to, 160, OW_SILL - 11, 11, 1, ow_near(0x3a2420U), 256U);
    ow_box(to, 171, OW_SILL - 9, 3, 1, ow_near(0x4f8a9aU), 256U);
    ow_box(to, 173, OW_SILL - 8, 1, 4, ow_near(0x4f8a9aU), 256U);
    ow_box(to, 171, OW_SILL - 4, 3, 1, ow_near(0x4f8a9aU), 256U);
    ow_box(to, 163, OW_SILL - 7, 5, 2, ow_near(0xf0e0c0U), 256U);
    /* The plant: leaves in a clay pot. */
    for (u32 leaf = 0U; leaf < 22U; leaf++) {
        u32 n = ow_noise(leaf + 9U);
        int x = 180 + (int)(n % 11U), y = OW_SILL - 20 + (int)((n >> 8) % 12U);
        ow_box(to, x, y, 3, 2, ow_near(n & 0x10000U ? 0x5f9b56U : 0x3b7244U), 256U);
    }
    ow_box(to, 181, OW_SILL - 9, 11, 3, ow_near(0xc8704aU), 256U);
    ow_box(to, 182, OW_SILL - 6, 9, 6, ow_near(0xa85a3cU), 256U);
    ow_owl(to, tick);
}

/* The sign, the rain, the glass's beads, the front and the steam. */
static void ow_alive(u32 *to, u32 tick) {
    /* The neon sign: mostly on, with a stutter. */
    u32 phase = tick % 46U;
    int lit = !(phase == 30U || phase == 32U || phase > 40U);
    u32 neon = lit ? 0xff5fa2U : 0x6a3458U;
    static const u8 word[4][5] = {{7, 4, 4, 4, 7}, {2, 5, 7, 5, 5}, {7, 4, 6, 4, 4}, {7, 4, 6, 4, 7}};
    if (lit) ow_box(to, 159, 39, 31, 15, 0xff5fa2U, 36U);
    for (int letter = 0; letter < 4; letter++)
        for (int row = 0; row < 5; row++)
            for (int i = 0; i < 3; i++)
                if (word[letter][row] >> (2 - i) & 1)
                    ow_put(to, 163 + letter * 6 + i, 44 + row, neon);
    /* The rain: two depths, falling at a slant. */
    for (u32 drop = 0U; drop < 64U; drop++) {
        u32 n = ow_noise(drop + 1U), near = drop & 1U;
        u32 span = OW_SILL - OW_VIEW_Y, speed = near ? 9U : 5U;
        int y = OW_VIEW_Y + (int)(((n >> 7) + tick * speed) % span);
        int x = OW_VIEW_X + (int)((n + (u32)y / 4U * (OW_VIEW_W - 1U)) % OW_VIEW_W);
        for (int i = 0; i < (near ? 5 : 3) && y + i < OW_SILL; i++) {
            u32 *at = to + (y + i) * OW_W + (x - i / 3 < OW_VIEW_X ? OW_VIEW_X : x - i / 3);
            *at = ow_mix(*at, 0xd8e8ffU, near ? 120U : 70U);
        }
    }
    /* Beads that run down the pane, waiting on the way. */
    for (u32 bead = 0U; bead < 7U; bead++) {
        u32 n = ow_noise(bead + 90U), slow = 3U + (n >> 20) % 4U;
        int y = OW_VIEW_Y + 4 + (int)(((n >> 5) + (tick + (n & 15U)) / slow) % 90U);
        int x = OW_VIEW_X + 5 + (int)(n % (OW_VIEW_W - 10));
        ow_put(to, x, y, 0xe8f4ffU);
        ow_put(to, x, y + 1, 0x9ab8e0U);
    }
    ow_front(to, tick);
    /* Steam: two threads that sway as they rise. */
    static const signed char sway[8] = {0, 1, 2, 1, 0, -1, -2, -1};
    for (u32 thread = 0U; thread < 2U; thread++)
        for (int i = 0; i < 17; i++) {
            int y = OW_SILL - 13 - i;
            int x = 163 + (int)thread * 4 + sway[((u32)i + tick / 2U + thread * 3U) / 2U & 7U] * i / 14;
            u32 *at = to + y * OW_W + x;
            if (((u32)i + 40U - tick / 2U) % 9U < 6U) {
                *at = ow_mix(*at, 0xffffffU, (u32)(230 - i * 11));
                if (i < 9) at[1] = ow_mix(at[1], 0xffffffU, (u32)(110 - i * 10));
            }
        }
}

/* The whole room. */
static void ow_scene(u32 *to, u32 minute, u32 tick) {
    if (ow_still_for != minute / 10U) ow_make_still(minute / 10U * 10U);
    for (u32 i = 0U; i < OW_W * OW_H; i++) to[i] = ow_still[i];
    ow_alive(to, tick);
}

/* Only the window again. A change of light waits for the next whole frame. */
static void ow_scene_window(u32 *to, u32 minute, u32 tick) {
    if (ow_still_for != minute / 10U) return;
    for (int y = OW_VIEW_Y; y < OW_SILL; y++)
        for (int x = OW_VIEW_X; x < OW_VIEW_X + OW_VIEW_W; x++)
            to[y * OW_W + x] = ow_still[y * OW_W + x];
    ow_alive(to, tick);
}
