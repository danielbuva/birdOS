/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roost's flock: a few thousand starlings that take the shape of a mask, on
 * the processor alone. Whole numbers only, no allocation, no library.
 *
 * A bird knows four things: where it wants to be, what the birds around it do
 * on average, how crowded its corner is, and whether a turning wave is passing.
 * The averages live on a grid, so the cost grows with the birds and not with
 * pairs of birds. A new shape reaches the birds one after another, from the
 * side the person pressed towards, which is how a real flock turns.
 *
 * The includer provides u8, u16, u32, u64 and int, and flock-assets.generated.h. */

#define FLOCK_MAX 4000
#define FLOCK_W 720
#define FLOCK_H 480
#define FLOCK_ONE 16                /* positions are in sixteenths of a pixel */
#define FLOCK_SPRITE_W 8
#define FLOCK_SPRITE_H 7
#define FLOCK_CELL_X 47             /* 16-pixel cells, one spare on each side */
#define FLOCK_CELL_Y 32
#define FLOCK_WAVE_X 25             /* 32-pixel cells for the turning wave */
#define FLOCK_WAVE_Y 17
#define FLOCK_TILES_Y (FLOCK_H / 16)
#define FLOCK_PACE 14               /* fastest a bird flies, pixels a frame */

typedef u32 flock_four __attribute__((vector_size(16), may_alias, aligned(4)));

static struct {
    short x, y, vx, vy;             /* now */
    short tx, ty;                   /* where it is flying to */
    short nx, ny;                   /* where the news will send it */
    u8 wait, phase;                 /* frames until the news arrives */
} flock_bird[FLOCK_MAX];
static u32 flock_count, flock_frame, flock_random = 0x2545f491U;
static int flock_landing, flock_still;

static u16 flock_near[FLOCK_CELL_X * FLOCK_CELL_Y];
static int flock_sum_x[FLOCK_CELL_X * FLOCK_CELL_Y];
static int flock_sum_y[FLOCK_CELL_X * FLOCK_CELL_Y];
static short flock_flow_x[FLOCK_CELL_X * FLOCK_CELL_Y];
static short flock_flow_y[FLOCK_CELL_X * FLOCK_CELL_Y];
static int flock_wave[2][FLOCK_WAVE_X * FLOCK_WAVE_Y];
static u32 flock_wave_at;

/* What was drawn last, to take it away again. */
static u32 flock_drawn[FLOCK_MAX];  /* x | y << 16 */
static u32 flock_drawn_count;
static u64 flock_dirty[FLOCK_TILES_Y]; /* 16x16 tiles that changed */

static u32 flock_alpha[FLOCK_HEADINGS * FLOCK_POSES][FLOCK_SPRITE_H][FLOCK_SPRITE_W]
    __attribute__((aligned(16)));

static u32 flock_rand(void) {
    u32 v = flock_random;
    v ^= v << 13, v ^= v >> 17, v ^= v << 5;
    return flock_random = v;
}

static void flock_prepare(void) {
    for (u32 s = 0U; s < FLOCK_HEADINGS * FLOCK_POSES; s++)
        for (u32 y = 0U; y < FLOCK_SPRITE_H; y++)
            for (u32 x = 0U; x < FLOCK_SPRITE_W; x++) {
                u32 a = flock_sprite[s][y][x];
                flock_alpha[s][y][x] = a + (a >> 7);
            }
}

/* ---- shapes ---- */

static short flock_goal[FLOCK_MAX][2];

/* count places spread evenly over a 64x64 one-bit mask drawn size pixels wide
 * with its middle at cx, cy. The sequence (R2) covers evenly however many are
 * taken, so no positions are stored. */
static void flock_places(const u8 *mask, int cx, int cy, int size, u32 count) {
    u32 u = 0x80000000U, v = 0x80000000U, n = 0U;
    int left = (cx - size / 2) * FLOCK_ONE, top = (cy - size / 2) * FLOCK_ONE;
    for (u32 tries = 0U; n < count && tries < count * 40U; tries++) {
        u32 mx = u >> 26, my = v >> 26;
        if (mask[my * 8U + mx / 8U] >> (7U - mx % 8U) & 1U) {
            flock_goal[n][0] = (short)(left + (int)((u >> 16) * (u32)(size * FLOCK_ONE) >> 16));
            flock_goal[n][1] = (short)(top + (int)((v >> 16) * (u32)(size * FLOCK_ONE) >> 16));
            n++;
        }
        u += 0xc13fa9a9U, v += 0x91e10da5U;
    }
    for (; n < count; n++) /* an empty mask */
        flock_goal[n][0] = (short)(cx * FLOCK_ONE), flock_goal[n][1] = (short)(cy * FLOCK_ONE);
}

