/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Duckling: a menu for a child who cannot read (apps/duckling/README.md). One
 * big friend at a time on a round cushion by a pond. Every direction goes to the
 * next friend, A opens it, B goes back and every other button makes it hop. What
 * the child sees is what a grown-up made a favorite.
 *
 * It only shows while the menu is locked (docs/MENU.md, Locking the menu), with
 * the lock's own buttons: there is no second lock. Unlocked, look_frame returns
 * 0 and the plain menu draws and takes every button, for the grown-up.
 *
 * Everything is drawn from the shapes below: no picture, font or sound of anyone
 * else's. A frame is composed out of sight and copied to the screen. Nothing
 * moves unless a button was pressed, a movement ends within a fifth of a second
 * and the menu sleeps again. Part of bird-launcher.c. */

#define DUCK_W 720
#define DUCK_H 480
#define DUCK_CX 360
#define DUCK_CY 204   /* the cushion's middle */
#define DUCK_R 170
#define DUCK_MOVE_ROWS 390 /* a movement changes nothing below this */
#define DUCK_FRAME_MS 16U
#define DUCK_SEEN 64U

#define DUCK_INK 0x2f3a4aU
#define DUCK_WHITE 0xfffdf6U
#define DUCK_ORANGE 0xf0a24aU
#define DUCK_PINK 0xf2a7a0U
#define DUCK_YELLOW 0xf8d560U

static u32 duck_back[DUCK_W * DUCK_H] __attribute__((aligned(4096)));
/* The pond alone, painted once: a frame starts as a copy of it. Neither is
 * touched, nor takes memory, while the plain menu draws. */
static u32 duck_still[DUCK_W * DUCK_H] __attribute__((aligned(4096)));
static int duck_painted;
static int duck_y0, duck_y1 = DUCK_H; /* the rows being composed */

static int duck_shown;      /* the look's frame is on the screen */
static int duck_slide;      /* the friend stands this far from its place */
static int duck_hop_at;     /* the frame of a hop, 0: none */
static int duck_dir;        /* a press moved: from which side it comes */
static u32 duck_turn;       /* the duckling's pose, new with every press */
static int duck_left;       /* and the side it looks to */
static u32 duck_opening;    /* what A was pressed on, plus one */
static u64 duck_next_ms;
static u32 duck_sum;        /* what the friends' part of the screen shows */

static u32 random_below(u32 count);

/* ---- shapes ---- */

static inline u32 duck_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* The whole part of a square root: a first guess from the top bit, then
 * Newton, which the divide instruction makes cheap. */
static u32 duck_sqrt(u64 value) {
    if (!value) return 0U;
    u64 root = 1ULL << ((65 - __builtin_clzll(value)) / 2);
    for (u64 next; (next = (root + value / root) >> 1) < root;) root = next;
    return (u32)root;
}

/* One colour along a row, two pixels to a store. */
static inline void duck_run(u32 *out, int x, int end, u32 tone) {
    u64 pair = (u64)tone << 32 | tone;
    if (x < end && (x & 1)) out[x++] = tone;
    for (; x + 1 < end; x += 2) *(u64 *)(out + x) = pair;
    if (x < end) out[x] = tone;
}

enum { DUCK_OVAL, DUCK_TRI, DUCK_BOX };

/* In 1/256 of a pixel. OVAL: middle and radii. TRI: three corners. BOX: left,
 * top, width, height and the corners' radius (in e). */
struct duck_shape {
    int kind, a, b, c, d, e, f;
};

/* Where a row of the shape begins and ends. 0: not in this row. */
static int duck_span(const struct duck_shape *s, int y, int *left, int *right) {
    if (s->kind == DUCK_OVAL) {
        long dy = y - s->b, ry = s->d;
        if (dy <= -ry || dy >= ry) return 0;
        int half = (int)((long)duck_sqrt((u64)(ry * ry - dy * dy)) * s->c / ry);
        *left = s->a - half, *right = s->a + half;
        return 1;
    }
    if (s->kind == DUCK_BOX) {
        int down = y - s->b, inset = 0, r = s->e;
        if (down < 0 || down >= s->d) return 0;
        long into = down < r ? r - down : down > s->d - r ? down - (s->d - r) : 0;
        if (into) inset = r - (int)duck_sqrt((u64)((long)r * r - into * into));
        *left = s->a + inset, *right = s->a + s->c - inset;
        return 1;
    }
    int x[3] = {s->a, s->c, s->e}, at[3] = {s->b, s->d, s->f};
    int low = 0x7fffffff, high = -0x7fffffff;
    for (u32 i = 0U; i < 3U; i++) {
        u32 j = i == 2U ? 0U : i + 1U;
        if ((at[i] <= y) == (at[j] <= y)) continue;
        int cross = x[i] + (int)((long)(x[j] - x[i]) * (y - at[i]) / (at[j] - at[i]));
        if (cross < low) low = cross;
        if (cross > high) high = cross;
    }
    *left = low, *right = high;
    return low <= high;
}

