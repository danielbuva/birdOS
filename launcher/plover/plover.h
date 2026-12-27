/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Plover: the menu as a small planet (apps/plover/README.md). Every row is a
 * place on it; a press turns the world until the next one stands on top. Nothing
 * moves at rest. */

#define INK_PAPER 0xfff6ecU
#define INK_TEXT 0x2a2140U
#define INK_SOFT 0x665a7aU
#define INK_BACK 0xfffaf4U
#define INK_HUE 0xd8664fU
/* The hints stand on the pale crust, under the green of the world's rim. */
#define INK_OWN_FOOT
#define LK_MS 170U
#define LK_RADIUS 12
#define LK_IDLE /* covers are read one at a time, when no press waits */
#include "../flock/kit.h"
#include "assets.generated.h"
#define CV_W 156
#define CV_H 152
#define CV_SLOTS 9U
#include "../flock/covers.h"

#define PL_CX (FW / 2)
#define PL_CY 690
#define PL_R 390
#define PL_STEP 3500          /* between two places, 65536 to the full turn */
#define PL_LAND 0x4f8f6aU
#define PL_WHITE 0xffffffU
#define PL_WARM 0xffe8d6U
#define PL_DOOR 0x4a2f4fU

static const u32 pl_hues[] = {0xff8a65U, 0xffd166U, 0x7bdff2U, 0xb2f7a0U, 0xf7a1c4U, 0xc3aefcU,
                              0xffe29aU, 0x9fd8cbU, 0xf4978eU};

#define PL_NIGHT 0x2a2140U
#define PL_CREAM 0xfff3e2U
#define PL_LIT 0xffdf7aU
#define PL_RIM 0x97c2a8U

static u32 pl_dark(u32 tone) { return ink_mix(tone, PL_NIGHT, 62U); }
static u32 pl_pale(u32 tone) { return ink_mix(tone, PL_WHITE, 84U); }

/* A filled shape with smooth edges, its corners in 16ths of a pixel: two lines
 * through each row, each with its ends to the 16th. Only where a line starts and
 * ends is written down; a running sum gives the cover of every pixel. */
static void pl_poly(const int (*p)[2], int n, u32 tone, u32 share) {
    static short step[FW + 2];
    int left = p[0][0], right = p[0][0], top = p[0][1], low = p[0][1];
    for (int i = 1; i < n; i++) {
        if (p[i][0] < left) left = p[i][0];
        if (p[i][0] > right) right = p[i][0];
        if (p[i][1] < top) top = p[i][1];
        if (p[i][1] > low) low = p[i][1];
    }
    left >>= 4, right = (right + 15) >> 4, top >>= 4, low = (low + 15) >> 4;
    if (left < 0) left = 0;
    if (right > ink_w) right = ink_w;
    if (top < ink_top) top = ink_top;
    if (low > ink_end) low = ink_end;
    if (left >= right) return;
    for (int x = left; x <= right + 1; x++) step[x] = 0;
    for (int y = top; y < low; y++) {
        for (int line = 3; line < 16; line += 8) { /* two lines a row */
            int at[12], found = 0, sy = y * 16 + line;
            for (int i = 0; i < n; i++) {
                const int *a = p[i], *b = p[(i + 1) % n];
                if ((a[1] <= sy && b[1] > sy) || (b[1] <= sy && a[1] > sy)) {
                    int x = a[0] + (b[0] - a[0]) * (sy - a[1]) / (b[1] - a[1]);
                    int j = found++;
                    while (j && at[j - 1] > x) at[j] = at[j - 1], j--;
                    at[j] = x;
                }
            }
            for (int i = 0; i + 1 < found; i += 2) {
                int from = at[i] < left * 16 ? left * 16 : at[i];
                int to = at[i + 1] > right * 16 ? right * 16 : at[i + 1];
                if (from >= to) continue;
                step[from >> 4] = (short)(step[from >> 4] + 16 - (from & 15));
                step[(from >> 4) + 1] = (short)(step[(from >> 4) + 1] + (from & 15));
                step[to >> 4] = (short)(step[to >> 4] - 16 + (to & 15));
                step[(to >> 4) + 1] = (short)(step[(to >> 4) + 1] - (to & 15));
            }
        }
        u32 *out = ink_to + y * ink_w;
        int cover = 0;
        for (int x = left; x < right; x++) {
            cover += step[x];
            step[x] = 0;
            if (cover == 32 && share == 256U) out[x] = tone;
            else if (cover) out[x] = ink_mix(out[x], tone, (u32)cover * share >> 5);
        }
        step[right] = 0, step[right + 1] = 0;
    }
}