/* Orders 0..count-1 into out by where each point stands within its own set,
 * column by column, every other column upwards. Flying k-th to k-th keeps
 * neighbours together, so a shape flows into the next. */
static void flock_order(const short *points, u32 stride, u32 count, u16 *out) {
    static u16 bucket[1024 + 1], key[FLOCK_MAX];
    int min_x = 32767, max_x = -32768, min_y = 32767, max_y = -32768;
    for (u32 i = 0U; i < count; i++) {
        const short *p = points + i * stride;
        if (p[0] < min_x) min_x = p[0];
        if (p[0] > max_x) max_x = p[0];
        if (p[1] < min_y) min_y = p[1];
        if (p[1] > max_y) max_y = p[1];
    }
    u32 step_x = (32U << 16) / (u32)(max_x - min_x + 1);
    u32 step_y = (32U << 16) / (u32)(max_y - min_y + 1);
    for (u32 i = 0U; i < 1025U; i++) bucket[i] = 0U;
    for (u32 i = 0U; i < count; i++) {
        const short *p = points + i * stride;
        u32 column = (u32)(p[0] - min_x) * step_x >> 16;
        u32 row = (u32)(p[1] - min_y) * step_y >> 16;
        key[i] = (u16)(column * 32U + (column & 1U ? 31U - row : row));
        bucket[key[i] + 1U]++;
    }
    for (u32 i = 1U; i < 1025U; i++) bucket[i] = (u16)(bucket[i] + bucket[i - 1U]);
    for (u32 i = 0U; i < count; i++) out[bucket[key[i]]++] = (u16)i;
}

/* Hands the places in flock_goal to the birds. dx, dy: the way the person
 * pressed (-1, 0, 1). The birds furthest that way hear first. */
static void flock_assign(int dx, int dy) {
    static u16 bird_order[FLOCK_MAX], goal_order[FLOCK_MAX];
    flock_order(&flock_bird[0].x, sizeof(flock_bird[0]) / sizeof(short), flock_count, bird_order);
    flock_order(&flock_goal[0][0], 2U, flock_count, goal_order);
    for (u32 k = 0U; k < flock_count; k++) {
        u32 i = bird_order[k], g = goal_order[k];
        int behind = 0;
        if (dx) behind = dx > 0 ? FLOCK_W - flock_bird[i].x / FLOCK_ONE : flock_bird[i].x / FLOCK_ONE - 240;
        if (dy) behind = dy > 0 ? FLOCK_H - flock_bird[i].y / FLOCK_ONE - 60 : flock_bird[i].y / FLOCK_ONE - 60;
        if (behind < 0) behind = 0;
        flock_bird[i].nx = flock_goal[g][0];
        flock_bird[i].ny = flock_goal[g][1];
        flock_bird[i].wait = (u8)(1U + (u32)behind / 24U + (flock_rand() & 3U));
    }
    flock_still = 0;
}

/* A push into the turning wave at a pixel. */
static void flock_ripple(int x, int y, int strength) {
    int cx = x / 32, cy = y / 32;
    for (int j = -1; j <= 1; j++)
        for (int i = -1; i <= 1; i++) {
            int a = cx + i, b = cy + j;
            if (a < 1 || b < 1 || a >= FLOCK_WAVE_X - 1 || b >= FLOCK_WAVE_Y - 1) continue;
            flock_wave[flock_wave_at][b * FLOCK_WAVE_X + a] += i || j ? strength / 2 : strength;
        }
}

/* The flock as it first appears: already in the shape. */
static void flock_begin(u32 count, const u8 *mask, int cx, int cy, int size) {
    flock_count = count > FLOCK_MAX ? FLOCK_MAX : count;
    flock_places(mask, cx, cy, size, flock_count);
    for (u32 i = 0U; i < flock_count; i++) {
        u32 r = flock_rand();
        flock_bird[i].x = flock_bird[i].tx = flock_bird[i].nx = flock_goal[i][0];
        flock_bird[i].y = flock_bird[i].ty = flock_bird[i].ny = flock_goal[i][1];
        flock_bird[i].vx = (short)((int)(r & 31U) - 16);
        flock_bird[i].vy = (short)((int)(r >> 8 & 15U) - 8);
        flock_bird[i].wait = 0U;
        flock_bird[i].phase = (u8)(r >> 16);
    }
    flock_landing = flock_still = 0;
}