/* Filled, its edge smoothed with four samples down each row. */
static __attribute__((noinline)) void duck_fill(const struct duck_shape *s, u32 tone, u32 alpha) {
    int top, bottom;
    if (s->kind == DUCK_OVAL) {
        top = s->b - s->d, bottom = s->b + s->d;
    } else if (s->kind == DUCK_BOX) {
        top = s->b, bottom = s->b + s->d;
    } else {
        top = s->b < s->d ? s->b : s->d, bottom = s->b > s->d ? s->b : s->d;
        if (s->f < top) top = s->f;
        if (s->f > bottom) bottom = s->f;
    }
    int from = top >> 8, to = (bottom + 255) >> 8;
    if (from < duck_y0) from = duck_y0;
    if (to > duck_y1) to = duck_y1;
    for (int row = from; row < to; row++) {
        int left[4], right[4], most_left = -0x7fffffff, least_right = 0x7fffffff;
        int first = 0x7fffffff, last = -0x7fffffff, whole = 1;
        for (int i = 0; i < 4; i++) {
            if (!duck_span(s, row * 256 + 32 + i * 64, &left[i], &right[i])) {
                left[i] = right[i] = 0;
                whole = 0;
                continue;
            }
            if (left[i] < first) first = left[i];
            if (right[i] > last) last = right[i];
            if (left[i] > most_left) most_left = left[i];
            if (right[i] < least_right) least_right = right[i];
        }
        if (first >= last) continue;
        int x = first >> 8, end = (last + 255) >> 8;
        int solid = whole ? (most_left + 255) >> 8 : end, past = whole ? least_right >> 8 : end;
        if (x < 0) x = 0;
        if (end > DUCK_W) end = DUCK_W;
        u32 *out = duck_back + (u32)row * DUCK_W;
        for (; x < end; x++) {
            if (x >= solid && x < past) {
                if (alpha >= 256U) {
                    duck_run(out, x, past < end ? past : end, tone);
                    x = (past < end ? past : end) - 1;
                } else {
                    out[x] = duck_mix(out[x], tone, alpha);
                }
                continue;
            }
            int cover = 0;
            for (int i = 0; i < 4; i++) {
                int a = left[i] > x * 256 ? left[i] : x * 256;
                int b = right[i] < x * 256 + 256 ? right[i] : x * 256 + 256;
                if (b > a) cover += b - a;
            }
            if (cover) out[x] = duck_mix(out[x], tone, (u32)(cover >> 2) * alpha >> 8);
        }
    }
}

/* Whole pixels. */
static void duck_oval(int x, int y, int rx, int ry, u32 tone, u32 alpha) {
    struct duck_shape s = {DUCK_OVAL, x * 256, y * 256, rx * 256, ry * 256, 0, 0};
    duck_fill(&s, tone, alpha);
}

static void duck_box(int x, int y, int w, int h, int r, u32 tone, u32 alpha) {
    struct duck_shape s = {DUCK_BOX, x * 256, y * 256, w * 256, h * 256, r * 256, 0};
    duck_fill(&s, tone, alpha);
}

/* ---- the friends ---- */

/* On a square of 200. Colours 0 to 3 are the friend's own. */
enum { C0, C1, C2, C3, CW, CI, CO, CP, CY };
struct duck_part {
    u8 kind, colour;
    short a, b, c, d, e, f;
};
#define O(colour, x, y, rx, ry) {DUCK_OVAL, colour, x, y, rx, ry, 0, 0}
#define T(colour, x1, y1, x2, y2, x3, y3) {DUCK_TRI, colour, x1, y1, x2, y2, x3, y3}
#define B(colour, x, y, w, h, r) {DUCK_BOX, colour, x, y, w, h, r, 0}
/* An eye with a light in it, and a mouth that smiles: the second oval takes the
 * top off the first, in the colour under it. */
#define EYE(x, y, r) O(CI, x, y, r, r), O(CW, (x) + (r) / 3, (y) - (r) / 3, (r) / 3, (r) / 3)
#define SMILE(under, x, y, w) O(CI, x, y, w, (w) * 2 / 3), O(under, x, (y) - (w) / 3, (w) + 2, (w) * 2 / 3)