/* A round dot with a smooth rim: each row's middle filled, only its two ends
 * measured. */
static void pl_disc(float x, float y, float r, u32 tone) {
    int top = (int)(y - r - 1.0f), low = (int)(y + r + 2.0f);
    if (top < ink_top) top = ink_top;
    if (low > ink_end) low = ink_end;
    for (int row = top; row < low; row++) {
        float dy = (float)row + 0.5f - y, reach = (r + 0.5f) * (r + 0.5f) - dy * dy;
        if (reach <= 0.0f) continue;
        float half = ink_sqrt(reach);
        int from = (int)(x - half), to = (int)(x + half) + 1;
        if (from < 0) from = 0;
        if (to > ink_w) to = ink_w;
        u32 *out = ink_to + row * ink_w;
        float sure = (r - 0.5f) * (r - 0.5f) - dy * dy;
        float inner = sure > 0.0f ? ink_sqrt(sure) : 0.0f;
        int solid0 = (int)(x - inner) + 1, solid1 = (int)(x + inner) - 1;
        for (int px = from; px < to; px++) {
            if (px >= solid0 && px < solid1) {
                out[px] = tone;
                continue;
            }
            float dx = (float)px + 0.5f - x, d = r + 0.5f - ink_sqrt(dx * dx + dy * dy);
            if (d >= 1.0f) out[px] = tone;
            else if (d > 0.0f) out[px] = ink_mix(out[px], tone, (u32)(d * 256.0f));
        }
    }
}

/* Where a place stands: its foot, how far it leans with the world and its size.
 * Everything on it is measured from the foot, up being minus. */
struct pl_stand {
    int x, y, sin, cos, size; /* x and y in 16ths */
};

static void pl_at(const struct pl_stand *s, int lx, int ly, int out[2]) {
    lx = lx * s->size / 16, ly = ly * s->size / 16; /* in 16ths */
    out[0] = s->x + (int)(((long)lx * s->cos - (long)ly * s->sin) >> 15);
    out[1] = s->y + (int)(((long)lx * s->sin + (long)ly * s->cos) >> 15);
}

static void pl_shape(const struct pl_stand *s, const signed short (*p)[2], int n, u32 tone, u32 share) {
    int at[8][2];
    for (int i = 0; i < n; i++) pl_at(s, p[i][0], p[i][1], at[i]);
    pl_poly(at, n, tone, share);
}

static void pl_rect(const struct pl_stand *s, int x0, int y0, int x1, int y1, u32 tone) {
    const signed short p[4][2] = {{(short)x0, (short)y0}, {(short)x1, (short)y0},
                                  {(short)x1, (short)y1}, {(short)x0, (short)y1}};
    pl_shape(s, p, 4, tone, 256U);
}

static void pl_dot(const struct pl_stand *s, int x, int y, int r, u32 tone) {
    int at[2];
    pl_at(s, x, y, at);
    pl_disc((float)at[0] / 16.0f, (float)at[1] / 16.0f, (float)(r * s->size) / 256.0f, tone);
}

/* A door or window with a round top. */
static void pl_arch(const struct pl_stand *s, int x, int top, int half, int low, u32 tone) {
    pl_dot(s, x, top + half, half, tone);
    pl_rect(s, x - half, top + half, x + half, low, tone);
}