/* A new shape. The flock opens up, then closes on it. */
static int flock_clamp(int v, int limit);
static void flock_form(const u8 *mask, int cx, int cy, int size, int dx, int dy) {
    flock_places(mask, cx, cy, size, flock_count);
    flock_landing = 0;
    flock_assign(dx, dy);
    for (u32 i = 0U; i < flock_count; i++) {
        /* A kick away from the middle and a little around it. */
        int ox = flock_bird[i].x / FLOCK_ONE - cx, oy = flock_bird[i].y / FLOCK_ONE - cy;
        flock_bird[i].vx = (short)flock_clamp(flock_bird[i].vx + (ox - oy) / 3, FLOCK_PACE * FLOCK_ONE);
        flock_bird[i].vy = (short)flock_clamp(flock_bird[i].vy + (oy + ox) / 3 - 10, FLOCK_PACE * FLOCK_ONE);
    }
    flock_ripple(cx - dx * size / 2, cy - dy * size / 2, 900);
}

/* Down to roost: a few on the two wires, the rest into the reeds. */
static void flock_land(void) {
    for (u32 i = 0U; i < flock_count; i++) {
        u32 r = flock_rand();
        int x = (int)(r % (FLOCK_W - 16U)) + 4, y;
        if (i % 8U == 0U && i < 1600U) {
            u32 wire = i / 8U & 1U;
            y = flock_wire_y(wire, x) - 5;
        } else {
            y = 438 + (int)((r >> 16) % 16U); /* above the hints */
        }
        flock_goal[i][0] = (short)(x * FLOCK_ONE);
        flock_goal[i][1] = (short)(y * FLOCK_ONE);
    }
    flock_assign(0, -1);
    flock_landing = 1;
}

/* ---- a frame ---- */

static int flock_clamp(int v, int limit) { return v > limit ? limit : v < -limit ? -limit : v; }

static void flock_step_wave(void) {
    const int *now = flock_wave[flock_wave_at];
    int *next = flock_wave[flock_wave_at ^ 1U];
    for (int y = 1; y < FLOCK_WAVE_Y - 1; y++)
        for (int x = 1; x < FLOCK_WAVE_X - 1; x++) {
            int at = y * FLOCK_WAVE_X + x;
            int v = (now[at - 1] + now[at + 1] + now[at - FLOCK_WAVE_X] + now[at + FLOCK_WAVE_X]) / 2 -
                    next[at];
            next[at] = v - v / 12;
        }
    flock_wave_at ^= 1U;
}

