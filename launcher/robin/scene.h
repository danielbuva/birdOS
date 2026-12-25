/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Robin's garden: a cottage, a tree, two hills, a pond and a robin on a post,
 * through four seasons. Everything is worked out from the numbers here, in
 * whole numbers, and only the season in use is ever drawn: there is no picture
 * file and nothing to load for the other three. */

#define RW 720
#define RH 480
#define RB_PANEL_X 12
#define RB_PANEL_Y 12
#define RB_PANEL_W 392
#define RB_PANEL_H 456

enum { RB_WINTER, RB_SPRING, RB_SUMMER, RB_AUTUMN };

static const struct rb_colors {
    u32 sky_top, sky_low, sun, far, near, ground, path, water, trunk;
    u32 leaf[4];
    u32 panel, accent;
} rb_colors[4] = {
    /* winter: an early blue night over snow */
    {0x0b1430, 0x3b4a78, 0xf2eed8, 0x55689a, 0x9fb2d6, 0xdde7f7, 0xb9c8e6, 0x6f86b8, 0x35262c,
     {0xf4f8ff, 0xdfe8fb, 0xc3d2f0, 0xffffff}, 0x141a30, 0xffc978},
    /* spring: a clear morning */
    {0x6fb4e8, 0xd9f0f6, 0xfff3b8, 0x8fc5a0, 0x74b466, 0x8fca6c, 0xd9c49a, 0x86c4dc, 0x6a4636,
     {0xffc1d6, 0xff9fc0, 0xffe0ea, 0x8fd070}, 0x20302a, 0xffb3c9},
    /* summer: a long golden evening */
    {0x4a4a8c, 0xffb46a, 0xfff0a0, 0x8a6a78, 0x4e7a48, 0x5f8a42, 0xc89a62, 0xd9906a, 0x5a3a2c,
     {0x3f7a3a, 0x55933f, 0x2f6434, 0x7cab46}, 0x2a1e2c, 0xffd36a},
    /* autumn: a low afternoon */
    {0x7a86b0, 0xf2c493, 0xffe2a0, 0xa9785c, 0x9a6a34, 0xab8040, 0xd2a86c, 0x8d93a8, 0x4e3024,
     {0xe8702a, 0xc9451f, 0xf4a82c, 0xa63a22}, 0x2b1b18, 0xffac54},
};

static u32 rb_bg[RW * RH] __attribute__((aligned(16)));
static u32 *rb_to = rb_bg;

static inline u32 rb_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static void rb_dot(int x, int y, u32 tone, u32 share) {
    if ((u32)x >= RW || (u32)y >= RH) return;
    u32 *at = rb_to + y * RW + x;
    *at = share >= 256U ? tone : rb_mix(*at, tone, share);
}

/* One row from x0 to x1, both in 1/16 of a pixel, its ends blended. */
static void rb_run(int y, int x0, int x1, u32 tone, u32 share) {
    if ((u32)y >= RH) return;
    if (x0 < 0) x0 = 0;
    if (x1 > RW * 16) x1 = RW * 16;
    if (x0 >= x1) return;
    int a = x0 >> 4, b = x1 >> 4;
    if (a == b) {
        rb_dot(a, y, tone, share * (u32)(x1 - x0) >> 4);
        return;
    }
    if (x0 & 15) rb_dot(a, y, tone, share * (u32)(16 - (x0 & 15)) >> 4), a++;
    u32 *out = rb_to + y * RW;
    typedef u32 rb_four __attribute__((vector_size(16), aligned(4), may_alias));
    int x = a;
    if (share >= 256U) {
        rb_four v = {tone, tone, tone, tone};
        for (; x + 4 <= b; x += 4) *(rb_four *)(out + x) = v;
        for (; x < b; x++) out[x] = tone;
    } else {
        u32 keep = 256U - share, rb = (tone & 0xff00ffU) * share, g = (tone & 0x00ff00U) * share;
        for (; x + 4 <= b; x += 4) {
            rb_four under = *(const rb_four *)(out + x);
            rb_four r = ((under & 0xff00ffU) * keep + rb) >> 8 & 0xff00ffU;
            rb_four green = ((under & 0x00ff00U) * keep + g) >> 8 & 0x00ff00U;
            *(rb_four *)(out + x) = r | green;
        }
        for (; x < b; x++) out[x] = rb_mix(out[x], tone, share);
    }
    if (x1 & 15) rb_dot(b, y, tone, share * (u32)(x1 & 15) >> 4);
}