/* The row's sign on a round cream plate. */
static void pl_sign(const struct pl_stand *s, int y, u32 icon) {
    int at[2];
    pl_dot(s, 0, y, 19, PL_NIGHT);
    pl_dot(s, 0, y, 17, PL_CREAM);
    pl_at(s, 0, y, at);
    ink_icon((at[0] + 8) / 16, (at[1] + 8) / 16, icon, 25 * s->size / 256, PL_NIGHT);
}

/* A game's place: its cover on a board, on two posts, leaning with the world.
 * `lit` lights the board's edge when it is the chosen one. */
static void pl_board(const struct pl_stand *s, const struct cv_cover *art, u32 row, u32 lit) {
    u32 hue = fk_hue(row, pl_hues, 9U);
    static const signed short shadow[8][2] = {{-40, 2}, {-22, -3}, {30, -3}, {58, 2},
                                              {52, 9},  {26, 12},  {-22, 12}, {-38, 8}};
    pl_shape(s, shadow, 8, PL_NIGHT, 60U);
    /* The cover in the board's own measure: 84 by 82 at the most, clear of the
     * words above. */
    int w = art && art->w ? art->w : 3, h = art && art->w ? art->h : 4;
    int bw = 84, bh = h * 84 / w;
    if (bh > 82) bh = 82, bw = w * 82 / h;
    int low = -20, top = low - bh;
    pl_rect(s, -26, low, -18, 4, 0x8a5c3cU);
    pl_rect(s, 18, low, 26, 4, 0x6b4330U);
    pl_rect(s, -bw / 2 - 6, top - 6, bw / 2 + 6, low + 6,
            ink_mix(pl_dark(hue), PL_CREAM, lit > 256U ? 256U : lit));
    pl_rect(s, -bw / 2 - 2, top - 2, bw / 2 + 2, low + 2, hue);
    if (!art || !art->w) return; /* a bare board until its cover is read */
    /* The cover turned and sized with the board: each screen pixel looked up
     * in the board's own directions. */
    int corner[4][2];
    pl_at(s, -bw / 2, top, corner[0]);
    pl_at(s, bw / 2, top, corner[1]);
    pl_at(s, bw / 2, low, corner[2]);
    pl_at(s, -bw / 2, low, corner[3]);
    int x0 = corner[0][0], x1 = x0, y0 = corner[0][1], y1 = y0;
    for (int i = 1; i < 4; i++) {
        if (corner[i][0] < x0) x0 = corner[i][0];
        if (corner[i][0] > x1) x1 = corner[i][0];
        if (corner[i][1] < y0) y0 = corner[i][1];
        if (corner[i][1] > y1) y1 = corner[i][1];
    }
    x0 >>= 4, y0 >>= 4, x1 = (x1 >> 4) + 1, y1 = (y1 >> 4) + 1;
    if (x0 < 0) x0 = 0;
    if (y0 < ink_top) y0 = ink_top;
    if (x1 > ink_w) x1 = ink_w;
    if (y1 > ink_end) y1 = ink_end;
    /* The board on screen, in 16ths: its width and height. */
    int sw = bw * s->size / 16, sh = bh * s->size / 16;
    if (sw < 16 || sh < 16) return;
    int ox = corner[0][0], oy = corner[0][1];
    long du = ((long)art->w << 16) / sw, dv = ((long)art->h << 16) / sh;
    for (int y = y0; y < y1; y++) {
        u32 *out = ink_to + y * ink_w;
        long px = x0 * 16 + 8 - ox, py = y * 16 + 8 - oy;
        long u = (px * s->cos + py * s->sin) >> 15, v = (py * s->cos - px * s->sin) >> 15;
        for (int x = x0; x < x1; x++, u = ((px += 16) * s->cos + py * s->sin) >> 15,
                 v = (py * s->cos - px * s->sin) >> 15) {
            if (u < 0 || v < 0 || u >= sw || v >= sh) continue;
            long fu = u * du - 32768, fv = v * dv - 32768;
            if (fu < 0) fu = 0;
            if (fv < 0) fv = 0;
            int ax = (int)(fu >> 16), ay = (int)(fv >> 16);
            int bx = ax + 1 < art->w ? ax + 1 : ax, by = ay + 1 < art->h ? ay + 1 : ay;
            u32 right = (u32)(fu >> 8) & 255U, down = (u32)(fv >> 8) & 255U;
            out[x] = 0xff000000U |
                     ink_mix(ink_mix(art->pixel[ay * CV_W + ax], art->pixel[ay * CV_W + bx], right),
                             ink_mix(art->pixel[by * CV_W + ax], art->pixel[by * CV_W + bx], right),
                             down);
        }
    }
}