static const struct duck_part duck_frog[] = {
    O(C0, 52, 176, 34, 14), O(C0, 148, 176, 34, 14),
    O(C0, 100, 116, 84, 66), O(C0, 60, 56, 30, 30), O(C0, 140, 56, 30, 30),
    O(C1, 100, 140, 52, 36),
    O(CW, 60, 52, 20, 20), O(CW, 140, 52, 20, 20), EYE(62, 54, 11), EYE(138, 54, 11),
    SMILE(C0, 100, 100, 26), O(CP, 48, 104, 12, 8), O(CP, 152, 104, 12, 8),
};
static const struct duck_part duck_fish[] = {
    T(C2, 138, 106, 196, 56, 196, 156), T(C2, 62, 60, 118, 24, 130, 70),
    O(C0, 90, 106, 76, 62), O(C1, 72, 128, 46, 30),
    T(C2, 96, 116, 132, 102, 126, 142),
    O(CW, 56, 88, 18, 18), EYE(54, 90, 11), SMILE(C1, 40, 120, 14), O(CP, 80, 112, 11, 7),
    O(CW, 16, 58, 9, 9), O(CW, 30, 32, 6, 6),
};
static const struct duck_part duck_turtle[] = {
    O(C1, 62, 164, 18, 20), O(C1, 136, 164, 18, 20), T(C1, 38, 130, 8, 148, 46, 148),
    O(C1, 162, 96, 32, 34), O(C2, 96, 114, 74, 58), B(C3, 24, 136, 146, 22, 11),
    O(C0, 96, 92, 26, 22), O(C0, 52, 118, 18, 16), O(C0, 142, 118, 18, 16),
    EYE(170, 86, 8), SMILE(C1, 176, 106, 10), O(CP, 156, 104, 7, 5),
};
static const struct duck_part duck_snail[] = {
    B(C1, 128, 62, 10, 70, 5), B(C1, 164, 66, 10, 70, 5),
    O(CW, 133, 58, 17, 17), O(CW, 169, 62, 17, 17), EYE(135, 60, 9), EYE(171, 64, 9),
    B(C1, 10, 144, 176, 36, 18), O(C1, 154, 138, 34, 32),
    O(C0, 80, 108, 62, 62), O(C2, 84, 112, 44, 44), O(C0, 88, 116, 28, 28), O(C2, 92, 118, 13, 13),
    SMILE(C1, 162, 142, 14), O(CP, 180, 144, 7, 5),
};
static const struct duck_part duck_owl[] = {
    T(C0, 36, 70, 40, 12, 94, 44), T(C0, 164, 70, 160, 12, 106, 44),
    O(CO, 76, 184, 18, 9), O(CO, 124, 184, 18, 9),
    O(C0, 100, 110, 72, 76), O(C2, 40, 124, 18, 42), O(C2, 160, 124, 18, 42),
    O(C1, 100, 146, 42, 36),
    O(CW, 72, 82, 30, 30), O(CW, 128, 82, 30, 30), EYE(74, 84, 13), EYE(126, 84, 13),
    T(CO, 88, 102, 112, 102, 100, 124),
};
static const struct duck_part duck_bee[] = {
    O(C1, 70, 56, 30, 38), O(C1, 130, 56, 30, 38),
    O(C0, 100, 116, 76, 60), B(C2, 92, 58, 22, 116, 11), B(C2, 130, 66, 20, 100, 10),
    T(C2, 172, 102, 196, 116, 172, 130),
    O(C0, 58, 108, 42, 44), O(CW, 44, 94, 13, 13), EYE(44, 96, 9), O(CW, 76, 94, 13, 13),
    EYE(74, 96, 9), SMILE(C0, 58, 122, 16), O(CP, 32, 118, 8, 6), O(CP, 86, 118, 8, 6),
    T(C2, 42, 70, 20, 30, 30, 26), O(C2, 24, 26, 9, 9), T(C2, 68, 66, 72, 20, 84, 24),
    O(C2, 80, 20, 9, 9),
};
static const struct duck_part duck_whale[] = {
    T(C0, 150, 112, 196, 52, 176, 122), T(C0, 150, 112, 150, 56, 184, 116),
    O(C0, 92, 122, 82, 56), O(C1, 84, 150, 58, 24),
    O(C3, 76, 46, 9, 16), O(C3, 52, 36, 9, 14), O(C3, 100, 36, 9, 14), O(C3, 76, 20, 8, 10),
    O(CW, 50, 108, 15, 15), EYE(49, 110, 10), SMILE(C0, 34, 130, 16), O(CP, 68, 130, 11, 7),
    O(C2, 110, 130, 22, 13),
};
static const struct duck_part duck_hedgehog[] = {
    O(C2, 100, 116, 70, 66),
    T(C2, 40, 90, 8, 74, 56, 60), T(C2, 56, 64, 36, 30, 86, 50), T(C2, 82, 52, 84, 12, 112, 50),
    T(C2, 108, 50, 140, 20, 140, 60), T(C2, 136, 62, 178, 48, 160, 88),
    T(C2, 156, 86, 196, 92, 164, 122), T(C2, 160, 118, 194, 140, 154, 148),
    T(C2, 40, 90, 6, 118, 46, 130), T(C2, 42, 122, 14, 156, 60, 158),
    O(C3, 68, 178, 18, 9), O(C3, 132, 178, 18, 9),
    O(C0, 100, 130, 58, 50), EYE(78, 116, 10), EYE(122, 116, 10), O(CI, 100, 136, 12, 9),
    SMILE(C0, 100, 154, 15), O(CP, 62, 142, 10, 7), O(CP, 138, 142, 10, 7),
};
static const struct duck_part duck_crab[] = {
    T(C2, 46, 130, 8, 162, 22, 168), T(C2, 58, 146, 40, 186, 56, 188),
    T(C2, 154, 130, 192, 162, 178, 168), T(C2, 142, 146, 160, 186, 144, 188),
    B(C2, 40, 66, 12, 54, 6), B(C2, 148, 66, 12, 54, 6),
    O(C0, 34, 56, 30, 28), T(C3, 34, 56, 8, 24, 40, 18), O(C0, 166, 56, 30, 28),
    T(C3, 166, 56, 160, 18, 192, 24),
    B(C2, 76, 70, 10, 46, 5), B(C2, 114, 70, 10, 46, 5),
    O(C0, 100, 136, 70, 48), O(CW, 81, 70, 16, 16), O(CW, 119, 70, 16, 16), EYE(82, 72, 9),
    EYE(118, 72, 9), SMILE(C0, 100, 140, 22), O(CP, 62, 138, 11, 7), O(CP, 138, 138, 11, 7),
};
static const struct duck_part duck_ladybird[] = {
    T(C2, 76, 50, 52, 16, 62, 12), O(C2, 54, 14, 10, 10), T(C2, 124, 50, 148, 16, 138, 12),
    O(C2, 146, 14, 10, 10),
    O(C2, 100, 66, 46, 36), O(C0, 100, 122, 78, 68), B(C2, 97, 66, 6, 124, 3),
    O(C2, 58, 110, 16, 16), O(C2, 142, 110, 16, 16), O(C2, 66, 156, 13, 13),
    O(C2, 134, 156, 13, 13),
    O(C2, 100, 68, 46, 32), O(CW, 82, 62, 13, 13), O(CW, 118, 62, 13, 13), EYE(83, 63, 8),
    EYE(117, 63, 8), O(CW, 100, 82, 12, 7), O(C2, 100, 78, 14, 7),
};
/* The duckling who keeps you company; in no list. */
static const struct duck_part duck_duckling[] = {
    T(CO, 70, 176, 56, 194, 90, 194), T(CO, 116, 176, 102, 194, 136, 194),
    T(C0, 24, 100, 8, 74, 54, 112), O(C0, 88, 136, 68, 48), O(C0, 130, 80, 46, 46),
    T(C0, 122, 40, 112, 14, 136, 34), T(C0, 130, 36, 138, 12, 148, 40),
    O(C1, 76, 134, 36, 26), EYE(140, 70, 9), O(CO, 176, 94, 22, 10), O(CP, 134, 94, 10, 7),
};