static void rb_rect(int x0, int y0, int x1, int y1, u32 tone, u32 share) {
    for (int y = y0; y < y1; y++) rb_run(y, x0 * 16, x1 * 16, tone, share);
}

static u32 rb_root(u32 n) {
#if defined(__clang__)
    /* Oval distances fit the exact float integer domain; correct the
     * rounded hardware square root to the original integer floor. */
    if (n <= 0xffffffU) {
        u32 q = (u32)__builtin_elementwise_sqrt((float)n);
        if (q * q > n) q--;
        if ((q + 1U) * (q + 1U) <= n) q++;
        return q;
    }
#endif
    u32 r = 0U, bit = 1U << 30;
    while (bit > n) bit >>= 2;
    for (; bit; bit >>= 2) {
        if (n >= r + bit) n -= r + bit, r = (r >> 1) + bit;
        else r >>= 1;
    }
    return r;
}

/* An ellipse with its middle at cx, cy. */
static void rb_oval(int cx, int cy, int rx, int ry, u32 tone, u32 share) {
    if (rx <= 0 || ry <= 0) return;
    for (int y = -ry; y < 0; y++) {
        int d = 2 * y + 1; /* twice the row's middle */
        u32 left = (u32)(4 * ry * ry - d * d);
        /* half the width in 1/16: 16 rx sqrt(1 - (y/ry)^2) */
        int half = (int)(rb_root(left * 64U) * (u32)rx / (u32)ry);
        rb_run(cy + y, cx * 16 - half, cx * 16 + half, tone, share);
        rb_run(cy - y - 1, cx * 16 - half, cx * 16 + half, tone, share);
    }
}

static void rb_disc(int cx, int cy, int r, u32 tone, u32 share) { rb_oval(cx, cy, r, r, tone, share); }

/* A line that thins from one end to the other. */
static void rb_limb(int x0, int y0, int x1, int y1, int w0, int w1, u32 tone) {
    int dx = x1 - x0, dy = y1 - y0;
    int steps = (dx < 0 ? -dx : dx) + (dy < 0 ? -dy : dy);
    if (!steps) steps = 1;
    /* A thick line needs fewer discs for a smooth edge: step with the width. */
    for (int i = 0, r; i <= steps; i += 2 + r / 4) {
        r = w0 + (w1 - w0) * i / steps;
        rb_disc(x0 + dx * i / steps, y0 + dy * i / steps, r < 1 ? 1 : r, tone, 256U);
    }
}

static u32 rb_hash(u32 n) {
    n = (n ^ 61U) ^ (n >> 16);
    n *= 9U;
    n ^= n >> 4;
    n *= 0x27d4eb2dU;
    return n ^ (n >> 15);
}

/* The top of a hill at x: a few broad bumps. */
static int rb_bump(int x, int middle, int half, int height) {
    int d = x - middle;
    if (d < 0) d = -d;
    if (d >= half) return 0;
    int t = (half - d) * 256 / half;
    return height * (t * t * (768 - 2 * t) >> 16) >> 8;
}

static void rb_land(int base, int m1, int h1, int m2, int h2, u32 top, u32 bottom) {
    static u16 line[RW];
    int high = RH, low = 0;
    for (int x = 0; x < RW; x++) {
        int y = base - rb_bump(x, m1, 340, h1) - rb_bump(x, m2, 260, h2);
        line[x] = (u16)y;
        if (y < high) high = y;
        if (y > low) low = y;
    }
    for (int y = high; y < RH; y++) {
        u32 tone = rb_mix(top, bottom, (u32)(y - high) * 256U / (u32)(RH - high));
        u32 *out = rb_to + y * RW;
        if (y >= low) /* below every bump: the whole row */
            for (int x = 0; x < RW; x++) out[x] = tone;
        else {
            typedef short rb_short4 __attribute__((vector_size(8), aligned(2), may_alias));
            typedef int rb_int4 __attribute__((vector_size(16)));
            typedef u32 rb_four __attribute__((vector_size(16), aligned(4), may_alias));
            rb_short4 row = {(short)y, (short)y, (short)y, (short)y};
            rb_four color = {tone, tone, tone, tone};
            for (int x = 0; x < RW; x += 4) {
                rb_short4 height = *(const rb_short4 *)(line + x);
                rb_four cover = (rb_four)__builtin_convertvector(row >= height, rb_int4);
                rb_four under = *(const rb_four *)(out + x);
                *(rb_four *)(out + x) = (color & cover) | (under & ~cover);
            }
        }
    }
}