/* Moves every bird once. Returns 0 once all sit on their perches. */
static int flock_step(void) {
    int cells = FLOCK_CELL_X * FLOCK_CELL_Y;
    int busy = 0;
    if (flock_still) return 0;
    flock_frame++;
    for (int i = 0; i < cells; i++) flock_near[i] = 0U, flock_sum_x[i] = 0, flock_sum_y[i] = 0;
    for (u32 i = 0U; i < flock_count; i++) {
        int c = (flock_bird[i].y / (16 * FLOCK_ONE) + 1) * FLOCK_CELL_X +
                flock_bird[i].x / (16 * FLOCK_ONE) + 1;
        flock_near[c]++;
        flock_sum_x[c] += flock_bird[i].vx;
        flock_sum_y[c] += flock_bird[i].vy;
    }
    /* The average way of each cell and its four neighbours. */
    for (int c = FLOCK_CELL_X; c < cells - FLOCK_CELL_X; c++) {
        int n = flock_near[c] * 2 + flock_near[c - 1] + flock_near[c + 1] +
                flock_near[c - FLOCK_CELL_X] + flock_near[c + FLOCK_CELL_X];
        if (!n) continue;
        flock_flow_x[c] = (short)((flock_sum_x[c] * 2 + flock_sum_x[c - 1] + flock_sum_x[c + 1] +
                                   flock_sum_x[c - FLOCK_CELL_X] + flock_sum_x[c + FLOCK_CELL_X]) / n);
        flock_flow_y[c] = (short)((flock_sum_y[c] * 2 + flock_sum_y[c - 1] + flock_sum_y[c + 1] +
                                   flock_sum_y[c - FLOCK_CELL_X] + flock_sum_y[c + FLOCK_CELL_X]) / n);
    }
    flock_step_wave();
    /* Now and then a band runs through a resting shape. */
    if (!flock_landing && flock_frame % 150U == 0U) {
        u32 i = flock_rand() % flock_count;
        flock_ripple(flock_bird[i].x / FLOCK_ONE, flock_bird[i].y / FLOCK_ONE, 420);
    }
    const int *wave = flock_wave[flock_wave_at];
    for (u32 i = 0U; i < flock_count; i++) {
        int x = flock_bird[i].x, y = flock_bird[i].y;
        int vx = flock_bird[i].vx, vy = flock_bird[i].vy;
        int c = (y / (16 * FLOCK_ONE) + 1) * FLOCK_CELL_X + x / (16 * FLOCK_ONE) + 1;
        int tx, ty, ax, ay, w, near;
        u32 phase = flock_bird[i].phase + flock_frame * 3U;
        if (flock_bird[i].wait && !--flock_bird[i].wait) {
            flock_bird[i].tx = flock_bird[i].nx;
            flock_bird[i].ty = flock_bird[i].ny;
        }
        tx = flock_bird[i].tx, ty = flock_bird[i].ty;
        if (!flock_landing) { /* each circles its place, so a shape shimmers */
            tx += flock_circle[phase & 255U] >> 2;
            ty += flock_circle[(phase + 64U) & 255U] >> 2;
        }
        ax = (tx - x) / 32;
        ay = (ty - y) / 32;
        /* Far from its place a bird comes round in a curve, all of them the
         * same way, so the flock wheels instead of sliding. */
        ax -= flock_clamp((ty - y) / 48, 24);
        ay += flock_clamp((tx - x) / 48, 24);
        near = flock_near[c];
        if (!flock_landing) {
            ax += (flock_flow_x[c] - vx) / 8;
            ay += (flock_flow_y[c] - vy) / 8;
            /* Crowded in flight: away from the fuller side. Not once it has
             * arrived, or a shape's holes would fill. */
            if (near > 10 && (tx - x > 192 || x - tx > 192 || ty - y > 192 || y - ty > 192)) {
                ax += flock_clamp(flock_near[c - 1] - flock_near[c + 1], 12);
                ay += flock_clamp(flock_near[c - FLOCK_CELL_X] - flock_near[c + FLOCK_CELL_X], 12);
            }
        }
        w = wave[(y / (32 * FLOCK_ONE)) * FLOCK_WAVE_X + x / (32 * FLOCK_ONE)];
        w = flock_clamp(w, 512);
        ax -= w * vy / 8192 - w / 64;
        ay += w * vx / 8192 - w / 96;
        vx += ax, vy += ay;
        vx -= vx / 4, vy -= vy / 4;
        if (flock_landing && flock_bird[i].wait) busy = 1;
        else if (flock_landing) {
            /* Close and slow: it sits. */
            if (tx - x < 40 && x - tx < 40 && ty - y < 40 && y - ty < 40 &&
                vx < 32 && vx > -32 && vy < 32 && vy > -32) {
                x = tx, y = ty, vx = 0, vy = 0;
            } else busy = 1;
        }
        vx = flock_clamp(vx, FLOCK_PACE * FLOCK_ONE);
        vy = flock_clamp(vy, FLOCK_PACE * FLOCK_ONE);
        x += vx, y += vy;
        if (x < 0) x = 0, vx = -vx;
        if (y < 0) y = 0, vy = -vy;
        if (x > (FLOCK_W - 1) * FLOCK_ONE) x = (FLOCK_W - 1) * FLOCK_ONE, vx = -vx;
        if (y > (FLOCK_H - 1) * FLOCK_ONE) y = (FLOCK_H - 1) * FLOCK_ONE, vy = -vy;
        flock_bird[i].x = (short)x, flock_bird[i].y = (short)y;
        flock_bird[i].vx = (short)vx, flock_bird[i].vy = (short)vy;
    }
    if (flock_landing && !busy) flock_still = 1;
    return !flock_still;
}

/* ---- drawing ---- */

static void flock_mark(u32 x, u32 y) {
    u64 bits = (1ULL << (x >> 4)) | (1ULL << ((x + FLOCK_SPRITE_W - 1U) >> 4));
    flock_dirty[y >> 4] |= bits;
    flock_dirty[(y + FLOCK_SPRITE_H - 1U) >> 4] |= bits;
}