#define DUCK_FRIENDS 10U
static const struct {
    const struct duck_part *part;
    u32 parts, colour[4];
} duck_friend[DUCK_FRIENDS] = {
#define F(name, c0, c1, c2, c3) \
    {duck_##name, sizeof(duck_##name) / sizeof(duck_##name[0]), {c0, c1, c2, c3}}
    F(frog, 0x7cbb6aU, 0xd6e9b0U, 0U, 0U),
    F(fish, 0xef8f6eU, 0xf8d5b0U, 0xd86f58U, 0U),
    F(turtle, 0x5f9a63U, 0xbcd98aU, 0x7fb06aU, 0x4c7f57U),
    F(snail, 0xd99a6cU, 0xf0d9a8U, 0xb77a58U, 0U),
    F(owl, 0x9b7b68U, 0xe9d3b4U, 0x80634fU, 0U),
    F(bee, 0xf5cd58U, 0xeef6fbU, 0x4a4452U, 0U),
    F(whale, 0x6c9fd0U, 0xd7e8f4U, 0x5688b8U, 0x9fd2e8U),
    F(hedgehog, 0xf0d3aeU, 0U, 0x8a6b57U, 0x6b5143U),
    F(crab, 0xe5726bU, 0U, 0xc4574fU, 0xfff1c9U),
    F(ladybird, 0xe0645cU, 0U, 0x3d3a48U, 0U),
#undef F
};

/* A friend's parts in a box of `size` pixels whose left top corner is x, y. */
static __attribute__((noinline)) void duck_parts(const struct duck_part *part, u32 parts,
                                                 const u32 *own, int x, int y, int size,
                                                 int flip) {
    static const u32 fixed[] = {DUCK_WHITE, DUCK_INK, DUCK_ORANGE, DUCK_PINK, DUCK_YELLOW};
    if (y >= duck_y1 || y + size <= duck_y0) return;
    for (u32 i = 0U; i < parts; i++, part++) {
        struct duck_shape s = {part->kind, 0, 0, 0, 0, 0, 0};
        int v[6] = {part->a, part->b, part->c, part->d, part->e, part->f};
        for (u32 n = 0U; n < 6U; n++) {
            /* Which of the numbers are places across, down, or lengths. */
            int across = part->kind == DUCK_TRI ? !(n & 1U) : n == 0U;
            int down = part->kind == DUCK_TRI ? (int)(n & 1U) : n == 1U;
            if (flip && across) v[n] = 200 - v[n];
            v[n] = v[n] * size * 256 / 200;
            if (across) v[n] += x * 256;
            if (down) v[n] += y * 256;
        }
        if (flip && part->kind == DUCK_BOX) v[0] -= v[2];
        s.a = v[0], s.b = v[1], s.c = v[2], s.d = v[3], s.e = v[4], s.f = v[5];
        duck_fill(&s, part->colour < CW ? own[part->colour] : fixed[part->colour - CW], 256U);
    }
}

static void duck_draw_friend(u32 which, int x, int y, int size) {
    duck_parts(duck_friend[which].part, duck_friend[which].parts, duck_friend[which].colour, x, y,
               size, 0);
}

static void duck_mascot(int x, int y, int size, int flip) {
    static const u32 colour[2][4] = {{DUCK_YELLOW, 0xeabb44U, 0U, 0U},
                                     {DUCK_YELLOW, 0xf0c64cU, 0U, 0U}};
    duck_parts(duck_duckling, sizeof(duck_duckling) / sizeof(duck_duckling[0]),
               colour[duck_turn & 1U], x, y, size, flip);
}

/* ---- the pond ---- */

static void duck_paint(void) {
    /* A soft sky, row by row. */
    for (int y = duck_y0; y < duck_y1; y++)
        duck_run(duck_back + (u32)y * DUCK_W, 0, DUCK_W,
                 duck_mix(0xb4d3e3U, 0xf3ecd9U, (u32)y * 256U / DUCK_H));
    duck_oval(92, 74, 30, 30, 0xfbe9aeU, 256U);
    duck_oval(548, 52, 46, 18, DUCK_WHITE, 170U);
    duck_oval(586, 44, 34, 22, DUCK_WHITE, 170U);
    duck_oval(130, 470, 380, 190, 0xb7d6a4U, 256U);
    duck_oval(640, 490, 360, 180, 0xa4cb98U, 256U);
    duck_oval(360, 516, 470, 134, 0x9fc9d6U, 256U);
    duck_box(58, 446, 90, 5, 2, DUCK_WHITE, 110U);
    duck_box(556, 432, 66, 5, 2, DUCK_WHITE, 110U);
    duck_box(606, 456, 84, 5, 2, DUCK_WHITE, 110U);
    /* Two reeds. */
    duck_box(686, 344, 7, 84, 3, 0x6f9a6aU, 256U);
    duck_box(683, 330, 13, 36, 6, 0x9a7458U, 256U);
    duck_box(664, 372, 7, 60, 3, 0x6f9a6aU, 256U);
}

static void duck_pond(void) {
    if (!duck_painted) {
        int from = duck_y0, to = duck_y1;
        duck_y0 = 0, duck_y1 = DUCK_H;
        duck_paint();
        for (u32 i = 0U; i < DUCK_W * DUCK_H; i += 2U)
            *(u64 *)(duck_still + i) = *(const u64 *)(duck_back + i);
        duck_y0 = from, duck_y1 = to;
        duck_painted = 1;
    }
    for (u32 i = (u32)duck_y0 * DUCK_W; i < (u32)duck_y1 * DUCK_W; i += 2U)
        *(u64 *)(duck_back + i) = *(const u64 *)(duck_still + i);
}

/* ---- what is on the cushion ---- */

static const u32 duck_cushion[] = {0xfdf3dcU, 0xfbe3daU, 0xe6f1d8U, 0xdfeef6U, 0xeee5f5U, 0xfdeac4U};

static u32 duck_hash(const char *text) {
    u32 hash = 2166136261U;
    for (; text && *text; text++) hash = (hash ^ (u8)*text) * 16777619U;
    return hash;
}

/* Which friend stands for a row. It follows from the name, so it stays the same
 * from day to day. In a list no longer than the friends every row has its own;
 * in a longer one, two that stand near each other differ. */
static __attribute__((noinline)) u32 duck_who(u32 row) {
    u32 count = current_count(), taken = 0U, before = 0U, who = 0U;
    for (u32 i = row < DUCK_SEEN ? 0U : row; i <= row; i++) {
        who = duck_hash(item_name(item_on_row(i))) % DUCK_FRIENDS;
        while (taken >> who & 1U) who = (who + 1U) % DUCK_FRIENDS;
        if (count <= DUCK_FRIENDS) {
            taken |= 1U << who;
        } else {
            taken = before | 1U << who; /* the last two */
            before = 1U << who;
        }
    }
    return who;
}

/* Music, a book or a film, for the things that are no game. */
static void duck_badge(u32 item) {
    u32 section, category;
    if (item >= ITEM_MEDIA && item < ITEM_NODE)
        category = catalog_media_entry_category(item & ITEM_INDEX);
    else if (item >= ITEM_CATEGORY && item < ITEM_COLLECTION)
        category = item & ITEM_INDEX;
    else
        return;
    section = catalog_media_category_section(category) - CATALOG_MEDIA_SECTION_LISTEN;
    duck_oval(DUCK_CX + 120, DUCK_CY + 112, 42, 42, DUCK_WHITE, 256U);
    int x = DUCK_CX + 120, y = DUCK_CY + 112;
    if (section == 0U) { /* a note */
        duck_oval(x - 8, y + 14, 12, 9, DUCK_INK, 256U);
        duck_box(x, y - 22, 5, 37, 2, DUCK_INK, 256U);
        duck_box(x, y - 22, 20, 10, 4, DUCK_INK, 256U);
    } else if (section == 1U) { /* an open book */
        duck_box(x - 25, y - 16, 23, 32, 4, DUCK_INK, 256U);
        duck_box(x + 2, y - 16, 23, 32, 4, DUCK_INK, 256U);
        for (int line = 0; line < 3; line++) {
            duck_box(x - 20, y - 9 + line * 8, 13, 3, 1, DUCK_WHITE, 256U);
            duck_box(x + 7, y - 9 + line * 8, 13, 3, 1, DUCK_WHITE, 256U);
        }
    } else { /* a film: the sign for play */
        struct duck_shape s = {DUCK_TRI, (x - 12) * 256, (y - 20) * 256, (x + 22) * 256, y * 256,
                               (x - 12) * 256, (y + 20) * 256};
        duck_fill(&s, DUCK_INK, 256U);
    }
}

static int duck_picture_here(void) {
    return view_takes_pictures() && picture_width && picture_height &&
           picture_item == selected_game();
}

static void duck_centre(u32 item, u32 who, int dx, int dy) {
    u32 tone = duck_cushion[(duck_hash(item_name(item)) >> 8) %
                            (sizeof(duck_cushion) / sizeof(duck_cushion[0]))];
    /* A place with more inside has two more cushions behind it. */
    if (item >= ITEM_NODE && item < ITEM_NEW_COLLECTION) {
        duck_oval(DUCK_CX + dx + 34, DUCK_CY - 16, DUCK_R - 14, DUCK_R - 14, 0xd9e6e3U, 256U);
        duck_oval(DUCK_CX + dx + 18, DUCK_CY - 8, DUCK_R - 7, DUCK_R - 7, 0xecf0e8U, 256U);
    }
    if (duck_opening || pending_launch.kind != PENDING_LAUNCH_NONE) {
        duck_oval(DUCK_CX + dx, DUCK_CY, DUCK_R + 22, DUCK_R + 22, 0xf7e2a0U, 256U);
        duck_oval(DUCK_CX + dx, DUCK_CY, DUCK_R + 11, DUCK_R + 11, DUCK_YELLOW, 256U);
    }
    else duck_oval(DUCK_CX + dx, DUCK_CY, DUCK_R + 7, DUCK_R + 7, DUCK_WHITE, 256U);
    duck_oval(DUCK_CX + dx, DUCK_CY, DUCK_R, DUCK_R, tone, 256U);
    if (duck_picture_here()) {
        int w = (int)picture_width, h = (int)picture_height;
        int x = DUCK_CX + dx - w / 2, y = DUCK_CY + dy - h / 2;
        if (x >= 10 && x + w <= DUCK_W - 10 && y >= 10 && y + h < DUCK_MOVE_ROWS - 10) {
            duck_box(x - 10, y - 10, w + 20, h + 20, 16, DUCK_WHITE, 256U);
            /* The picture is drawn whole or not at all. */
            if (y >= duck_y0 && y + h <= duck_y1)
                art_draw(duck_back + (u32)y * DUCK_W + x, DUCK_W, picture_blocks,
                         picture_width, (u32)h);
            duck_draw_friend(who, DUCK_CX + dx + 76, DUCK_CY + 62 + dy, 112);
        }
    } else {
        duck_draw_friend(who, DUCK_CX + dx - 130, DUCK_CY - 134 + dy, 260);
    }
    duck_badge(item);
}

static void duck_beside(u32 row, int x) {
    duck_oval(x, DUCK_CY + 24, 66, 66, 0xf2f1e6U, 256U);
    duck_draw_friend(duck_who(row), x - 48, DUCK_CY - 26, 96);
}

/* The menu's own letters, in the middle. For the grown-up: a child needs none. */
static void duck_text(int y, const char *text, int scale) {
    u32 length = (u32)string_length(text), most = (u32)(DUCK_W - 40) / (6U * (u32)scale);
    char line[64];
    volatile u8 *screen = fb;
    if (most > sizeof(line) - 1U) most = sizeof(line) - 1U;
    u32 n = 0U;
    for (; n < length && n < most; n++) line[n] = text[n];
    if (n < length && n > 2U) line[n - 1U] = line[n - 2U] = '.';
    line[n] = 0;
    if (y < duck_y0 || y + 8 * scale > duck_y1) return;
    fb = (volatile u8 *)duck_back;
    draw_text_limited((DUCK_W - (int)n * 6 * scale) / 2, y, line, scale, DUCK_INK, n);
    fb = screen;
}

static void duck_mark_fill(int x, int y, int w, int h, u32 colour) { duck_box(x, y, w, h, 0, colour, 256U); }

static void duck_battery(void) {
    (void)draw_bar_marks(duck_mark_fill, 646, 16, 0x5d7286U);
    if (battery_percent < 0 || battery_percent > 100 || !bar_battery()) return;
    u32 tone = charging_state == 1 ? 0x4f9a5cU : battery_percent <= 15 ? 0xd9624fU : 0x5d7286U;
    duck_box(654, 14, 44, 22, 5, tone, 256U);
    duck_box(698, 20, 4, 10, 2, tone, 256U);
    duck_box(657, 17, 38, 16, 3, 0xdcebf0U, 256U);
    duck_box(659, 19, 4 + battery_percent * 30 / 100, 12, 2, tone, 256U);
}

/* ---- a frame ---- */

/* The list a child is in. From Home, where a lock starts, straight to what the
 * grown-up chose. */
static void duck_settle(void) {
    if (!menu_lock || view != VIEW_MENU || menu_page) return;
    view = VIEW_FAVORITES;
    selection = 0U;
    favorite_exit = 0U;
}

static void duck_compose(int from, int to) {
    u32 count;
    duck_y0 = from, duck_y1 = to;
    duck_pond();
    duck_battery();
    count = menu_lock && view != VIEW_MENU && (view != VIEW_FAVORITES || favorites_loaded)
                ? current_count() : 0U;
    if (menu_lock && view == VIEW_MENU && menu_page) count = current_count();
    if (count && selection < count) {
        u32 item = item_on_row(selection);
        int hop = 0;
        static const signed char jump[] = {0, -20, -30, -30, -22, -12, -4, 0};
        if (duck_hop_at) hop = jump[duck_hop_at];
        /* Of two, the other one stands once. */
        if (count > 2U) duck_beside((selection ? selection : count) - 1U, 62);
        if (count > 1U) duck_beside(selection + 1U < count ? selection + 1U : 0U, 658);
        duck_centre(item, duck_who(selection), duck_slide, hop);
        if (to >= DUCK_H) {
            const char *name = item_name(item);
            if (name) duck_text(398, name, 3);
        }
        if (pending_launch.kind != PENDING_LAUNCH_NONE)
            for (int i = 0; i < 3; i++)
                duck_oval(328 + i * 32, 442, 8, 8, DUCK_ORANGE, 256U);
        duck_mascot(14, 366, 104, duck_left);
    } else if (menu_lock && view == VIEW_FAVORITES && favorites_loaded) {
        /* Nothing chosen yet: the duckling waits, and says how to the grown-up. */
        duck_oval(DUCK_CX, DUCK_CY, DUCK_R, DUCK_R, duck_cushion[0], 256U);
        duck_mascot(DUCK_CX - 130, DUCK_CY - 150 + (duck_hop_at ? -16 : 0), 260, duck_left);
        duck_text(398, "GROWN-UPS: HOLD L1 L2 R1 R2, PRESS SELECT", 2);
        duck_text(424, "THEN PRESS Y ON A GAME", 2);
    } else {
        duck_mascot(DUCK_CX - 80, 250, 160, duck_left);
    }
    if (code_state && to >= DUCK_H) {
        duck_box(150, 150, 420, 100, 20, DUCK_WHITE, 256U);
        duck_text(188, code_note, 3);
    }
    duck_y0 = 0, duck_y1 = DUCK_H;
}

static void duck_blit(int from, int to) {
    u32 wait = 0U;
    (void)sys_ioctl(fb_fd, 0x40044620UL /* FBIO_WAIT_VSYNC */, &wait);
    volatile u64 *out = (volatile u64 *)(fb + (u64)(u32)from * RG34XX_FB_STRIDE);
    const u64 *in = (const u64 *)(duck_back + (u32)from * DUCK_W);
    for (u32 i = 0U; i < (u32)(to - from) * DUCK_W / 2U; i++) out[i] = in[i];
    BIRD_PROFILE_RECTANGLE(0, from, DUCK_W, to - from);
    framebuffer_barrier();
}

static void duck_put(int from, int to) {
    duck_compose(from, to);
    duck_blit(from, to);
}

static int duck_moves(void) {
#ifdef LOOK_ANIMATE_AFTER_APPS
    return look_may_animate();
#else
    return 1;
#endif
}

/* What is chosen, as one number: A's glow ends when it changes. */
static u32 duck_place(void) { return (view_code() << 12 ^ selection) + 1U; }

/* Everything a frame shows but the battery, as one number. */
static u32 duck_shows(void) {
    u32 value[] = {duck_place(), current_count(), picture_item, picture_width, duck_opening,
                   duck_turn, (u32)duck_left, (u32)duck_hop_at, (u32)duck_slide,
                   pending_launch.kind, (u32)code_state, (u32)code_wrong, code_length,
                   (u32)favorites_loaded, menu_lock};
    u32 sum = 2166136261U;
    for (u32 i = 0U; i < sizeof(value) / sizeof(value[0]); i++) sum = (sum ^ value[i]) * 16777619U;
    return sum;
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    if (!LOOK_DRAWS) {
        /* Unlocked: the plain menu, drawn whole over the pond first. */
        if (!duck_shown) return 0;
        duck_shown = duck_slide = duck_hop_at = duck_dir = 0;
        duck_opening = 0U;
        draw_screen();
        return 1;
    }
    duck_settle();
    if (duck_opening && duck_opening != duck_place()) duck_opening = 0U;
    if (duck_dir) {
        duck_slide = duck_moves() ? duck_dir * 56 : 0; /* the first step is in this frame */
        duck_hop_at = 0;
        duck_dir = 0;
    }
    u32 sum = duck_shows();
    if (duck_shown && sum == duck_sum) {
        duck_put(0, 40); /* only the battery can differ */
    } else {
        duck_put(0, DUCK_H);
        duck_sum = sum;
    }
    duck_shown = 1;
    duck_next_ms = boot_ms() + DUCK_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the pond. After a game the lock is known. */
static int look_startup(void) {
    if (!look_screen() || !LOOK_DRAWS) return 0;
    if (input_fd >= 0) return 1; /* the whole first frame follows at once */
    duck_compose(0, DUCK_H);
    duck_blit(0, DUCK_H);
    duck_shown = 1;
    pending_render_invalid = 0U;
    return 1;
}

/* A button before the card has said whether the menu is locked. Nobody's press
 * is lost: the plain menu comes, and takes it. A lock found afterwards closes
 * whatever it opened (docs/MENU.md, Locking the menu). */
static int duck_gives_way(void) {
    if (!LOOK_DRAWS) return 1;
    if (lock_known) return 0;
    duck_early = 1;
    (void)look_frame();
    return 1;
}

static void duck_answer(void) {
    duck_turn++;
    duck_opening = 0U;
}

/* A button that has nothing to do here: the friend hops and the duckling peeps. */
static void duck_hop(void) {
    duck_answer();
    chime('1');
    if (!duck_shown) return;
    duck_hop_at = duck_moves() ? 1 : 0;
    (void)look_frame();
}

static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count;
    if (duck_gives_way()) return 0;
    int back = code == BTN_DPAD_LEFT || code == BTN_DPAD_UP || code == H700_BTN_TL ||
               code == H700_BTN_TL2;
    int on = code == BTN_DPAD_RIGHT || code == BTN_DPAD_DOWN || code == H700_BTN_TR ||
             code == H700_BTN_TR2;
    if (!back && !on && code != BTN_WEST) return 0;
    *direction = back ? -1 : 1;
    *steps = 0U;
    if (back || on) duck_left = back;
    count = pending_launch.kind == PENDING_LAUNCH_NONE ? current_count() : 0U;
    if (count < 2U) {
        duck_hop();
        return 1;
    }
    /* X takes any other friend. */
    *steps = code == BTN_WEST ? 1U + random_below(count - 1U) : 1U;
    duck_answer();
    duck_dir = *direction;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (duck_gives_way()) return 0;
    /* Select goes on to the launcher: with L1, L2, R1 and R2 it unlocks. Menu
     * opens the surprise. */
    if (code == BTN_SELECT || code == BTN_MODE) return 0;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) {
        if (code == BTN_EAST && current_count()) { /* A */
            duck_answer();
            duck_opening = duck_place();
            (void)look_frame(); /* glows at once, then the menu does it */
            return 0;
        }
        /* B: back out of a place, never out of the child's own list. */
        if (code == BTN_SOUTH && view != VIEW_FAVORITES) {
            duck_answer();
            duck_dir = -1;
            chime(CHIME_BACK);
            return 2;
        }
    }
    duck_hop();
    return 1;
}