static void rb_glow(int cx, int cy, int r, u32 tone, u32 share) {
    for (int i = 4; i >= 1; i--) rb_disc(cx, cy, r * i / 4, tone, share / 4U);
}

/* Where leaves or blossom sit on the crown: inside an oval. */
static void rb_cluster(u32 seed, int cx, int cy, int rx, int ry, int count, int size,
                       const u32 *tones, u32 ntones) {
    for (int i = 0; i < count; i++) {
        u32 h = rb_hash(seed + (u32)i * 7U);
        int x = (int)(h % (u32)(2 * rx)) - rx, y = (int)((h >> 9) % (u32)(2 * ry)) - ry;
        if (x * x * ry * ry + y * y * rx * rx > rx * rx * ry * ry) continue;
        rb_disc(cx + x, cy + y, size - (int)((h >> 20) % 3U), tones[(h >> 24) % ntones], 256U);
    }
}

/* The lights of the winter holidays: a sagging wire with warm bulbs. */
static void rb_lights(int x0, int y0, int x1, int y1, int sag, int bulbs) {
    static const u32 tone[4] = {0xffd27a, 0xff9a6a, 0xfff0c0, 0x9fe3c0};
    int px = x0, py = y0;
    for (int i = 1; i <= bulbs * 4; i++) {
        int n = bulbs * 4;
        int x = x0 + (x1 - x0) * i / n;
        int y = y0 + (y1 - y0) * i / n + 4 * sag * i * (n - i) / (n * n);
        rb_limb(px, py, x, y, 1, 1, 0x241a26);
        px = x, py = y;
        if (i % 4 == 2) {
            u32 c = tone[(u32)(i / 4) % 4U];
            rb_glow(x, y + 5, 13, c, 190U);
            rb_oval(x, y + 5, 3, 4, c, 256U);
        }
    }
}

static void rb_tree(int season, int lights) {
    const struct rb_colors *c = &rb_colors[season];
    static const short branch[][6] = {
        {646, 390, 640, 250, 17, 11},  {640, 268, 590, 190, 10, 4},  {641, 250, 668, 168, 10, 4},
        {642, 300, 700, 236, 8, 3},    {612, 224, 566, 214, 5, 2},   {604, 212, 600, 148, 5, 2},
        {660, 196, 624, 130, 5, 2},    {668, 176, 708, 132, 4, 2},   {680, 254, 712, 250, 4, 2},
        {641, 250, 636, 174, 6, 2},
    };
    if (season != RB_WINTER) {
        /* the shade of the crown, behind the branches */
        u32 shade = rb_mix(c->leaf[season == RB_SPRING ? 1 : 2], c->sky_low, 70U);
        rb_oval(644, 182, 90, 74, shade, 200U);
        rb_oval(590, 208, 46, 38, shade, 200U);
    }
    for (u32 i = 0U; i < sizeof(branch) / sizeof(branch[0]); i++) {
        const short *b = branch[i];
        rb_limb(b[0], b[1], b[2], b[3], b[4], b[5], c->trunk);
    }
    /* roots, and what has gathered at the foot */
    rb_limb(646, 386, 618, 402, 10, 3, c->trunk);
    rb_limb(648, 386, 678, 400, 10, 3, c->trunk);
    rb_oval(648, 404, 40, 7, c->ground, 256U);
    if (season == RB_WINTER) {
        /* snow lying along the branches */
        for (u32 i = 1U; i < sizeof(branch) / sizeof(branch[0]); i++) {
            const short *b = branch[i];
            rb_limb(b[0], b[1] - b[4], b[2], b[3] - b[5] - 1, b[4] / 3 + 1, 1, c->leaf[1]);
        }
    } else {
        u32 tones = season == RB_SUMMER ? 4U : 3U;
        int spring = season == RB_SPRING;
        rb_cluster(11U, 648, 168, 82, 66, 150, spring ? 9 : 14, c->leaf, tones);
        rb_cluster(91U, 588, 196, 48, 38, 60, spring ? 8 : 12, c->leaf, tones);
        rb_cluster(47U, 704, 220, 36, 34, 40, spring ? 8 : 12, c->leaf, tones);
        if (spring) rb_cluster(5U, 640, 180, 90, 70, 60, 4, c->leaf + 3, 1U);
    }
    if (lights) {
        rb_lights(566, 212, 662, 170, 30, 7);
        rb_lights(596, 160, 712, 210, 34, 8);
        rb_lights(612, 266, 706, 244, 22, 5);
    }
}

