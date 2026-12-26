/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Raven's house: a doll's house cut open at night, its rooms, the portraits and
 * the few things that move. Drawn by code and by the small letter pictures
 * below on 240x160 pixels, our own, with no picture to load. */

#define RV_W 240
#define RV_H 160

static u32 rv_still[RV_W * RV_H]; /* everything that holds still */
static u32 rv_frame[RV_W * RV_H]; /* that and what moves */
static u32 rv_dim;                /* how far what is drawn now is in the dark */

#define RV_NIGHT 0x0b0a1aU

static u32 rv_mix(u32 a, u32 b, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((a & 0xff00ffU) * keep + (b & 0xff00ffU) * share) >> 8;
    u32 g = ((a & 0x00ff00U) * keep + (b & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static u32 rv_noise(u32 a) {
    u32 h = a * 0x9e3779b1U;
    h ^= h >> 15;
    h *= 0x2c1b3c6dU;
    return h ^ h >> 13;
}

static void rv_put(u32 *to, int x, int y, u32 tone) {
    if ((u32)x < RV_W && (u32)y < RV_H)
        to[y * RV_W + x] = rv_dim ? rv_mix(tone, RV_NIGHT, rv_dim) : tone;
}

static void rv_box(u32 *to, int x, int y, int w, int h, u32 tone, u32 share) {
    if (rv_dim) tone = rv_mix(tone, RV_NIGHT, rv_dim);
    for (int row = y < 0 ? 0 : y; row < y + h && row < RV_H; row++)
        for (int column = x < 0 ? 0 : x; column < x + w && column < RV_W; column++) {
            u32 *at = to + row * RV_W + column;
            *at = share >= 256U ? tone : rv_mix(*at, tone, share);
        }
}

/* A flat oval. */
static void rv_oval(u32 *to, int cx, int cy, int rx, int ry, u32 tone, u32 share) {
    for (int y = -ry; y <= ry; y++) {
        int half = 0;
        while ((half + 1) * (half + 1) * ry * ry + y * y * rx * rx <= rx * rx * ry * ry + rx * ry)
            half++;
        rv_box(to, cx - half, cy + y, 2 * half + 1, 1, tone, share);
    }
}

/* Light, fading with the square of the distance, kept inside a box. */
static void rv_glow(u32 *to, int cx, int cy, int radius, u32 tone, u32 most, int x0, int y0,
                    int x1, int y1) {
    for (int y = cy - radius < y0 ? y0 : cy - radius; y <= cy + radius && y < y1; y++)
        for (int x = cx - radius < x0 ? x0 : cx - radius; x <= cx + radius && x < x1; x++) {
            int d = (x - cx) * (x - cx) + (y - cy) * (y - cy), r = radius * radius;
            if (d < r && (u32)x < RV_W && (u32)y < RV_H)
                to[y * RV_W + x] = rv_mix(to[y * RV_W + x], tone, (u32)(r - d) * most / (u32)r);
        }
}

/* ---- letter pictures ---- */

/* One letter a point; a space or '.' lets through what is behind. */
static u32 rv_colour(char c) {
    switch (c) {
    case 'k': return 0x140f18U; /* outline */
    case 'w': return 0xf2ead8U; /* white */
    case 'W': return 0xa9a3b0U; /* grey */
    case 'r': return 0xb4403cU;
    case 'R': return 0x6e2430U;
    case 'o': return 0xe08a3cU;
    case 'y': return 0xf2c65aU;
    case 'b': return 0x8a5a36U; /* wood */
    case 'B': return 0x553420U;
    case 'g': return 0x5e8a58U;
    case 'G': return 0x2f5440U;
    case 'u': return 0x4f7aa8U;
    case 'U': return 0x2c4870U;
    case 'p': return 0x8a68a8U;
    case 'i': return 0x3c3846U; /* iron */
    case 'm': return 0xc9a24aU; /* brass */
    default: return 0U;
    }
}

static __attribute__((noinline)) void rv_picture(u32 *to, int x, int y,
                                                  const char *const *rows, u32 count) {
    for (u32 row = 0U; row < count; row++)
        for (u32 i = 0U; rows[row][i]; i++) {
            u32 tone = rv_colour(rows[row][i]);
            if (tone) rv_put(to, x + (int)i, y + (int)row, tone);
        }
}
#define RV_DRAW(x, y, p) rv_picture(rv_still, (x), (y), (p), sizeof(p) / sizeof((p)[0]))

static const char *const rv_horse[] = {
    "          kk        ",
    "         kwwk       ",
    "       kkwwwwk      ",
    "      kRwwkwwwk     ",
    "      kRRwwwkkk     ",
    "  kk  kRRwwwk       ",
    " kRRkkwwwwwwk       ",
    " kR kwwrrrwwk       ",
    " k  kwwrrrwwk       ",
    "     kwwwwwwk       ",
    "     kwk  kwk       ",
    "     kwk  kwk       ",
    " mk  kk    kk   km  ",
    "  mmmmmmmmmmmmmmm   ",
    "    mmmmmmmmmmm     ",
};
static const char *const rv_blocks[] = {
    "    kkkkk     ", "    kgggk     ", "    kgwgk     ", "    kgggk     ",
    "    kkkkk     ", "kkkkk kkkkk   ", "kuuuk krrrk   ", "kuwuk krwrk   ",
    "kuuuk krrrk   ", "kkkkk kkkkk   ",
};
static const char *const rv_gramophone[] = {
    "kkk                 ",
    "kmmkkk              ",
    "kmyymmkk            ",
    " kmyyymmkk          ",
    " kmmyyyymmk         ",
    "  kmmmyyymmk        ",
    "   kkmmmmmmmk       ",
    "     kkkkkmmk       ",
    "          kmk       ",
    "     kkkkkkmkkkk    ",
    "    kiiiiiikiiiik   ",
    "   kbbbbbbbbbbbbbk  ",
    "   kbBbbbmmbbbbBbk  ",
    "   kbbbbbbbbbbbbbk  ",
    "   kkkkkkkkkkkkkkk  ",
};
static const char *const rv_notes[] = {
    "  kk ", "  kwk", "  k k", "kkk  ", "kkk  ",
};
static const char *const rv_lantern[] = {
    "   kk           ",
    "  kiik          ",
    "  kiik          ",
    " kkkkkkkkk      ",
    " kiiiiiiikkk    ",
    " kirriiiimmykk  ",
    " kirriiiimmyyk  ",
    " kiiiiiiikkk    ",
    " kkkkkkkkk      ",
    "   kbk kbk      ",
    "  kbk   kbk     ",
    "  kk     kk     ",
};
static const char *const rv_easel[] = {
    "       kk       ",
    "  kkkkkkkkkkkk  ",
    "  kwwwwwwwwwwk  ",
    "  kwuuuuuywwwk  ",
    "  kwuuuuyyywwk  ",
    "  kwuuuuuyuwwk  ",
    "  kwuGuuuuuuwk  ",
    "  kwGGGuuGuuwk  ",
    "  kwGGGGGGGGwk  ",
    "  kkkkkkkkkkkk  ",
    " bbbbbbbbbbbbbb ",
    "    bk bk  kb   ",
    "   bk  bk   kb  ",
    "  bk   bk    kb ",
    "  kk   kk    kk ",
};
static const char *const rv_pots[] = {
    "  r   u ", "  b   b ", " kbk kbk", " krk kuk", " kkk kkk",
};
static const char *const rv_tools[] = {
    " iiii        mm   ii",
    "iiiiii      m  m  ii",
    "  bb        m  m  ii",
    "  bb   WWW   mm   ii",
    "  bb   W W   mm   ii",
    "  bb   WWW   mm   bb",
    "  bb    W    mm   bb",
    "  kk    W    mm   bb",
};
static const char *const rv_bench[] = {
    "     kk                     ",
    "    kiik    kk   kkkkk      ",
    " kkkkkkkkkkkkkkkkkkkkkkkkkkk",
    " kbbbbbbbbbbbbbbbbbbbbbbbbbk",
    " kkkkkkkkkkkkkkkkkkkkkkkkkkk",
    "  kBk                   kBk ",
    "  kBk   rrrrr           kBk ",
    "  kBk   riiir           kBk ",
    "  kBk   rrrrr           kBk ",
    "  kkk                   kkk ",
};
static const char *const rv_clock[] = {
    "    kkkkk    ",
    "  kkbbbbbkk  ",
    "  kbbbbbbbk  ",
    "  kbkwwwkbk  ",
    "  kkwwkwwkk  ",
    "  kkwwkkwkk  ",
    "  kkwwwwwkk  ",
    "  kbkwwwkbk  ",
    "  kbbkkkbbk  ",
    "  kkkkkkkkk  ",
    "   kbBBBbk   ",
    "   kbBmBbk   ",
    "   kbBmBbk   ",
    "   kbBmBbk   ",
    "   kbyyybk   ",
    "   kbByBbk   ",
    "   kbBBBbk   ",
    "  kkkkkkkkk  ",
    "  kbbbbbbbk  ",
    "  kkkkkkkkk  ",
};
static const char *const rv_desk[] = {
    "    y                       ",
    "   yoy     kkkkkk           ",
    "    k     kwwkwwwk     ww   ",
    "   kwk    kwwkwwwk    ww    ",
    "   kmk   kkkkkkkkkk  kik    ",
    " kkkkkkkkkkkkkkkkkkkkkkkkkk ",
    " kbbbbbbbbbbbbbbbbbbbbbbbbk ",
    " kkkkkkkkkkkkkkkkkkkkkkkkkk ",
    "  kBBBBBBk          kBk     ",
    "  kBBmmBBk          kBk     ",
    "  kBBBBBBk          kBk     ",
    "  kkkkkkkk          kkk     ",
};
static const char *const rv_keys[] = {
    "kkkkkkkkk", " m  m  m ", "m m m  m ", " m mm mmm", " m  m  m ", " mm mm   ",
};
static const char *const rv_bed[] = {
    " kk                             ",
    " kbk                            ",
    " kbk                            ",
    " kbk kkkkkk                  kk ",
    " kbkkwwwwwwkkkkkkkkkkkkkkkkkkkbk",
    " kbkwwwwwwwkrrrrrrrrrrrrrrrrrkbk",
    " kbkkkkkkkkkrrRrrrRrrrRrrrRrrkbk",
    " kbbbbbbbbbkrrrrrrrrrrrrrrrrrkbk",
    " kbbbbbbbbbbbbbbbbbbbbbbbbbbbbbk",
    " kbk kkkkkkkkkkkkkkkkkkkkkkk kbk",
    " kkk                         kkk",
};
static const char *const rv_chest[] = {
    "    kkkkkkkkkkkk    ",
    "  kkbbbmbbbbmbbbkk  ",
    " kbbbbbmbbbbmbbbbbk ",
    " kkkkkkmkkkkmkkkkkk ",
    " kBBBBBmBmmBmBBBBBk ",
    " kBBBBBmBmkBmBBBBBk ",
    " kBBBBBmBBBBmBBBBBk ",
    " kkkkkkkkkkkkkkkkkk ",
};
static const char *const rv_cabinet[] = {
    "kkkkkkkkkkkkkkkkkkkkkk",
    "kbbbbbbbbbbbbbbbbbbbbk",
    "kbkkkkkkkkkbkkkkkkkkbk",
    "kbk rr  g kbk ww  u kbk",
    "kbkrrrr gGkbkwkwk uUkbk",
    "kbkkkkkkkkkbkkkkkkkkbk",
    "kbk y   pp kbk  o m kbk",
    "kbkyyy ppppkbk oomm kbk",
    "kbkkkkkkkkkbkkkkkkkkbk",
    "kbbbbbbbbbbbbbbbbbbbbk",
    "kkkkkkkkkkkkkkkkkkkkkk",
};
static const char *const rv_cat[] = {
    "  k k      ", "  kkk      ", "  yky      ", "  kkk    k ", "  kkkk   k ",
    " kkkkkk  k ", " kkkkkk kk ", " kkkkkkkk  ", " kk  kk    ",
};
static const char *const rv_web[] = {
    "WWWWWWWWWWW", "WW   W   ", "W W  W  ", "W  WW W ", "W  WW  ", "W W  W ",
    "WW    ", "W  ", "W ", "W",
};
static const char *const rv_raven_body[] = {
    "    kkkk       ",
    "   kkkkkk      ",
    "   kkkkkk      ",
    "   kkkkkkk     ",
    "  kkkkiikkk    ",
    "  kkkiiiikkk   ",
    "  kkkiiiiikkk  ",
    "   kkkiiiikkkk ",
    "    kkkkkkk  kk",
    "     k  k      ",
    "    kk kk      ",
};

/* The raven's eye and beak; it looks left (-1) or right (1). */
static void rv_raven(u32 *to, int x, int y, int look, int shut) {
    for (u32 row = 0U; row < sizeof(rv_raven_body) / sizeof(rv_raven_body[0]); row++)
        for (int i = 0; rv_raven_body[row][i]; i++) {
            char c = rv_raven_body[row][i];
            if (c != ' ')
                rv_put(to, look < 0 ? x + i : x + 14 - i, y + (int)row,
                       c == 'i' ? 0x3a3358U : 0x07060cU);
        }
    int eye = look < 0 ? x + 5 : x + 9;
    if (!shut) rv_put(to, eye, y + 2, 0xffd46aU);
    rv_box(to, look < 0 ? x : x + 12, y + 2, 3, 1, 0x8d8798U, 256U);
    rv_box(to, look < 0 ? x + 2 : x + 11, y + 3, 2, 1, 0x6a6476U, 256U);
}

/* ---- rooms ---- */

/* The paper of each root's room, by its place among the roots. */
static const u32 rv_paper[] = {
    0x4a4258U, /* any other */
    0x39707aU, /* PLAY */
    0x7a3a50U, /* LISTEN */
    0x4c6a44U, /* READ */
    0x55457eU, /* WATCH */
    0x9a6238U, /* CREATE */
    0x566274U, /* TOOLS */
    0x76603cU, /* RECENT */
    0x35567eU, /* MANAGE */
    0x5c3a5eU, /* QUIT */
    0x8a4048U, /* FAVORITES */
    0x3e6a5cU, /* COLLECTIONS */
};
static u32 rv_paper_of(u32 root) {
    return rv_paper[root < sizeof(rv_paper) / sizeof(rv_paper[0]) ? root : 0U];
}

/* A lamp hanging on a chain. */
static void rv_lamp(int x, int y, int lit) {
    rv_box(rv_still, x, y, 1, 3, 0x1a141cU, 256U);
    for (int row = 0; row < 3; row++)
        rv_box(rv_still, x - 1 - row, y + 3 + row, 3 + 2 * row, 1, lit ? 0xf2a94aU : 0x6a4a52U, 256U);
    rv_box(rv_still, x - 1, y + 6, 3, 1, lit ? 0xfff1b8U : 0x4a4050U, 256U);
}

/* A small portrait on a wall. Its eyes are the moving part's. */
static void rv_small_frame(int x, int y, u32 seed) {
    u32 n = rv_noise(seed + 70U);
    rv_box(rv_still, x, y, 11, 13, 0xc9a24aU, 256U);
    rv_box(rv_still, x + 1, y + 1, 9, 11, 0x2a2030U, 256U);
    rv_oval(rv_still, x + 5, y + 6, 3, 3, 0xcfd6c4U, 256U);
    rv_box(rv_still, x + 2, y + 2, 7, 2, n & 1U ? 0x6a3a2aU : 0x8d8798U, 256U);
    rv_box(rv_still, x + 2, y + 10, 7, 2, n & 2U ? 0x7a2a3aU : 0x2c4870U, 256U);
    rv_box(rv_still, x + 4, y + 8, 3, 1, 0x6e2430U, 256U);
}
static void rv_small_eyes(int x, int y, int dx, int dy) {
    for (int eye = 0; eye < 2; eye++) {
        int ex = x + 3 + eye * 3;
        rv_box(rv_frame, ex, y + 5, 2, 2, 0xf8f4e8U, 256U);
        rv_put(rv_frame, ex + (dx > 0), y + 5 + (dy > 0), 0x100a14U);
    }
}

/* One room of the house, 74 x 36, its name not yet written. */
static __attribute__((noinline)) void rv_room(int x, int y, u32 root, int lit, int closed) {
    u32 paper = rv_paper_of(root);
    rv_dim = lit ? 0U : 150U;
    for (int column = 0; column < 74; column++)
        rv_box(rv_still, x + column, y, 1, 30,
               column % 8 < 2 ? rv_mix(paper, 0xffffffU, 22U) : paper, 256U);
    rv_box(rv_still, x, y + 30, 74, 6, 0x6a4430U, 256U);
    rv_box(rv_still, x, y + 30, 74, 1, 0xa87248U, 256U);
    for (int board = 6; board < 74; board += 14) rv_box(rv_still, x + board, y + 31, 1, 5, 0x4a2e22U, 256U);
    if (lit) rv_glow(rv_still, x + 37, y + 12, 34, 0xffc76aU, 120U, x, y, x + 74, y + 36);
    if (closed) {
        /* Under dust sheets, boards across. */
        rv_oval(rv_still, x + 24, y + 29, 13, 6, 0x9a96a4U, 256U);
        rv_oval(rv_still, x + 50, y + 30, 16, 5, 0x8a8698U, 256U);
        for (int i = 0; i < 40; i++) {
            rv_box(rv_still, x + 17 + i, y + 12 + i * 2 / 5, 1, 3, 0x8a5a36U, 256U);
            rv_box(rv_still, x + 17 + i, y + 28 - i * 2 / 5, 1, 3, 0x70482cU, 256U);
        }
        rv_picture(rv_still, x, y, rv_web, sizeof(rv_web) / sizeof(rv_web[0]));
        rv_dim = 0U;
        return;
    }
    switch (root) {
    case 1U: /* PLAY, the nursery */
        RV_DRAW(x + 6, y + 17, rv_horse);
        RV_DRAW(x + 52, y + 22, rv_blocks);
        break;
    case 2U: /* LISTEN */
        RV_DRAW(x + 10, y + 16, rv_gramophone);
        RV_DRAW(x + 32, y + 13, rv_notes);
        RV_DRAW(x + 40, y + 19, rv_notes);
        break;
    case 3U: /* READ, the library */
        for (int shelf = 0; shelf < 2; shelf++) {
            int base = y + 20 + shelf * 11;
            static const u32 spine[] = {0x4f7a8aU, 0xc0604eU, 0xd9b25aU, 0x6a8f5aU, 0x8a6aa8U};
            for (int b = 0, at = x + 4; b < 14 && at < x + 40; b++) {
                u32 n = rv_noise((u32)(b + shelf * 31) + 3U);
                int wide = 2 + (int)(n % 2U), high = 6 + (int)((n >> 8) % 4U);
                rv_box(rv_still, at, base - high, wide, high, spine[n % 5U], 256U);
                at += wide + 1;
            }
            rv_box(rv_still, x + 2, base, 42, 2, 0x553420U, 256U);
        }
        rv_small_frame(x + 54, y + 12, root);
        break;
    case 4U: /* WATCH, the magic lantern and its picture */
        RV_DRAW(x + 6, y + 19, rv_lantern);
        rv_box(rv_still, x + 42, y + 11, 27, 18, 0x1a141cU, 256U);
        rv_box(rv_still, x + 43, y + 12, 25, 16, 0xe8e4d4U, 256U);
        rv_oval(rv_still, x + 61, y + 17, 3, 3, 0x7a7488U, 256U);
        rv_oval(rv_still, x + 52, y + 24, 8, 4, 0x3a3448U, 256U);
        for (int i = 0; i < 20; i++)
            rv_box(rv_still, x + 22 + i, y + 23 - i / 3, 1, 3 + i * 2 / 3, 0xfff1b8U, lit ? 70U : 20U);
        break;
    case 5U: /* CREATE */
        RV_DRAW(x + 12, y + 17, rv_easel);
        RV_DRAW(x + 48, y + 27, rv_pots);
        break;
    case 6U: /* TOOLS */
        RV_DRAW(x + 42, y + 11, rv_tools);
        RV_DRAW(x + 6, y + 23, rv_bench);
        break;
    case 7U: /* RECENT, the hall clock */
        RV_DRAW(x + 8, y + 12, rv_clock);
        rv_small_frame(x + 30, y + 13, root);
        rv_small_frame(x + 50, y + 13, root + 5U);
        break;
    case 8U: /* SETTINGS, the study */
        RV_DRAW(x + 6, y + 22, rv_desk);
        RV_DRAW(x + 52, y + 13, rv_keys);
        break;
    case 9U: /* QUIT, the bedroom */
        RV_DRAW(x + 22, y + 22, rv_bed);
        rv_box(rv_still, x + 6, y + 13, 13, 13, 0x1a2350U, 256U);
        rv_oval(rv_still, x + 14, y + 17, 3, 3, 0xf2ecc8U, 256U);
        rv_oval(rv_still, x + 12, y + 16, 3, 3, 0x1a2350U, 256U);
        rv_box(rv_still, x + 12, y + 13, 1, 13, 0x8a5a36U, 256U);
        rv_box(rv_still, x + 6, y + 19, 13, 1, 0x8a5a36U, 256U);
        break;
    case 10U: /* FAVORITES */
        RV_DRAW(x + 12, y + 24, rv_chest);
        rv_small_frame(x + 48, y + 13, root);
        break;
    case 11U: /* COLLECTIONS */
        RV_DRAW(x + 24, y + 20, rv_cabinet);
        break;
    default:
        rv_small_frame(x + 20, y + 13, root);
        RV_DRAW(x + 48, y + 26, rv_cat);
    }
    rv_lamp(root == 3U || root == 7U ? x + 68 : x + 37, y + 9, lit);
    rv_dim = 0U;
}

/* The night around the house, the roof with its attic, and the ground. */
static __attribute__((noinline)) void rv_outside(void) {
    for (int y = 0; y < RV_H; y++)
        rv_box(rv_still, 0, y, RV_W, 1, rv_mix(0x0a0b22U, 0x2a2452U, (u32)y * 256U / RV_H), 256U);
    for (u32 i = 0U; i < 40U; i++) {
        u32 n = rv_noise(i + 11U);
        rv_put(rv_still, (int)(n % RV_W), (int)((n >> 9) % 30U), i % 7U ? 0x8a86b0U : 0xf2ecc8U);
    }
    /* The roof, shingled, with the attic's round window. */
    for (int y = 3; y < 31; y++) {
        int half = 10 + (y - 3) * 108 / 27;
        rv_box(rv_still, 120 - half, y, 2 * half, 1, y % 4 == 2 ? 0x241a30U : 0x3a2a44U, 256U);
        if (y % 4 == 0)
            for (int x = 120 - half + (y & 4 ? 3 : 7); x < 120 + half; x += 8)
                rv_put(rv_still, x, y, 0x241a30U);
        rv_put(rv_still, 120 - half, y, 0x6a5a7aU);
        rv_put(rv_still, 120 + half - 1, y, 0x6a5a7aU);
    }
    rv_box(rv_still, 164, 6, 9, 12, 0x5a3038U, 256U);
    rv_box(rv_still, 162, 5, 13, 2, 0x7a4650U, 256U);
    rv_oval(rv_still, 120, 20, 9, 8, 0x8a6a48U, 256U);
    rv_oval(rv_still, 120, 20, 7, 6, 0x171a3aU, 256U);
}

static void rv_house_frame(void) {
    u32 wood = 0x8a6a58U;
    for (int floor = 0; floor <= 3; floor++) rv_box(rv_still, 3, 30 + floor * 38, 234, 2, wood, 256U);
    for (int wall = 0; wall <= 3; wall++) rv_box(rv_still, 5 + wall * 76, 30, 2, 116, wood, 256U);
    rv_box(rv_still, 0, 146, RV_W, 14, 0x0c1418U, 256U);
}

/* ---- portraits and the parlour beside a list ---- */

#define RV_PORTRAIT_W 38
#define RV_PORTRAIT_H 46

/* An ancestor, a different one for each seed. The eyes are the moving part's,
 * at x + 13 and x + 21, y + 19. A seed of 3 mod 8 is the family cat. */
static __attribute__((noinline)) void rv_ancestor(int x, int y, u32 seed) {
    u32 n = rv_noise(seed * 7U + 1U);
    static const u32 cloth[] = {0x7a2a3aU, 0x2c4870U, 0x2f5440U, 0x55457eU, 0x6a4a2aU};
    static const u32 hair[] = {0x4a2a22U, 0xc9c4d0U, 0x1c1620U, 0xa85a30U};
    static const u32 ground[] = {0x3a2c3cU, 0x2a3440U, 0x40302aU};
    u32 coat = cloth[(n >> 4) % 5U], locks = hair[(n >> 8) % 4U], skin = 0xd4dac8U;
    int kind = (int)(seed % 8U), cx = x + 19;
    rv_box(rv_still, x, y, RV_PORTRAIT_W, RV_PORTRAIT_H, 0x7a5a28U, 256U);
    rv_box(rv_still, x + 1, y + 1, RV_PORTRAIT_W - 2, RV_PORTRAIT_H - 2, 0xd9b25aU, 256U);
    rv_box(rv_still, x + 3, y + 3, RV_PORTRAIT_W - 6, RV_PORTRAIT_H - 6, 0x8a6a30U, 256U);
    rv_box(rv_still, x + 4, y + 4, RV_PORTRAIT_W - 8, RV_PORTRAIT_H - 8,
           ground[n % 3U], 256U);
    /* Shoulders, down to the frame and no further. */
    for (int row = 0; row < 8; row++) {
        static const u8 half[8] = {6, 9, 11, 12, 13, 13, 14, 14};
        rv_box(rv_still, cx - half[row], y + 34 + row, 2 * half[row] + 1, 1, coat, 256U);
    }
    if (kind == 3) {
        rv_oval(rv_still, cx, y + 22, 10, 9, 0x26202eU, 256U);
        for (int row = 0; row < 7; row++) {
            rv_box(rv_still, cx - 10, y + 10 + row, 1 + row, 1, 0x26202eU, 256U);
            rv_box(rv_still, cx + 10 - row, y + 10 + row, 1 + row, 1, 0x26202eU, 256U);
        }
        rv_box(rv_still, cx - 1, y + 25, 3, 2, 0xd97a8aU, 256U);
        for (int side = -1; side <= 1; side += 2) {
            rv_box(rv_still, cx + side * 9 - 3, y + 26, 7, 1, 0x8d8798U, 256U);
            rv_box(rv_still, cx + side * 9 - 3, y + 29, 7, 1, 0x8d8798U, 256U);
        }
        rv_box(rv_still, cx - 6, y + 33, 13, 3, 0xf2ead8U, 256U);
    } else {
        if (kind == 1 || kind == 6) rv_oval(rv_still, cx, y + 23, 12, 13, locks, 256U);
        rv_oval(rv_still, cx, y + 21, 9, 11, skin, 256U);
        rv_box(rv_still, cx - 4, y + 33, 9, 3, 0xf2ead8U, 256U);
        rv_oval(rv_still, cx, y + 13, 9, 4, locks, 256U);
        if (kind == 0) { /* a top hat */
            rv_box(rv_still, cx - 7, y + 5, 15, 9, 0x17121cU, 256U);
            rv_box(rv_still, cx - 11, y + 13, 23, 2, 0x17121cU, 256U);
            rv_box(rv_still, cx - 7, y + 11, 15, 2, coat, 256U);
        } else if (kind == 1) { /* a bun */
            rv_oval(rv_still, cx, y + 9, 5, 4, locks, 256U);
        } else if (kind == 2) { /* whiskers */
            rv_box(rv_still, cx - 10, y + 16, 3, 11, locks, 256U);
            rv_box(rv_still, cx + 8, y + 16, 3, 11, locks, 256U);
            rv_box(rv_still, cx - 6, y + 27, 13, 2, locks, 256U);
        } else if (kind == 4) { /* a bonnet */
            rv_oval(rv_still, cx, y + 12, 12, 6, coat, 256U);
            rv_box(rv_still, cx - 11, y + 14, 3, 16, coat, 256U);
            rv_box(rv_still, cx + 9, y + 14, 3, 16, coat, 256U);
        } else if (kind == 5) { /* a beard */
            rv_oval(rv_still, cx, y + 31, 8, 6, locks, 256U);
        } else if (kind == 7) { /* bald, one eyeglass */
            rv_box(rv_still, cx - 7, y + 10, 15, 3, skin, 256U);
            rv_box(rv_still, x + 20, y + 17, 7, 1, 0xd9b25aU, 256U);
            rv_box(rv_still, x + 20, y + 23, 7, 1, 0xd9b25aU, 256U);
            rv_box(rv_still, x + 27, y + 23, 1, 10, 0xd9b25aU, 256U);
        }
        rv_box(rv_still, cx - 1, y + 23, 2, 3, 0xaeb6a4U, 256U);
        if (kind != 5) rv_box(rv_still, cx - 3, y + 29, 7, 1, 0x7a4050U, 256U);
    }
}

/* look: -1 left, 1 right; down: how far down the eyes rest, 0 to 2. */
static void rv_eyes(int x, int y, u32 seed, int look, int down, int shut) {
    int cat = seed % 8U == 3U;
    for (int eye = 0; eye < 2; eye++) {
        int ex = x + 13 + eye * 8, ey = y + 18;
        if (shut) {
            rv_box(rv_frame, ex, ey + 2, 5, 1, 0x4a4050U, 256U);
            continue;
        }
        rv_box(rv_frame, ex - 1, ey - 1, 7, 1, 0x6a6470U, cat ? 0U : 256U);
        rv_box(rv_frame, ex, ey, 5, 4, cat ? 0xf2c65aU : 0xfbf8eeU, 256U);
        rv_box(rv_frame, ex + (look < 0 ? 0 : look ? 3 : 1), ey + down, cat ? 1 : 2, 2, 0x100a14U, 256U);
        if (cat) rv_box(rv_frame, ex + (look < 0 ? 0 : look ? 3 : 1), ey, 1, 4, 0x100a14U, 256U);
    }
}

/* A candle in its holder; base is where it stands. */
static void rv_candle(int x, int base) {
    rv_box(rv_still, x - 2, base - 12, 5, 11, 0xe8e0c8U, 256U);
    rv_box(rv_still, x + 1, base - 12, 2, 11, 0xc4baa0U, 256U);
    rv_box(rv_still, x - 2, base - 9, 1, 4, 0xf8f0d8U, 256U);
    rv_box(rv_still, x - 5, base - 2, 11, 2, 0xc9a24aU, 256U);
    rv_box(rv_still, x + 6, base - 3, 3, 1, 0xc9a24aU, 256U);
    rv_box(rv_still, x, base - 14, 1, 2, 0x2a2028U, 256U);
}

/* Its flame and light. tick 0 is at rest. */
static void rv_flame(int x, int base, u32 tick) {
    static const signed char lean[8] = {0, 0, 1, 0, 0, -1, 0, 1};
    static const u8 tall[8] = {6, 7, 6, 5, 6, 7, 7, 5};
    u32 n = tick ? rv_noise(tick / 1U + (u32)x) : 0U;
    int top = tall[n & 7U], tip = lean[(n >> 3) & 7U];
    rv_glow(rv_frame, x, base - 17, 16 + (int)((n >> 6) & 1U), 0xffb040U, 110U, 0, 0, RV_W, RV_H);
    for (int i = 0; i < top; i++) {
        int half = i < 2 ? 1 : i < top - 3 ? 2 : i < top - 1 ? 1 : 0;
        int at = x + (i > top - 3 ? tip : 0);
        rv_box(rv_frame, at - half, base - 14 - i, 2 * half + 1, 1, 0xf08a30U, 256U);
        if (half && i < top - 2) rv_box(rv_frame, at - half + 1, base - 14 - i, 2 * half - 1, 1, 0xffe58aU, 256U);
    }
    rv_put(rv_frame, x, base - 14, 0x8ab0ffU);
}

/* The pale one who stands in a window, and is not there when looked at again. */
static void rv_figure(int x, int y, int small) {
    if (small) {
        rv_oval(rv_frame, x, y - 2, 2, 2, 0xc8d8d0U, 190U);
        rv_box(rv_frame, x - 3, y + 1, 7, 5, 0xc8d8d0U, 150U);
        rv_put(rv_frame, x - 1, y - 2, 0x171a3aU);
        rv_put(rv_frame, x + 1, y - 2, 0x171a3aU);
        return;
    }
    rv_oval(rv_frame, x, y - 6, 5, 6, 0xc8d8d0U, 180U);
    for (int row = 0; row < 14; row++)
        rv_box(rv_frame, x - 5 - row / 3, y + row, 11 + 2 * (row / 3), 1, 0xc8d8d0U, (u32)(160 - row * 9));
    rv_box(rv_frame, x - 3, y - 7, 2, 2, 0x171a3aU, 256U);
    rv_box(rv_frame, x + 2, y - 7, 2, 2, 0x171a3aU, 256U);
}

static void rv_bat(int x, int y, int up) {
    static const char *const wings[2][4] = {
        {"k         k", "kk  k k  kk", " kkkkkkkkk ", "    kkk    "},
        {"    k k    ", "  kkkkkkk  ", " kkkkkkkkk ", "kk  kkk  kk"},
    };
    for (int row = 0; row < 4; row++)
        for (int i = 0; wings[up][row][i]; i++)
            if (wings[up][row][i] == 'k') rv_put(rv_frame, x + i, y + row, 0x05040aU);
}