static void look_input(void) {}

static int duck_moving(void) {
    return duck_shown && !saver && !menu_dim_level && (duck_slide || duck_hop_at);
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!duck_moving()) return timeout_ms;
    wait = duck_next_ms > now ? duck_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    if (!duck_moving() || now < duck_next_ms) return;
    duck_next_ms = now + DUCK_FRAME_MS;
    duck_slide = duck_slide * 11 / 16;
    if (duck_hop_at) duck_hop_at = duck_hop_at < 7 ? duck_hop_at + 1 : 0;
    if (duck_hop_at == 7) duck_hop_at = 0;
    duck_put(20, DUCK_MOVE_ROWS);
    duck_sum = duck_shows();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* One thing and no words: a present with the duckling peeping out of it. A
 * opens it on a random favorite. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    (void)v;
    const struct quick_rect at = {130, 40, 590, 440};
    duck_y0 = 0, duck_y1 = DUCK_H;
    duck_box(130, 40, 460, 400, 60, DUCK_ORANGE, 256U);
    duck_box(140, 50, 440, 380, 50, DUCK_WHITE, 256U);
    duck_oval(DUCK_CX, 240, 160, 160, duck_cushion[0], 256U);
    duck_mascot(DUCK_CX - 80, 90, 160, 0);
    duck_box(250, 250, 220, 140, 16, DUCK_PINK, 256U);
    duck_box(236, 228, 248, 44, 14, 0xf6bcb6U, 256U);
    duck_box(342, 228, 36, 162, 4, DUCK_YELLOW, 256U);
    static const int star[3][3] = {{202, 150, 16}, {520, 130, 22}, {512, 316, 14}};
    for (u32 i = 0U; i < 3U; i++) {
        duck_oval(star[i][0], star[i][1], star[i][2], star[i][2] / 3, DUCK_YELLOW, 256U);
        duck_oval(star[i][0], star[i][1], star[i][2] / 3, star[i][2], DUCK_YELLOW, 256U);
    }
    quick_swap(duck_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(duck_back);
    duck_text(90, goodbye_word, 8);
    goodbye_give(duck_back);
}
#endif