/* A house, a tower, a tree or a hall by the row. The light comes from the left:
 * the right of everything is in shade. `lit` is how brightly its windows burn,
 * 0 to 256, and `rise` how far the smoke and the flag have got. */
static void pl_place(const struct pl_stand *s, u32 row, u32 icon, u32 lit, int rise) {
    u32 hue = fk_hue(row, pl_hues, 9U), dark = pl_dark(hue), pale = pl_pale(hue);
    u32 window = ink_mix(0x55406eU, PL_LIT, lit);
    /* The shadow it casts on the ground. */
    static const signed short shadow[8][2] = {{-40, 2}, {-22, -3}, {30, -3}, {58, 2},
                                              {52, 9},  {26, 12},  {-22, 12}, {-38, 8}};
    pl_shape(s, shadow, 8, PL_NIGHT, 60U);
    switch (row & 3U) {
    case 0: { /* a house */
        static const signed short roof[3][2] = {{-46, -58}, {0, -104}, {46, -58}};
        static const signed short shade[3][2] = {{0, -104}, {46, -58}, {0, -58}};
        pl_rect(s, 18, -96, 29, -68, PL_DOOR);
        pl_rect(s, 16, -100, 31, -94, 0x7c5578U);
        pl_rect(s, -34, -60, 34, 6, hue);
        pl_rect(s, 14, -60, 34, 6, dark);
        pl_shape(s, roof, 3, 0x7c4f73U, 256U);
        pl_shape(s, shade, 3, PL_DOOR, 256U);
        pl_rect(s, -34, -58, 34, -53, pl_dark(dark));
        pl_dot(s, 0, -76, 8, PL_CREAM);
        pl_dot(s, 0, -76, 6, window);
        pl_arch(s, -20, -22, 7, 6, PL_DOOR);
        pl_rect(s, 8, -20, 26, -6, PL_CREAM);
        pl_rect(s, 10, -18, 24, -8, window);
        pl_rect(s, 16, -18, 18, -8, PL_CREAM);
        pl_sign(s, -40, icon);
        if (lit)
            for (int k = 0; k < 3; k++)
                pl_dot(s, 30 + k * 9, -103 - k * 3 - rise / 96, 3 + k,
                       ink_mix(0xa791b8U, PL_CREAM, (u32)(200 - k * 60)));
        break;
    }
    case 1: { /* a tower */
        const signed short flag[3][2] = {{1, -146}, {(short)(24 - (256 - rise) / 40), -140},
                                         {1, -133}};
        pl_rect(s, -2, -148, 2, -116, PL_CREAM);
        pl_shape(s, flag, 3, 0xff6f61U, 256U);
        pl_dot(s, 0, -96, 25, hue);
        pl_rect(s, -25, -96, 25, 6, hue);
        pl_rect(s, 8, -96, 25, 6, dark);
        pl_rect(s, -30, -98, 30, -90, PL_DOOR);
        pl_arch(s, 0, -87, 6, -68, PL_CREAM);
        pl_arch(s, 0, -85, 4, -70, window);
        pl_arch(s, 0, -26, 10, 6, PL_DOOR);
        pl_dot(s, 4, -10, 2, PL_LIT);
        pl_sign(s, -47, icon);
        break;
    }
    case 2: { /* a tree with a swing of fruit */
        static const signed short trunk[4][2] = {{-5, -50}, {5, -50}, {9, 6}, {-9, 6}};
        pl_shape(s, trunk, 4, 0x8a5c3cU, 256U);
        pl_rect(s, 1, -46, 5, 4, 0x6b4330U);
        pl_dot(s, -22, -52, 23, dark);
        pl_dot(s, 24, -50, 24, dark);
        pl_dot(s, 2, -76, 38, dark);
        pl_dot(s, -25, -55, 20, hue);
        pl_dot(s, 21, -54, 20, hue);
        pl_dot(s, -2, -80, 34, hue);
        pl_dot(s, -14, -92, 13, pale);
        pl_dot(s, -29, -62, 6, pale);
        static const signed char fruit[5][2] = {{-27, -48}, {26, -62}, {18, -99}, {-24, -77}, {31, -42}};
        for (int k = 0; k < 5; k++) pl_dot(s, fruit[k][0], fruit[k][1], 4, lit ? PL_LIT : PL_CREAM);
        pl_sign(s, -70, icon);
        break;
    }
    default: { /* a domed hall */
        pl_rect(s, -2, -96, 2, -78, PL_CREAM);
        pl_dot(s, 0, -96, 4, window);
        pl_dot(s, 0, -48, 34, hue);
        pl_dot(s, -12, -62, 9, pale);
        pl_rect(s, -46, -48, 46, 6, hue);
        pl_rect(s, 22, -48, 46, 6, dark);
        pl_rect(s, -51, -52, 51, -44, PL_CREAM);
        for (int k = 0; k < 4; k++) {
            int x = k < 2 ? -40 + k * 13 : 17 + (k - 2) * 13;
            pl_rect(s, x, -42, x + 7, 0, PL_CREAM);
            pl_rect(s, x + 5, -42, x + 7, 0, 0xd9c6b8U);
        }
        pl_arch(s, 0, -10, 8, 6, window);
        pl_rect(s, -52, 0, 52, 7, 0xd9c6b8U);
        pl_rect(s, -52, 0, 22, 4, PL_CREAM);
        pl_sign(s, -28, icon);
        break;
    }
    }
}