/* Takes the birds off the canvas: back to what base has there. */
static void flock_erase(u32 *canvas, const u32 *base) {
    for (u32 i = 0U; i < flock_drawn_count; i++) {
        u32 x = flock_drawn[i] & 0xffffU, y = flock_drawn[i] >> 16;
        u32 at = y * FLOCK_W + x;
        flock_mark(x, y);
        for (u32 row = 0U; row < FLOCK_SPRITE_H; row++, at += FLOCK_W) {
            *(flock_four *)(canvas + at) = *(const flock_four *)(base + at);
            *(flock_four *)(canvas + at + 4U) = *(const flock_four *)(base + at + 4U);
        }
    }
    flock_drawn_count = 0U;
}

/* 16 headings, clockwise from east. */
static u32 flock_heading(int vx, int vy) {
    int ax = vx < 0 ? -vx : vx, ay = vy < 0 ? -vy : vy;
    u32 a = ay * 5 < ax ? 0U : ay * 3 < ax * 2 ? 1U : ax * 3 < ay * 2 ? (ax * 5 < ay ? 4U : 3U) : 2U;
    if (vx < 0) a = 8U - a;
    if (vy < 0) a = 16U - a;
    return a & 15U;
}

static void flock_draw(u32 *canvas) {
    const flock_four ink_rb = {0x0e0016U, 0x0e0016U, 0x0e0016U, 0x0e0016U};
    const flock_four ink_g = {0x0b00U, 0x0b00U, 0x0b00U, 0x0b00U};
    const int *wave = flock_wave[flock_wave_at];
    for (u32 i = 0U; i < flock_count; i++) {
        int x = flock_bird[i].x / FLOCK_ONE - 3, y = flock_bird[i].y / FLOCK_ONE - 3;
        int w = wave[((flock_bird[i].y) / (32 * FLOCK_ONE)) * FLOCK_WAVE_X +
                     flock_bird[i].x / (32 * FLOCK_ONE)];
        u32 pose, heading, at;
        if (x < 0) x = 0;
        if (y < 0) y = 0;
        if (x > FLOCK_W - FLOCK_SPRITE_W) x = FLOCK_W - FLOCK_SPRITE_W;
        if (y > FLOCK_H - FLOCK_SPRITE_H) y = FLOCK_H - FLOCK_SPRITE_H;
        if (flock_still) { /* perched */
            heading = flock_bird[i].phase & 8U;
            pose = 0U;
        } else {
            heading = flock_heading(flock_bird[i].vx, flock_bird[i].vy);
            /* Wings beat; a bird that banks in the wave shows them whole. */
            pose = w > 90 || w < -90 ? 2U : ((flock_bird[i].phase + flock_frame * 9U) >> 5) & 1U;
        }
        const flock_four *alpha = (const flock_four *)flock_alpha[heading * FLOCK_POSES + pose];
        at = (u32)y * FLOCK_W + (u32)x;
        flock_drawn[i] = (u32)x | (u32)y << 16;
        flock_mark((u32)x, (u32)y);
        for (u32 row = 0U; row < FLOCK_SPRITE_H; row++, at += FLOCK_W)
            for (u32 half = 0U; half < 2U; half++) {
                flock_four *out = (flock_four *)(canvas + at + half * 4U);
                flock_four a = alpha[row * 2U + half], p = *out, keep = 256U - a;
                *out = ((((p & 0xff00ffU) * keep + ink_rb * a) >> 8) & 0xff00ffU) |
                       ((((p & 0x00ff00U) * keep + ink_g * a) >> 8) & 0x00ff00U);
            }
    }
    flock_drawn_count = flock_count;
}

/* Puts the changed tiles on the screen. */
static void flock_present(volatile u32 *screen, const u32 *canvas, u32 stride_pixels) {
    for (u32 ty = 0U; ty < FLOCK_TILES_Y; ty++) {
        u64 bits = flock_dirty[ty];
        flock_dirty[ty] = 0U;
        while (bits) {
            u32 first = (u32)__builtin_ctzll(bits);
            u32 run = (u32)__builtin_ctzll(~(bits >> first));
            bits &= ~(((1ULL << run) - 1ULL) << first);
            for (u32 row = ty * 16U; row < ty * 16U + 16U; row++) {
                const flock_four *from = (const flock_four *)(canvas + row * FLOCK_W + first * 16U);
                volatile flock_four *to = (volatile flock_four *)(screen + row * stride_pixels + first * 16U);
                for (u32 n = 0U; n < run * 4U; n++) to[n] = from[n];
            }
        }
    }
}