static void rb_cottage(int season, int lights) {
    const struct rb_colors *c = &rb_colors[season];
    int cold = season == RB_WINTER;
    u32 wall = cold ? 0x5b4a62 : season == RB_SPRING ? 0xf1e2c6 : season == RB_SUMMER ? 0xd8a98a : 0xc99772;
    u32 roof = cold ? 0x3a2b44 : season == RB_SPRING ? 0xb5574e : season == RB_SUMMER ? 0x8c3f44 : 0x7c3a2a;
    u32 window = cold || season == RB_AUTUMN || lights ? 0xffc86e : season == RB_SUMMER ? 0xffe2a0 : 0x8fb8d0;
    rb_rect(506, 262, 522, 300, roof, 256U);                  /* chimney */
    rb_rect(442, 312, 538, 366, wall, 256U);
    for (int y = 272; y < 314; y++)                             /* roof */
        rb_run(y, (490 - (y - 270) * 60 / 42) * 16, (490 + (y - 270) * 60 / 42) * 16, roof, 256U);
    if (cold) {
        rb_limb(431, 312, 490, 268, 3, 4, c->leaf[0]);
        rb_limb(490, 268, 549, 312, 4, 3, c->leaf[0]);
        rb_oval(514, 262, 11, 5, c->leaf[0], 256U);
    }
    if (season != RB_SUMMER)                                    /* smoke */
        for (int i = 0; i < 5; i++)
            rb_disc(516 + i * 6 + i * i, 250 - i * 13, 6 + i * 2, 0xe8e8f0, 90U - (u32)i * 14U);
    if (window == 0xffc86e) rb_glow(467, 336, 44, 0xffb050, 120U);
    rb_rect(454, 324, 480, 348, 0x3a2630, 256U);
    rb_rect(456, 326, 466, 335, window, 256U);
    rb_rect(468, 326, 478, 335, window, 256U);
    rb_rect(456, 337, 466, 346, window, 256U);
    rb_rect(468, 337, 478, 346, window, 256U);
    rb_rect(498, 330, 520, 366, 0x4a2c2c, 256U);                /* door */
    rb_disc(509, 330, 11, 0x4a2c2c, 256U);
    rb_disc(515, 347, 2, 0xffd27a, 256U);
    if (lights) rb_lights(432, 314, 548, 314, 9, 9);
}

/* The robin, on its post. Its eye is at RB_EYE_X, RB_EYE_Y. */
#define RB_EYE_X 492
#define RB_EYE_Y 372
static void rb_robin(int season) {
    const struct rb_colors *c = &rb_colors[season];
    u32 back = 0x6e5240, breast = 0xe2622c, belly = 0xece0d0, dark = 0x3c2c24;
    /* post and rail */
    rb_rect(466, 420, 486, 480, 0x5a4032, 256U);
    rb_rect(466, 420, 471, 480, 0x78583f, 256U);
    rb_rect(486, 440, 720, 449, 0x5a4032, 256U);
    rb_rect(600, 430, 612, 480, 0x5a4032, 256U);
    rb_rect(694, 430, 706, 480, 0x5a4032, 256U);
    if (season == RB_WINTER) {
        rb_oval(476, 420, 14, 5, c->leaf[0], 256U);
        rb_rect(486, 437, 720, 441, c->leaf[0], 256U);
        rb_oval(606, 430, 9, 4, c->leaf[0], 256U);
        rb_oval(700, 430, 9, 4, c->leaf[0], 256U);
    }
    rb_limb(470, 404, 438, 418, 8, 3, dark);                   /* tail */
    rb_limb(474, 410, 474, 421, 1, 1, dark);                   /* legs */
    rb_limb(486, 409, 489, 421, 1, 1, dark);
    rb_oval(478, 395, 24, 19, back, 256U);                     /* body */
    rb_oval(484, 377, 17, 16, back, 256U);                     /* head */
    rb_oval(489, 398, 16, 16, breast, 256U);
    rb_oval(492, 383, 11, 11, breast, 256U);
    rb_oval(486, 408, 12, 7, belly, 256U);
    rb_oval(470, 394, 16, 10, 0x55402f, 256U);                 /* wing */
    rb_limb(466, 398, 446, 408, 5, 1, 0x55402f);
    rb_limb(464, 392, 482, 396, 1, 1, 0x9a7c62);
    for (int i = 0; i < 6; i++)                                 /* bill */
        rb_run(373 + i, 499 * 16, (511 - (i < 3 ? (2 - i) * 3 : (i - 3) * 4)) * 16, 0x3a2a20, 256U);
    rb_disc(RB_EYE_X, RB_EYE_Y, 4, 0x140c0a, 256U);
    rb_dot(RB_EYE_X, RB_EYE_Y - 2, 0xffffff, 256U);
    rb_dot(RB_EYE_X + 1, RB_EYE_Y - 2, 0xffffff, 256U);
}