/* Sky, stars and the planet's body never move: painted once and kept. The world
 * is lit from the upper left, and the air around it glows in two flat bands. */
static void pl_paint_world(void) {
    fk_gradient(0, 0, FW, FH, 0x191c47U, 0xcc7280U);
    for (int k = 0; k < 70; k++) {
        u32 h = (u32)k * 2654435761U;
        h = (h ^ h >> 15) * 0x2c1b3c6dU;
        int x = (int)(h % FW), y = 44 + (int)((h >> 12) % 226U);
        u32 share = 250U - (u32)y * 3U / 4U;
        if (k % 11 == 0) { /* a brighter one, with its cross of light */
            ink_fill(x - 3, y, x + 4, y + 1, 0xfff4e0U, share * 3U / 4U);
            ink_fill(x, y - 3, x + 1, y + 4, 0xfff4e0U, share * 3U / 4U);
            ink_fill(x - 1, y - 1, x + 2, y + 2, 0xfff4e0U, share);
        } else
            ink_fill(x, y, x + 2, y + 2, 0xd8d4f0U, share);
    }
    for (int y = PL_CY - PL_R - 48; y < FH; y++) {
        u32 *out = ink_to + y * FW;
        for (int x = 0; x < FW; x++) {
            float dx = (float)(x - PL_CX), dy = (float)(y - PL_CY);
            float d = ink_sqrt(dx * dx + dy * dy) - (float)PL_R;
            if (d >= 44.0f) continue;
            if (d >= 24.0f) out[x] = ink_mix(out[x], 0xffd9c4U, 22U);
            else if (d >= 9.0f) out[x] = ink_mix(out[x], 0xffd9c4U, 46U);
            else {
                float lx = dx + 46.0f, ly = dy + 26.0f;
                float far = ink_sqrt(lx * lx + ly * ly) - (float)(PL_R - 14);
                u32 land = far > 0.0f && dx > -60.0f ? 0x417a63U : PL_LAND;
                u32 tone = d > -10.0f ? (dx < 40.0f ? PL_RIM : 0x6ca58cU) : land;
                if (d >= 8.0f) out[x] = ink_mix(out[x], tone, (u32)((9.0f - d) * 256.0f));
                else out[x] = tone;
            }
        }
    }
}

static void pl_world(void) {
    static u32 kept[FW * FH] __attribute__((aligned(16)));
    static int painted;
    if (!painted) {
        pl_paint_world();
        for (int i = 0; i < FW * FH; i++) kept[i] = ink_to[i];
        painted = 1;
        return;
    }
    for (int i = 0; i < FW * FH; i++) ink_to[i] = kept[i];
}

/* Fields, ponds and bushes on the face of the world, which turn under the places. */
static void pl_ground(int turned) {
    static const struct { short at, deep; u8 r, kind; } spot[] = {
        {-5200, 78, 40, 0}, {-2600, 150, 26, 1}, {-900, 62, 17, 0}, {1500, 118, 34, 2},
        {3900, 70, 24, 0}, {6100, 140, 30, 1},   {8200, 90, 20, 0},
    };
    for (u32 i = 0U; i < sizeof(spot) / sizeof(spot[0]); i++) {
        /* The seven spots come round again every four places. */
        int a = ((spot[i].at + 7000 - turned) % (4 * PL_STEP) + 4 * PL_STEP) % (4 * PL_STEP) - 7000;
        int reach = PL_R - spot[i].deep;
        float x = (float)(PL_CX + fk_sin(a) * reach / 32768);
        float y = (float)(PL_CY - fk_cos(a) * reach / 32768);
        float r = (float)spot[i].r;
        if (spot[i].kind == 2) { /* a pond */
            pl_disc(x, y, r, 0x9fd4d6U);
            pl_disc(x + 3, y + 4, r - 6, 0x6fb6c9U);
        } else if (spot[i].kind) { /* a field */
            pl_disc(x, y, r, 0x77b37cU);
            pl_disc(x + 5, y + 5, r - 9, 0x66a36fU);
        } else { /* bushes */
            pl_disc(x + 3, y + 3, r * 0.7f, 0x356b56U);
            pl_disc(x - r * 0.55f, y + 3, r * 0.45f, 0x356b56U);
            pl_disc(x, y, r * 0.7f, 0x6fae78U);
            pl_disc(x - r * 0.6f, y + 1, r * 0.45f, 0x6fae78U);
        }
    }
}

/* The places over the top of the world, the chosen one highest and largest, each
 * standing out from the ground. A list has ends; Home goes all the way round
 * when there are places enough. */
static void pl_places(const struct fk *s) {
    int n = (int)s->count;
    for (int j = 0; j < 7; j++) {
        /* The farthest first, so that the chosen one is in front. */
        int k = (j & 1 ? 1 : -1) * (3 - j / 2);
        struct fk_row row;
        int i = (int)s->sel + k;
        if (s->home && n >= 7) i = ((i % n) + n) % n;
        else if (i < 0 || i >= n) continue;
        if (!fk_row((u32)i, &row)) continue;
        int moved = k * 256 - s->off;
        int angle = moved * PL_STEP / 256;
        int sn = fk_sin(angle), cs = fk_cos(angle);
        struct pl_stand at = {PL_CX * 16 + sn * (PL_R + 3) / 2048,
                              PL_CY * 16 - cs * (PL_R + 3) / 2048, sn, cs, 0};
        if (at.x < -60 * 16 || at.x > (FW + 60) * 16 || at.y > FH * 16) continue;
        int far = moved < 0 ? -moved : moved;
        at.size = 244 + (far < 256 ? (256 - far) * 116 / 256 : 0);
        u32 lit = far < 256 ? (u32)(256 - far) : 0U;
        u32 item = item_on_row((u32)i);
        if (item < ITEM_MEDIA && pictures_installed) {
            const struct cv_cover *art = cv_get(item);
            if (!art || art->w) {
                at.size = at.size * 9 / 8;
                pl_board(&at, art, (u32)i, lit);
                continue;
            }
        }
        pl_place(&at, (u32)i, row.icon, lit, s->t);
    }
}