/* The whole garden for one season, and the list's card over it. */
static __attribute__((noinline, minsize)) void rb_paint(int season, int lights) {
    const struct rb_colors *c = &rb_colors[season];
    rb_to = rb_bg;
    for (int y = 0; y < 360; y++)
        rb_run(y, 0, RW * 16, rb_mix(c->sky_top, c->sky_low, (u32)y * 256U / 360U), 256U);
    if (season == RB_WINTER) {
        for (u32 i = 0U; i < 70U; i++) {                        /* stars */
            u32 h = rb_hash(i + 900U);
            rb_dot((int)(h % RW), (int)((h >> 12) % 230U), 0xffffff, 90U + (h >> 24) % 160U);
        }
        rb_glow(456, 76, 50, c->sun, 70U);                      /* a thin moon */
        rb_disc(456, 76, 24, c->sun, 256U);
        rb_disc(467, 68, 21, rb_mix(c->sky_top, c->sky_low, 54U), 256U);
    } else {
        int y = season == RB_SPRING ? 92 : season == RB_SUMMER ? 222 : 150;
        rb_glow(462, y, 96, c->sun, 130U);
        rb_disc(462, y, season == RB_SUMMER ? 40 : 30, c->sun, 256U);
        u32 cloud = season == RB_SPRING ? 0xffffff : season == RB_SUMMER ? 0xffcf9a : 0xf8dcc0;
        static const short puff[][4] = {{520, 112, 44, 14}, {546, 102, 26, 18}, {578, 116, 34, 11}};
        for (u32 i = 0U; i < 3U; i++) rb_oval(puff[i][0], puff[i][1], puff[i][2], puff[i][3], cloud, 170U);
    }
    rb_land(342, 120, 92, 520, 58, c->far, rb_mix(c->far, c->sky_low, 90U));
    rb_land(384, 330, 46, 700, 70, c->near, rb_mix(c->near, c->ground, 160U));
    rb_cottage(season, lights);
    rb_land(392, 30, 20, 640, 26, c->ground, rb_mix(c->ground, c->near, 110U));
    for (int i = 0; i < 40; i++)                                /* path from the door */
        rb_oval(509 + i * i / 22, 368 + i * 3, 10 + i / 2, 4 + i / 8, c->path, 110U);
    rb_oval(598, 424, 66, 14, rb_mix(c->water, 0x000000, 40U), 256U); /* pond, frozen in winter */
    rb_oval(598, 426, 60, 11, c->water, 256U);
    rb_run(422, 566 * 16, 610 * 16, 0xffffff, season == RB_WINTER ? 170U : 90U);
    rb_run(429, 592 * 16, 634 * 16, 0xffffff, 80U);
    rb_tree(season, lights);
    for (int i = 0; i < 90; i++) {                              /* what lies on the ground */
        u32 h = rb_hash((u32)i + 300U);
        int x = 410 + (int)(h % 310U), y = 376 + (int)((h >> 11) % 100U);
        if (season == RB_SPRING) {
            rb_limb(x, y, x, y + 5, 1, 1, 0x3f8a44);
            rb_disc(x, y, 3, i & 1 ? 0xfff2f6 : 0xffd83c, 256U);
        } else if (season == RB_AUTUMN) {
            rb_oval(x, y, 4, 2, c->leaf[(h >> 24) % 4U], 256U);
        } else if (season == RB_SUMMER) {
            rb_limb(x, y, x - 2, y - 7, 1, 1, 0x3c6a30);
            rb_limb(x, y, x + 3, y - 6, 1, 1, 0x3c6a30);
        } else if (i < 30) {
            rb_dot(x, y, 0xffffff, 256U);
        }
    }
    rb_robin(season);
    /* the card the list stands on */
    for (int y = 0; y < RB_PANEL_H; y++) {
        int edge = y < 14 ? 14 - y : y >= RB_PANEL_H - 14 ? y - (RB_PANEL_H - 15) : 0;
        int in = 0;
        while (edge && (14 - in) * (14 - in) + edge * edge > 14 * 14 + 14) in++;
        rb_run(RB_PANEL_Y + y, (RB_PANEL_X + in) * 16, (RB_PANEL_X + RB_PANEL_W - in) * 16,
               c->panel, 224U);
    }
}