static void ink_own_foot(void) {
    ink_fill(0, 0, INK_SW, INK_SH - INK_FOOT, INK_BACK, 256U);
    ink_fill(0, 0, INK_SW, 3, PL_LAND, 256U);
    ink_fill(0, 3, INK_SW, 5, PL_RIM, 256U);
}

static void lk_draw(const struct fk *s) {
    char words[96], line[64], behind[9][48];
    struct fk_row row;
    struct fk_game game;
    pl_world();
    pl_ground((int)s->sel * PL_STEP - s->off * PL_STEP / 256);
    if (s->count) (void)cv_get(item_on_row(s->sel)); /* its cover first */
    pl_places(s);
    int right = ink_status(FW - 16, 24, PL_WHITE);
    const char *title = s->home ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words))
                                : ink_place(s->root, words, sizeof(words));
    (void)ink_text(&plover_note, 16, 24, title, PL_WARM, right - 30);
    if (!s->count || !fk_row(s->sel, &row)) return;
    int is_game = !s->home && fk_game(&game);
    if (is_game) {
        /* A billboard: the picture and what is known, over the planet. */
        ink_box(28, 52, FW - 20, 224, 16, 0x6c3f66U);
        ink_box(24, 46, FW - 24, 218, 14, 0x7c5c8cU);
        ink_box(27, 49, FW - 27, 215, 12, 0x1d1a3cU);
        const struct cv_cover *art = cv_get(item_on_row(s->sel));
        int shown = art && art->w;
        if (shown) cv_put(art, 36 + 78 - art->w / 2, 132 - art->h / 2);
        int x = shown ? 212 : 44, room = FW - 44 - x;
        (void)ink_text(&plover_title, x, 84, row.name, PL_WHITE, room);
        join_facts(line, sizeof(line), game.system, ", ", game.year);
        (void)ink_text(&plover_note, x, 126, line, PL_WARM, room);
        join_facts(line, sizeof(line), game.genre, ", ", game.maker);
        (void)ink_text(&plover_note, x, 152, line, PL_WARM, room);
        if (game.players[0])
            (void)ink_text(&plover_note, x, 178, ink_note(game.players, words, sizeof(words)),
                           0xcfe3ffU, room);
    } else {
        (void)fk_text_c(&plover_big, FW / 2, 76, row.name, PL_WHITE, FW - 60);
        if (fk_game(&game)) { /* a game on Home: its console under its name */
            (void)fk_text_c(&plover_note, FW / 2, 114, game.system, PL_WARM, FW - 60);
        } else if (row.value[0]) {
            (void)fk_text_c(&plover_title, FW / 2, 122, row.value, PL_WARM, FW - 60);
        } else {
            u32 n = fk_behind(s->sel, behind, 9U), length = 0U;
            for (u32 i = 0U; i < n; i++) {
                if (length && length + 4U < sizeof(words))
                    words[length++] = ' ', words[length++] = ' ', words[length++] = ' ';
                for (u32 j = 0U; behind[i][j] && length + 1U < sizeof(words); j++)
                    words[length++] = behind[i][j];
            }
            words[length] = 0;
            (void)fk_text_c(&plover_note, FW / 2, 118, words, PL_WARM, FW - 60);
        }
    }
    if (row.star) ink_icon(FW - 46, 66, XI_STAR, 28, 0xffd166U);
    u32 length = append_number(words, 0U, s->sel + 1U);
    words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
    length = append_number(words, length, s->count);
    words[length] = 0;
    int half = ink_width(&plover_note, words) / 2 + 14;
    ink_box(FW / 2 - half, 403, FW / 2 + half, 429, 13, 0x2f5a4cU);
    (void)fk_text_c(&plover_note, FW / 2, 416, words, PL_WHITE, 200);
}

static void lk_start(void) {
    pl_world();
    pl_ground(0);
}
