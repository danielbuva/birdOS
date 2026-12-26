/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What a compartment shows: a little scene of its own for each part of the menu
 * and for each kind of game system, all drawn here from plain shapes. A scene
 * is laid out on 148 by 92 units and drawn at whatever size its card has. t is
 * its own clock in ms; at 0 it stands in a pose that reads well still.
 * Part of pigeonholes.h. */

#define SC_W 148
#define SC_H 92

static struct {
    struct pg_rect card;  /* nothing is drawn outside it, corners rounded */
    int radius;
    int ox, oy;           /* where unit (0, 0) is, in sixteenths of a pixel */
    int s;                /* pixels a unit, in 256ths */
    u32 turn;             /* each game has its own colours: channels moved on */
} sc;

static int sc_x(int u16) { return sc.ox + (u16 * sc.s >> 8); }
static int sc_y(int u16) { return sc.oy + (u16 * sc.s >> 8); }
static int sc_len(int u16) { return u16 * sc.s >> 8; }

static int sc_sin(u32 angle) { return pg_sine[angle & 255U]; }
static int sc_cos(u32 angle) { return pg_sine[(angle + 64U) & 255U]; }

/* 0 to amp and back, once in period ms. */
static int sc_bob(u32 t, u32 period, int amp) {
    return (sc_sin(t * 256U / period - 64U) + 256) * amp / 512;
}

/* The pixel columns of a row that are inside the card. */
static void sc_span(int y, int *from, int *to) {
    const struct pg_rect *c = &sc.card;
    int dy = y - c->y < sc.radius ? y - c->y : c->y + c->h - 1 - y < sc.radius
             ? c->y + c->h - 1 - y : -1;
    int inset = 0;
    if (dy >= 0)
        inset = sc.radius - (int)pg_root((u32)(sc.radius * sc.radius -
                                               (sc.radius - dy) * (sc.radius - dy)));
    if (y < c->y || y >= c->y + c->h || y < 0 || y >= PH) {
        *from = *to = 0;
        return;
    }
    *from = c->x + inset < 0 ? 0 : c->x + inset;
    *to = c->x + c->w - inset > PW ? PW : c->x + c->w - inset;
}

static void sc_put(int x, int y, u32 tone, u32 alpha) {
    u32 *out = pg_back + (u32)y * PW + x;
    *out = alpha >= 256U ? tone : pg_mix(*out, tone, alpha);
}

/* The card itself, one colour fading into another. */
static u32 sc_turned(u32 tone) {
    for (u32 i = 0U; i < sc.turn; i++) tone = (tone >> 8 | tone << 16) & 0xffffffU;
    return tone;
}

static void sc_sky(u32 top, u32 bottom) {
    for (int y = sc.card.y; y < sc.card.y + sc.card.h; y++) {
        int from, to;
        u32 tone;
        sc_span(y, &from, &to);
        tone = pg_mix(sc_turned(top), sc_turned(bottom),
                      (u32)(y - sc.card.y) * 256U / (u32)sc.card.h);
        for (int x = from; x < to; x++) pg_back[y * PW + x] = tone;
    }
}

/* A line with round ends; with both ends on one point, a disc. In units/16. */
static void sc_line(int ax, int ay, int bx, int by, int width, u32 tone, u32 alpha) {
    int x0 = sc_x(ax), y0 = sc_y(ay), x1 = sc_x(bx), y1 = sc_y(by), r = sc_len(width) / 2;
    int dx = x1 - x0, dy = y1 - y0;
    long long len = (long long)dx * dx + (long long)dy * dy;
    int left = ((x0 < x1 ? x0 : x1) - r - 16) >> 4, right = ((x0 > x1 ? x0 : x1) + r + 16) >> 4;
    int top = ((y0 < y1 ? y0 : y1) - r - 16) >> 4, bottom = ((y0 > y1 ? y0 : y1) + r + 16) >> 4;
    long long inside = r > 12 ? (long long)(r - 12) * (r - 12) : 0;
    if (r < 2) return;
    for (int y = top; y <= bottom; y++) {
        int from, to;
        sc_span(y, &from, &to);
        if (from < left) from = left;
        if (to > right + 1) to = right + 1;
        for (int x = from; x < to; x++) {
            int px = x * 16 + 8 - x0, py = y * 16 + 8 - y0, cover;
            long long dot, d2;
            if (len) {
                dot = (long long)px * dx + (long long)py * dy;
                if (dot >= len) px -= dx, py -= dy;
                else if (dot > 0) {
                    int k = (int)(dot * 256 / len);
                    px -= dx * k >> 8, py -= dy * k >> 8;
                }
            }
            d2 = (long long)px * px + (long long)py * py;
            if (d2 <= inside) {
                sc_put(x, y, tone, alpha);
                continue;
            }
            if (d2 >= (long long)(r + 12) * (r + 12)) continue;
            cover = r + 8 - (int)pg_root((u32)d2);
            if (cover > 0) sc_put(x, y, tone, cover >= 16 ? alpha : alpha * (u32)cover >> 4);
        }
    }
}

static void sc_disc(int x, int y, int r, u32 tone, u32 alpha) {
    sc_line(x, y, x, y, 2 * r, tone, alpha);
}

/* A convex shape of three or four corners, given round it, in units/16. */
static void sc_shape(const int *point, int count, u32 tone, u32 alpha) {
    int x[4], y[4], left = PW * 16, right = 0, top = PH * 16, bottom = 0, turn = 0;
    for (int i = 0; i < count; i++) {
        x[i] = sc_x(point[2 * i]), y[i] = sc_y(point[2 * i + 1]);
        if (x[i] < left) left = x[i];
        if (x[i] > right) right = x[i];
        if (y[i] < top) top = y[i];
        if (y[i] > bottom) bottom = y[i];
    }
    for (int i = 1; i + 1 < count && !turn; i++) {
        long long z = (long long)(x[i] - x[0]) * (y[i + 1] - y[0]) -
                      (long long)(y[i] - y[0]) * (x[i + 1] - x[0]);
        turn = z > 0 ? 1 : z < 0 ? -1 : 0;
    }
    if (!turn) return;
    for (int row = top >> 4; row <= bottom >> 4; row++) {
        int from, to;
        sc_span(row, &from, &to);
        if (from < left >> 4) from = left >> 4;
        if (to > (right >> 4) + 1) to = (right >> 4) + 1;
        /* For each of the same four subpixel centers the intersection
         * of all oriented edge half-planes is one interval. Clip those
         * intervals once per row; coverage changes only at their ends. */
        if (from >= to) continue;
        int lo[4], hi[4];
        for (int s = 0; s < 4; s++) {
            int l = from, h = to;
            int py = row * 16 + 4 + 8 * (s >> 1);
            int offset = 4 + 8 * (s & 1);
            for (int i = 0; i < count && l < h; i++) {
                int j = i + 1 == count ? 0 : i + 1;
                long long a = (long long)(x[j] - x[i]) * turn;
                long long b = (long long)(y[j] - y[i]) * turn;
                long long step = -16 * b;
                long long first = a * (py - y[i]) - b * (l * 16 + offset - x[i]);
                long long last = first + step * (h - l - 1);
                if (first < 0) {
                    if (last < 0 || step <= 0) { l = h; break; }
                    l += (int)((-first + step - 1) / step);
                } else if (last < 0) {
                    h = l + (int)(first / -step) + 1;
                }
            }
            lo[s] = l; hi[s] = h;
        }
        u32 *out = pg_back + row * PW;
        for (int column = from; column < to;) {
            int end = to;
            u32 in = 0U;
            for (int s = 0; s < 4; s++) {
                if (lo[s] >= hi[s]) continue;
                if (column < lo[s]) {
                    if (lo[s] < end) end = lo[s];
                } else if (column < hi[s]) {
                    in++;
                    if (hi[s] < end) end = hi[s];
                }
            }
            if (in) pg_run(out + column, end - column, tone, alpha * in >> 2);
            column = end;
        }
    }
}

/* Shorthands: whole units from here on. */
#define U(v) ((v) * 16)
static void sc_dot(int x, int y, int r, u32 tone) { sc_disc(U(x), U(y), U(r), tone, 256U); }
static void sc_bar(int x0, int y0, int x1, int y1, int width, u32 tone) {
    sc_line(U(x0), U(y0), U(x1), U(y1), U(width), tone, 256U);
}
static void sc_tri(int ax, int ay, int bx, int by, int cx, int cy, u32 tone) {
    int p[6] = {U(ax), U(ay), U(bx), U(by), U(cx), U(cy)};
    sc_shape(p, 3, tone, 256U);
}
static void sc_quad(int ax, int ay, int bx, int by, int cx, int cy, int dx, int dy, u32 tone) {
    int p[8] = {U(ax), U(ay), U(bx), U(by), U(cx), U(cy), U(dx), U(dy)};
    sc_shape(p, 4, tone, 256U);
}
static void sc_box(int x, int y, int w, int h, u32 tone) {
    sc_quad(x, y, x + w, y, x + w, y + h, x, y + h, tone);
}
/* A box with round corners. */
static void sc_pad(int x, int y, int w, int h, int r, u32 tone) {
    sc_box(x + r, y, w - 2 * r, h, tone);
    sc_box(x, y + r, w, h - 2 * r, tone);
    sc_dot(x + r, y + r, r, tone), sc_dot(x + w - r, y + r, r, tone);
    sc_dot(x + r, y + h - r, r, tone), sc_dot(x + w - r, y + h - r, r, tone);
}

/* Our bird, facing right or left, hop in units/16. */
static void sc_bird(int x, int y, int size, int way, u32 body, u32 belly, int hop) {
    int k = size, cx = U(x), cy = U(y) - hop;
    int p[6];
    sc_line(cx - k * 3, cy + k * 8, cx - k * 4, cy + k * 13, k * 2, 0xe8922cU, 256U);
    sc_line(cx + k * 3, cy + k * 8, cx + k * 4, cy + k * 13, k * 2, 0xe8922cU, 256U);
    p[0] = cx - way * k * 8, p[1] = cy - k, p[2] = cx - way * k * 17, p[3] = cy - k * 8;
    p[4] = cx - way * k * 11, p[5] = cy + k * 5;
    sc_shape(p, 3, body, 256U);
    sc_disc(cx, cy, k * 10, body, 256U);
    sc_disc(cx + way * k * 2, cy + k * 3, k * 7, belly, 256U);
    sc_disc(cx + way * k * 7, cy - k * 6, k * 7, body, 256U);
    p[0] = cx + way * k * 13, p[1] = cy - k * 8, p[2] = cx + way * k * 20, p[3] = cy - k * 5;
    p[4] = cx + way * k * 13, p[5] = cy - k * 3;
    sc_shape(p, 3, 0xf2a22eU, 256U);
    sc_disc(cx + way * k * 9, cy - k * 8, k * 2, 0x23282eU, 256U);
}

static void sc_hills(u32 back, u32 front) {
    sc_dot(36, 112, 52, back);
    sc_dot(122, 118, 58, back);
    sc_dot(80, 136, 70, front);
}

static void sc_cloud(int x, int y) {
    sc_dot(x, y, 7, 0xffffffU), sc_dot(x + 9, y - 4, 9, 0xffffffU);
    sc_dot(x + 19, y, 7, 0xffffffU), sc_box(x, y, 19, 7, 0xffffffU);
}

static void sc_star(int x, int y, int r, u32 tone) {
    int cx = U(x), cy = U(y), R = U(r), in = R * 2 / 5;
    for (u32 i = 0U; i < 5U; i++) {
        u32 a = i * 256U / 5U - 64U;
        int p[6] = {cx + (sc_cos(a) * R >> 8), cy + (sc_sin(a) * R >> 8),
                    cx + (sc_cos(a + 26U) * in >> 8), cy + (sc_sin(a + 26U) * in >> 8),
                    cx + (sc_cos(a - 26U) * in >> 8), cy + (sc_sin(a - 26U) * in >> 8)};
        sc_shape(p, 3, tone, 256U);
    }
    sc_disc(cx, cy, in + 8, tone, 256U);
}

static void sc_twinkles(u32 t, u32 seed, u32 tone) {
    for (u32 i = 0U; i < 7U; i++) {
        u32 h = (seed + i) * 2654435761U;
        int x = 6 + (int)(h % 136U), y = 5 + (int)((h >> 9) % 40U);
        sc_disc(U(x), U(y), 8 + (sc_sin(t / 5U + i * 70U) + 256) / 32, tone, 220U);
    }
}

static void sc_gear(int x, int y, int r, u32 turn, u32 tone, u32 hole) {
    for (u32 i = 0U; i < 8U; i++) {
        u32 a = i * 32U + turn;
        sc_line(U(x), U(y), U(x) + (sc_cos(a) * U(r) >> 8), U(y) + (sc_sin(a) * U(r) >> 8),
                U(r) * 2 / 5, tone, 256U);
    }
    sc_dot(x, y, r * 3 / 4, tone);
    sc_dot(x, y, r / 3, hole);
}

/* ---- the parts of the menu ---- */

enum {
    SC_PLAY, SC_LISTEN, SC_READ, SC_WATCH, SC_CREATE, SC_TOOLS, SC_RECENT, SC_SETTINGS, SC_QUIT,
    SC_SEARCH, SC_SYSTEMS, SC_PORTS, SC_TOGETHER, SC_STAR, SC_STACK, SC_FOLDER, SC_SAVES,
    SC_STORAGE, SC_SOFTWARE, SC_UPDATES, SC_LOOKS, SC_DISPLAY, SC_TESTER, SC_BATTERY, SC_SLEEP,
    SC_HARDWARE, SC_WIFI, SC_BLUETOOTH, SC_NETWORK, SC_PLAYERS, SC_LANGUAGE, SC_LOCK,
    SC_INFO, SC_SYSTEM, SC_RESTART, SC_POWER, SC_APP,
    /* game systems */
    SC_POCKET, SC_HANDHELD, SC_COLOUR, SC_EIGHT, SC_SIXTEEN, SC_SPEED, SC_POLYGON, SC_ARCADE,
    SC_COMPUTER, SC_VECTOR, SC_FANTASY,
};

static void sc_menu_scene(u32 kind, u32 t, u32 seed) {
    int a, b;
    switch (kind) {
    case SC_PLAY:
        sc_sky(0x7fd0ffU, 0xd6f2ffU);
        a = (int)(t / 90U % 200U);
        sc_cloud(150 - (a + 70) % 180, 16);
        sc_hills(0x8fd070U, 0x5cb04aU);
        b = sc_bob(t, 500U, U(16));
        sc_bird(52, 52, 16, 1, 0xf0742cU, 0xffd9a0U, b);
        sc_dot(96, 40, 9, 0xf5b21eU), sc_dot(96, 40, 6, 0xffe27aU);
        sc_dot(122, 28, 9, 0xf5b21eU), sc_dot(122, 28, 6, 0xffe27aU);
        break;
    case SC_LISTEN: {
        u32 turn = t / 7U;
        sc_sky(0x123c52U, 0x1f9e96U);
        sc_dot(56, 46, 34, 0x1b1f26U);
        sc_disc(U(56), U(46), U(27), 0x39414cU, 200U);
        sc_dot(56, 46, 25, 0x1b1f26U);
        sc_dot(56, 46, 13, 0xf29a2eU);
        sc_disc(U(56) + (sc_cos(turn) * U(9) >> 8), U(46) + (sc_sin(turn) * U(9) >> 8), U(2),
                0xffffffU, 256U);
        sc_bar(104, 16, 100, 40, 3, 0xd7dde3U), sc_bar(100, 40, 80, 52, 3, 0xd7dde3U);
        for (u32 i = 0U; i < 3U; i++) {
            u32 up = (t / 3U + i * 300U) % 900U;
            int x = 110 + (int)i * 12 + sc_sin(up / 3U) * 4 / 256, y = 62 - (int)up / 18;
            sc_dot(x, y, 4, 0xffffffU), sc_bar(x + 3, y, x + 3, y - 12, 2, 0xffffffU);
            sc_bar(x + 3, y - 12, x + 8, y - 9, 2, 0xffffffU);
        }
        break;
    }
    case SC_READ: {
        int w = 40 - (int)(t / 12U % 80U); /* a page going over */
        sc_sky(0x3f7d3aU, 0x8ac465U);
        sc_quad(22, 24, 74, 32, 74, 70, 22, 62, 0x7a4a2aU);
        sc_quad(126, 24, 74, 32, 74, 70, 126, 62, 0x7a4a2aU);
        sc_quad(27, 20, 74, 28, 74, 66, 27, 58, 0xfbf6e8U);
        sc_quad(121, 20, 74, 28, 74, 66, 121, 58, 0xf1e9d2U);
        for (int i = 0; i < 4; i++) {
            sc_bar(35, 29 + i * 8, 66, 34 + i * 8, 2, 0x9aa39aU);
            sc_bar(82, 34 + i * 8, 113, 29 + i * 8, 2, 0x9aa39aU);
        }
        if (t) sc_quad(74, 28, 74 + w, 28 - (40 - (w < 0 ? -w : w)) / 3, 74 + w,
                       62 - (40 - (w < 0 ? -w : w)) / 3, 74, 66, 0xffffffU);
        break;
    }
    case SC_WATCH:
        sc_sky(0x241a38U, 0x4a2f6aU);
        sc_pad(32, 12, 84, 54, 5, 0xfff7dcU);
        sc_disc(U(74), U(39), U(20) + sc_bob(t, 900U, U(4)), 0x8a55b8U, 256U);
        sc_tri(68, 29, 68, 49, 87, 39, 0xffffffU);
        for (int i = 0; i < 4; i++) { /* curtains */
            sc_dot(4 + i * 7, 4 + i, 9, i & 1 ? 0xb8303cU : 0x9a2430U);
            sc_dot(144 - i * 7, 4 + i, 9, i & 1 ? 0xb8303cU : 0x9a2430U);
        }
        sc_box(0, 0, 18, 70, 0x9a2430U), sc_box(130, 0, 18, 70, 0x9a2430U);
        for (int i = 0; i < 7; i++)
            sc_dot(26 + i * 16, 80, 8, 0x140f22U);
        break;
    case SC_CREATE: {
        int reach = t ? (int)(t / 14U % 110U) : 80;
        sc_sky(0xfff1d8U, 0xffd9c0U);
        for (int x = 0; x < reach && x < 92; x += 4) {
            int y = 46 + sc_sin((u32)x * 3U) * 14 / 256;
            u32 tone = x < 30 ? 0xd4487aU : x < 62 ? 0xf29a2eU : 0x3aa6b8U;
            sc_bar(16 + x, y, 20 + x, 46 + sc_sin((u32)(x + 4) * 3U) * 14 / 256, 10, tone);
        }
        a = reach < 92 ? reach : 92;
        b = 46 + sc_sin((u32)a * 3U) * 14 / 256;
        sc_bar(20 + a, b - 2, 30 + a, b - 16, 9, 0xc9ced6U);
        sc_bar(30 + a, b - 16, 44 + a, b - 36, 7, 0x9a5a32U);
        break;
    }
    case SC_TOOLS:
        sc_sky(0x6d5c48U, 0xb09a78U);
        sc_gear(56, 44, 26, t / 24U, 0xf0e6d4U, 0x8a7458U);
        sc_gear(100, 56, 18, 16U - t / 17U, 0xf29a2eU, 0x8a7458U);
        sc_gear(108, 22, 12, t / 12U, 0xd9d0c0U, 0x8a7458U);
        break;
    case SC_RECENT: {
        u32 minute = t ? t / 8U - 64U : (u32)-24, hour = t ? t / 96U - 96U : (u32)-96;
        sc_sky(0x1f4f8aU, 0x55a0dcU);
        sc_dot(74, 42, 33, 0xffffffU), sc_dot(74, 42, 29, 0xeaf4ffU);
        for (u32 i = 0U; i < 12U; i++)
            sc_disc(U(74) + (sc_cos(i * 256U / 12U) * U(24) >> 8),
                    U(42) + (sc_sin(i * 256U / 12U) * U(24) >> 8), U(2), 0x3877c4U, 256U);
        sc_line(U(74), U(42), U(74) + (sc_cos(minute) * U(20) >> 8),
                U(42) + (sc_sin(minute) * U(20) >> 8), U(3), 0x1f3550U, 256U);
        sc_line(U(74), U(42), U(74) + (sc_cos(hour) * U(13) >> 8),
                U(42) + (sc_sin(hour) * U(13) >> 8), U(5), 0x1f3550U, 256U);
        sc_dot(74, 42, 3, 0xf29a2eU);
        break;
    }
    case SC_MANAGE:
        sc_sky(0x3c4756U, 0x71809a);
        for (int i = 0; i < 3; i++) {
            int y = 22 + i * 20;
            int x = 74 + sc_sin((u32)i * 90U + 30U + t / (8U + (u32)i * 3U)) * 36 / 256;
            sc_bar(30, y, 118, y, 6, 0x2a323eU);
            sc_bar(30, y, x, y, 6, i == 0 ? 0xf29a2eU : i == 1 ? 0x5fd0c0U : 0xe06a9aU);
            sc_dot(x, y, 8, 0xffffffU);
        }
        break;
    case SC_QUIT:
    case SC_SLEEP:
        sc_sky(0x141a3cU, 0x454c88U);
        sc_twinkles(t, seed, 0xfff4c0U);
        sc_dot(108, 28, 18, 0xfde9a0U), sc_dot(100, 22, 15, 0x252c58U);
        sc_bar(10, 72, 100, 66, 6, 0x7a5236U);
        sc_bird(54, 52, 14, 1, 0x8f9ad0U, 0xd6daf4U, sc_bob(t, 2200U, U(2)));
        sc_bar(58, 46, 66, 46, 2, 0x23282eU); /* its eye is shut */
        for (u32 i = 0U; i < 3U; i++) {
            u32 up = (t / 4U + i * 260U) % 780U;
            int x = 80 + (int)up / 40, y = 40 - (int)up / 30, k = 3 + (int)i;
            sc_bar(x, y, x + k, y, 2, 0xffffffU), sc_bar(x + k, y, x, y + k, 2, 0xffffffU);
            sc_bar(x, y + k, x + k, y + k, 2, 0xffffffU);
        }
        break;
    case SC_SEARCH:
        sc_sky(0xf08a2aU, 0xffc46aU);
        for (int i = 0; i < 5; i++) sc_pad(10 + i * 28, 52 - (i & 1) * 10, 22, 30, 4, 0xfff0d8U);
        a = 70 + sc_sin(t / 8U) * 34 / 256, b = 38 + sc_sin(t / 5U + 40U) * 8 / 256;
        sc_bar(a + 14, b + 14, a + 30, b + 30, 9, 0x6a3a18U);
        sc_dot(a, b, 22, 0x3a4148U), sc_dot(a, b, 17, 0xcdeeffU);
        sc_bar(a - 9, b - 4, a - 3, b - 10, 4, 0xffffffU);
        break;
    case SC_SYSTEMS:
        sc_sky(0xb8441eU, 0xf08a3aU);
        for (int i = 0; i < 4; i++) {
            int y = 26 + (t ? sc_sin(t / 4U + (u32)i * 50U) * 6 / 256 : (i & 1) * 6);
            u32 tone = i == 0 ? 0x3877c4U : i == 1 ? 0x1f9e96U : i == 2 ? 0x8a55b8U : 0x5a9e3aU;
            sc_pad(14 + i * 32, y, 26, 36, 4, tone);
            sc_pad(18 + i * 32, y + 5, 18, 14, 2, 0xffffffU);
            sc_bar(19 + i * 32, y + 27, 25 + i * 32, y + 27, 3, 0xffffffU);
            sc_dot(34 + i * 32, y + 27, 2, 0xffffffU);
        }
        break;
    case SC_PORTS:
    case SC_FOLDER:
    case SC_SAVES:
        sc_sky(kind == SC_PORTS ? 0x9a3c28U : 0x4f6a82U, kind == SC_PORTS ? 0xe07a52U : 0x93adc4U);
        a = sc_bob(t, 1100U, 12);
        sc_pad(34, 18, 34, 20, 4, 0xd89a3aU);
        sc_pad(34, 26, 80, 46, 5, 0xd89a3aU);
        sc_quad(50, 20 - a, 92, 26 - a, 86, 66, 44, 60, 0xffffffU);
        if (kind == SC_SAVES) sc_star(70, 34 - a, 9, 0xf5b21eU);
        sc_quad(34, 40, 120, 40, 112, 72, 36, 72, 0xf6bc52U);
        break;
    case SC_TOGETHER:
        sc_sky(0x8fd4ffU, 0xfde6f0U);
        sc_hills(0xa6da7cU, 0x6cbc52U);
        sc_bird(42, 54, 14, 1, 0xf0742cU, 0xffd9a0U, sc_bob(t, 600U, U(10)));
        sc_bird(106, 54, 14, -1, 0x3f86d8U, 0xc8e4ffU, sc_bob(t + 300U, 600U, U(10)));
        a = sc_bob(t, 1200U, 6);
        sc_dot(70, 26 - a, 5, 0xe0466aU), sc_dot(78, 26 - a, 5, 0xe0466aU);
        sc_tri(65, 28 - a, 83, 28 - a, 74, 38 - a, 0xe0466aU);
        break;
    case SC_STAR:
        sc_sky(0x7a4ea8U, 0xf09a6aU);
        sc_twinkles(t, seed, 0xffffffU);
        a = 26 + sc_bob(t, 900U, 5);
        sc_star(74, 46, a + 3, 0xc98a10U), sc_star(74, 45, a, 0xffd84aU);
        break;
    case SC_STACK:
        sc_sky(0x70552aU, 0xc8a05cU);
        a = sc_bob(t, 1400U, 10);
        sc_quad(30 - a, 24, 74 - a, 16, 88 - a, 66, 44 - a, 74, 0xe06a5aU);
        sc_quad(104 + a, 24, 60 + a, 16, 46 + a, 66, 90 + a, 74, 0x5aa6c8U);
        sc_pad(50, 16 - a / 2, 48, 60, 6, 0xffffffU);
        sc_star(74, 44 - a / 2, 14, 0xf29a2eU);
        break;
    case SC_STORAGE:
        sc_sky(0x46525eU, 0x8696a4U);
        sc_quad(46, 12, 86, 12, 104, 30, 46, 30, 0x2a3442U);
        sc_pad(46, 24, 58, 56, 6, 0x2a3442U);
        for (int i = 0; i < 4; i++) sc_box(53 + i * 9, 17, 5, 13, 0xf5c84aU);
        a = t ? (int)(t / 20U % 46U) : 30;
        sc_pad(52, 56, 46, 12, 4, 0x151c26U), sc_pad(52, 56, 8 + a * 38 / 46, 12, 4, 0x5fd0c0U);
        break;
    case SC_SOFTWARE:
        sc_sky(0x2f5f7aU, 0x74aac4U);
        for (int i = 0; i < 6; i++) {
            int x = 30 + i % 3 * 32, y = 16 + i / 3 * 32;
            int k = t && (int)(t / 260U % 6U) == i ? 3 : 0;
            u32 tone = i % 3 == 0 ? 0xf29a2eU : i % 3 == 1 ? 0xffffffU : 0x8fe0d0U;
            sc_pad(x - k, y - k, 24 + 2 * k, 24 + 2 * k, 7, tone);
        }
        break;
    case SC_UPDATES:
        sc_sky(0x2f5f7aU, 0x74aac4U);
        a = (int)(t / 24U % 30U);
        sc_box(66, 10 + a / 2, 16, 26, 0xffffffU);
        sc_tri(52, 34 + a / 2, 96, 34 + a / 2, 74, 56 + a / 2, 0xffffffU);
        sc_bar(36, 66, 36, 76, 7, 0xf29a2eU), sc_bar(36, 76, 112, 76, 7, 0xf29a2eU);
        sc_bar(112, 76, 112, 66, 7, 0xf29a2eU);
        break;
    case SC_LOOKS:
        sc_sky(0xc25a86U, 0xf0a8c0U);
        sc_dot(70, 44, 34, 0xfbf0e0U), sc_dot(96, 56, 10, 0xd8789aU);
        for (u32 i = 0U; i < 5U; i++) {
            static const u32 paint[5] = {0xe0463cU, 0xf29a2eU, 0xf5d03aU, 0x4aa84aU, 0x3877c4U};
            u32 at = 110U + i * 36U;
            int k = t && t / 300U % 5U == i ? U(2) : 0;
            sc_disc(U(70) + (sc_cos(at) * U(22) >> 8), U(44) + (sc_sin(at) * U(22) >> 8),
                    U(7) + k, paint[i], 256U);
        }
        break;
    case SC_DISPLAY:
        sc_sky(0x34465eU, 0x6e86a4U);
        sc_pad(30, 10, 88, 58, 6, 0x1b222cU);
        for (int i = 0; i < 6; i++) {
            static const u32 bar[6] = {0xf0f0f0U, 0xf0e03cU, 0x3cd8e0U, 0x4cc84cU,
                                       0xd85cc8U, 0xe04a40U};
            sc_box(35 + (i * 13 + (int)(t / 60U)) % 78, 15, 13, 48, bar[i]);
        }
        sc_box(64, 68, 20, 8, 0x1b222cU), sc_bar(52, 78, 96, 78, 5, 0x1b222cU);
        break;
    case SC_TESTER:
        sc_sky(0x34465eU, 0x6e86a4U);
        sc_pad(24, 24, 100, 46, 22, 0xe8ecf0U);
        a = (int)(t / 320U % 4U);
        sc_box(40, 43, 24, 8, 0x3a4148U), sc_box(48, 35, 8, 24, 0x3a4148U);
        if (t) sc_dot(a == 0 ? 44 : a == 1 ? 52 : a == 2 ? 60 : 52, a == 1 ? 39 : a == 3 ? 55 : 47,
                      4, 0xf29a2eU);
        sc_dot(108, 42, 7, t && a & 1 ? 0xffd04aU : 0xe0463cU);
        sc_dot(94, 54, 7, t && !(a & 1) ? 0xffd04aU : 0x3877c4U);
        break;
    case SC_BATTERY:
        sc_sky(0x2f6a46U, 0x78bc84U);
        sc_pad(32, 24, 78, 44, 8, 0xffffffU), sc_pad(108, 36, 10, 20, 3, 0xffffffU);
        a = t ? (int)(t / 400U % 5U) : 3;
        for (int i = 0; i < a && i < 4; i++) sc_pad(38 + i * 17, 30, 14, 32, 3, 0x4cbc58U);
        break;
    case SC_HARDWARE:
    case SC_SYSTEM:
        sc_sky(0x40485cU, 0x7c849eU);
        for (int i = 0; i < 4; i++) {
            sc_bar(52 + i * 15, 10, 52 + i * 15, 24, 4, 0xf5c84aU);
            sc_bar(52 + i * 15, 68, 52 + i * 15, 82, 4, 0xf5c84aU);
        }
        sc_pad(42, 20, 66, 52, 7, 0x1b222cU);
        sc_bird(72, 46, 12, 1, 0x5fd0c0U, 0xd8fff6U, sc_bob(t, 700U, U(4)));
        break;
    case SC_WIFI:
    case SC_NETWORK:
        sc_sky(0x1f5f86U, 0x60b0d0U);
        a = t ? (int)(t / 300U % 4U) : 3;
        for (int i = 3; i >= 1; i--) {
            int r = i * 17;
            u32 tone = i <= a ? 0xffffffU : 0x7fbcd4U;
            for (u32 g = 160U; g < 224U; g += 8U)
                sc_line(U(74) + (sc_cos(g) * U(r) >> 8), U(72) + (sc_sin(g) * U(r) >> 8),
                        U(74) + (sc_cos(g + 8U) * U(r) >> 8), U(72) + (sc_sin(g + 8U) * U(r) >> 8),
                        U(7), tone, 256U);
        }
        sc_dot(74, 70, 7, 0xf29a2eU);
        break;
    case SC_BLUETOOTH:
        sc_sky(0x27407eU, 0x5a84d0U);
        a = (int)(t / 14U % 36U);
        sc_disc(U(74), U(42), U(22 + a), 0xffffffU, (u32)(60 - a));
        sc_dot(74, 42, 27, 0xffffffU);
        sc_bar(64, 32, 84, 52, 4, 0x3f68b0U), sc_bar(84, 52, 74, 62, 4, 0x3f68b0U);
        sc_bar(74, 62, 74, 22, 4, 0x3f68b0U), sc_bar(74, 22, 84, 32, 4, 0x3f68b0U);
        sc_bar(84, 32, 64, 52, 4, 0x3f68b0U);
        break;
    case SC_PLAYERS:
        sc_sky(0x4f7a46U, 0xa8d088U);
        sc_bar(8, 66, 140, 66, 6, 0x7a5236U);
        sc_bird(36, 52, 12, 1, 0xf0742cU, 0xffd9a0U, sc_bob(t, 700U, U(8)));
        sc_bird(76, 52, 12, 1, 0x3f86d8U, 0xc8e4ffU, sc_bob(t + 230U, 700U, U(8)));
        sc_bird(114, 52, 12, -1, 0xd4487aU, 0xffd0e0U, sc_bob(t + 460U, 700U, U(8)));
        break;
    case SC_LANGUAGE:
        sc_sky(0x4a4c70U, 0x8a8cb8U);
        a = sc_bob(t, 1000U, 5);
        sc_pad(16, 14 + a, 62, 36, 14, 0xffffffU), sc_tri(28, 46 + a, 44, 46 + a, 24, 62 + a, 0xffffffU);
        sc_pad(72, 34 - a, 60, 36, 14, 0xf29a2eU), sc_tri(120, 66 - a, 104, 66 - a, 124, 82 - a, 0xf29a2eU);
        for (int i = 0; i < 3; i++) {
            sc_dot(32 + i * 15, 32 + a, 4, 0x4a4c70U);
            sc_dot(87 + i * 15, 52 - a, 4, 0xffffffU);
        }
        break;
    case SC_LOCK:
        sc_sky(0x4a4c70U, 0x8a8cb8U);
        a = t && t / 900U % 2U ? 6 : 0;
        sc_bar(60, 40 - a, 60, 30 - a, 8, 0xe8ecf0U), sc_bar(88, 40, 88, 30 - a, 8, 0xe8ecf0U);
        sc_bar(60, 30 - a, 68, 18 - a, 8, 0xe8ecf0U), sc_bar(68, 18 - a, 80, 18 - a, 8, 0xe8ecf0U);
        sc_bar(80, 18 - a, 88, 30 - a, 8, 0xe8ecf0U);
        sc_pad(48, 36, 52, 40, 8, 0xf5b83aU);
        sc_dot(74, 52, 6, 0x6a4a10U), sc_bar(74, 54, 74, 66, 4, 0x6a4a10U);
        break;
    case SC_INFO:
        sc_sky(0x2f6a86U, 0x86c4d4U);
        a = sc_bob(t, 1000U, 5);
        sc_dot(74, 42 - a / 2, 32, 0xffffffU);
        sc_dot(74, 26 - a / 2, 6, 0x2f6a86U), sc_bar(74, 40 - a / 2, 74, 62 - a / 2, 10, 0x2f6a86U);
        break;
    case SC_RESTART:
        sc_sky(0x8a5a1cU, 0xd8a050U);
        for (u32 g = 0U; g < 200U; g += 8U) {
            u32 at = g + t / 6U;
            sc_line(U(74) + (sc_cos(at) * U(24) >> 8), U(42) + (sc_sin(at) * U(24) >> 8),
                    U(74) + (sc_cos(at + 8U) * U(24) >> 8), U(42) + (sc_sin(at + 8U) * U(24) >> 8),
                    U(8), 0xffffffU, 256U);
        }
        {
            u32 at = 200U + t / 6U;
            int cx = U(74) + (sc_cos(at) * U(24) >> 8), cy = U(42) + (sc_sin(at) * U(24) >> 8);
            int p[6] = {cx + (sc_cos(at) * U(11) >> 8), cy + (sc_sin(at) * U(11) >> 8),
                        cx - (sc_cos(at) * U(11) >> 8), cy - (sc_sin(at) * U(11) >> 8),
                        cx + (sc_cos(at + 64U) * U(16) >> 8), cy + (sc_sin(at + 64U) * U(16) >> 8)};
            sc_shape(p, 3, 0xffffffU, 256U);
        }
        break;
    case SC_POWER: {
        int sink = t ? (int)(t / 60U % 30U) : 8; /* the sun going down */
        sc_sky(0x6a2a50U, 0xf08a52U);
        sc_disc(U(74), U(44 + sink), U(30), 0xffc85aU, 90U);
        sc_dot(74, 44 + sink, 22, 0xffd86aU);
        sc_hills(0x8a3450U, 0x4a1c38U);
        break;
    }
    default: /* an added app: its own colour, bubbles rising */
        sc_sky(seed & 1U ? 0x2f5f9aU : 0x8a3f7aU, seed & 1U ? 0x6fb8d8U : 0xe08aa8U);
        for (u32 i = 0U; i < 6U; i++) {
            u32 h = (seed + i) * 2654435761U;
            int y = 92 - (int)((h % 100U + t / (30U + h % 20U)) % 100U);
            sc_disc(U(10 + (int)(h >> 8) % 128), U(y), U(3 + (int)(h >> 4) % 6), 0xffffffU, 80U);
        }
        sc_pad(52, 22, 44, 44, 12, 0xffffffU);
        sc_star(74, 44, 14, 0xf29a2eU);
        break;
    }
}

/* ---- game systems: a little world each, drawn our own way ---- */

/* The bird in square dots, k units a dot. */
static void sc_pixel_bird(int x, int y, int k, u32 body, u32 eye) {
    static const u16 map[9] = {0x03e0, 0x07f0, 0x0d78, 0x87fe, 0xc7f0, 0x7ff0, 0x3fe0, 0x0f80,
                               0x0900};
    for (int row = 0; row < 9; row++)
        for (int bit = 0; bit < 16; bit++)
            if (map[row] >> (15 - bit) & 1) sc_box(x + bit * k, y + row * k, k, k, body);
    sc_box(x + 8 * k, y + 2 * k, k, k, eye);
}

static void sc_game_scene(u32 kind, u32 t, u32 seed) {
    u32 h = seed * 2654435761U;
    int a, b;
    switch (kind) {
    case SC_POCKET: /* four greens */
        sc_sky(0x9bbc0fU, 0x8bac0fU);
        for (int i = 0; i < 6; i++) {
            int x = (i * 34 + 148 - (int)(t / 40U % 34U) - (int)(h % 20U)) % 204 - 20;
            sc_box(x, 58 - (int)((h >> i) & 7U) * 2, 22, 40, 0x6a8a12U);
        }
        sc_box(0, 66, 148, 26, 0x306230U);
        for (int i = 0; i < 11; i++) sc_box(i * 16 - (int)(t / 25U % 16U), 66, 8, 6, 0x0f380fU);
        sc_pixel_bird(30 + (int)(h % 30U), 38 - sc_bob(t, 520U, 14), 3, 0x0f380fU, 0x9bbc0fU);
        sc_box(104, 14, 24, 8, 0xc4d870U), sc_box(112, 8, 12, 6, 0xc4d870U);
        break;
    case SC_HANDHELD: /* an evening run over two ranges */
        sc_sky(0x3a2a7aU, 0xf08a8aU);
        sc_dot(100 + (int)(h % 30U), 34, 13, 0xffe0a0U);
        for (int i = 0; i < 4; i++) {
            int x = i * 60 - (int)(t / 50U % 60U) - (int)(h % 40U);
            sc_tri(x, 74, x + 40, 30, x + 80, 74, 0x6a4a9aU);
        }
        for (int i = 0; i < 5; i++) {
            int x = i * 44 - (int)(t / 18U % 44U);
            sc_tri(x, 76, x + 22, 50, x + 44, 76, 0x3a2a62U);
        }
        sc_box(0, 72, 148, 20, 0x2a1c48U);
        sc_pixel_bird(24 + (int)((h >> 11) % 60U), 50 - sc_bob(t, 340U, 7), 3, sc_turned(0xffc04aU), 0x2a1c48U);
        break;
    case SC_COLOUR: {
        static const u32 gum[4] = {0xff5a8aU, 0xffd03aU, 0x5ae0c0U, 0x8a6affU};
        sc_sky(0x2a2440U, 0x4a3a78U);
        for (u32 i = 0U; i < 11U; i++) {
            u32 r = (seed + i) * 2654435761U;
            int y = (int)((r % 110U + t / (20U + r % 30U)) % 110U) - 12;
            int k = 5 + (int)((r >> 9) % 8U);
            sc_pad((int)((r >> 3) % 140U), y, k, k, 2, gum[r >> 20 & 3U]);
        }
        sc_pixel_bird(50, 30 + sc_bob(t, 1000U, 6), 3, gum[h >> 7 & 3U], 0x2a2440U);
        break;
    }
    case SC_EIGHT: /* a night castle in blocks */
        sc_sky(0x0c0c2cU, 0x2c1c5cU);
        for (u32 i = 0U; i < 14U; i++) {
            u32 r = (seed + i) * 2654435761U;
            if ((t / 400U + i) % 6U) sc_box((int)(r % 146U), (int)((r >> 9) % 46U), 2, 2, 0xffffffU);
        }
        for (int i = 0; i < 3; i++) {
            int x = 76 + i * 22, top = 46 - (int)((h >> i * 3) & 7U) * 2 - (i == 1 ? 12 : 0);
            sc_box(x, top, 18, 80 - top, 0xc0402cU);
            sc_box(x, top - 5, 5, 5, 0xc0402cU), sc_box(x + 13, top - 5, 5, 5, 0xc0402cU);
            sc_box(x + 6, top + 8, 6, 9, t && t / 700U % 3U == (u32)i ? 0xfff080U : 0xf0b030U);
        }
        for (int i = 0; i < 10; i++) sc_box(i * 16, 74, 15, 8, 0x8a4a22U), sc_box(i * 16 - 8, 83, 15, 9, 0x6a3618U);
        sc_pixel_bird(14 + (int)(t / 60U % 24U), 54 - sc_bob(t, 420U, 10), 2, 0xffffffU, 0x0c0c2cU);
        break;
    case SC_SIXTEEN: { /* a floor running to the horizon */
        sc_sky(0x6a5ac0U, 0xc0b0f0U);
        sc_dot(34 + (int)(h % 80U), 30, 16, 0xfff0c0U);
        sc_box(0, 48, 148, 44, 0x3a8a5aU);
        for (int i = 0; i < 6; i++) {
            int y = 48 + ((i * 9 + (int)(t / 45U)) % 54) * 44 / 54;
            sc_bar(0, y, 148, y, 1 + (y - 48) / 14, 0x8ad0a0U);
        }
        for (int i = -4; i <= 4; i++) sc_bar(74 + i * 6, 48, 74 + i * 42, 92, 2, 0x8ad0a0U);
        sc_pixel_bird(24 + (int)((h >> 11) % 70U), 24 + sc_bob(t, 900U, 8), 3, sc_turned(0xe0465aU), 0xffffffU);
        break;
    }
    case SC_SPEED:
        sc_sky(0x0a1a4aU, 0x1a5ac0U);
        for (u32 i = 0U; i < 12U; i++) {
            u32 r = (seed + i) * 2654435761U;
            int x = 180 - (int)((r % 220U + t / (3U + r % 4U)) % 220U);
            sc_bar(x, (int)(6U + (r >> 8) % 72U), x + 14 + (int)(r >> 20 & 31U),
                   (int)(6U + (r >> 8) % 72U), 2, i & 1U ? 0x5ab0ffU : 0xffffffU);
        }
        sc_bird(52 + (int)((h >> 11) % 44U), 42 + sc_bob(t, 300U, 3), 16, 1, sc_turned(0x2a86f0U), 0xd8ecffU, 0);
        sc_bar(30, 40, 46, 40, 3, 0xffd04aU), sc_bar(24, 50, 46, 50, 3, 0xffd04aU);
        break;
    case SC_POLYGON: { /* a turning solid */
        u32 spin = t / 14U + (h & 255U);
        int x[4], y[4];
        sc_sky(0x14141eU, 0x3a3a52U);
        for (u32 i = 0U; i < 4U; i++) {
            x[i] = U(74) + (sc_cos(spin + i * 64U) * U(34) >> 8);
            y[i] = U(48) + (sc_sin(spin + i * 64U) * U(11) >> 8);
        }
        for (u32 i = 0U; i < 4U; i++) {
            static const u32 face[4] = {0xe0504aU, 0x3aa0e0U, 0x4ac06aU, 0xf0b83aU};
            u32 j = (i + 1U) & 3U;
            int top[6] = {U(74), U(10), x[i], y[i], x[j], y[j]};
            int under[6] = {U(74), U(82), x[i], y[i], x[j], y[j]};
            if (y[i] + y[j] < U(96) - 8) continue; /* turned away */
            sc_shape(top, 3, face[i], 256U);
            sc_shape(under, 3, pg_mix(face[i], 0U, 90U), 256U);
        }
        break;
    }
    case SC_ARCADE:
        sc_sky(0x1a0a2aU, 0x3a1450U);
        sc_pad(20, 6, 108, 70, 8, 0x0a0a14U);
        for (int i = 0; i < 5; i++)
            for (int j = 0; j < 3; j++) {
                int y = 22 + j * 11 + (t && (t / 500U + (u32)j) % 2U ? 2 : 0);
                if ((h >> (i + j * 5) & 1U) || j == 0)
                    sc_box(36 + i * 16 + sc_sin(t / 5U) * 6 / 256, y, 9, 7,
                           j == 0 ? 0xff5a8aU : j == 1 ? 0xffd03aU : 0x5ae0c0U);
            }
        a = 74 + sc_sin(t / 7U + (h & 255U)) * 36 / 256;
        sc_box(a - 9, 66, 18, 5, 0xffffffU), sc_box(a - 2, 61, 4, 5, 0xffffffU);
        if (t) sc_box(a - 1, 56 - (int)(t / 8U % 34U), 3, 6, 0xffff80U);
        for (int y = 8; y < 74; y += 4) sc_line(U(22), U(y), U(126), U(y), 12, 0x000000U, 50U);
        for (int i = 0; i < 6; i++)
            sc_dot(10, 12 + i * 13, 3, t && (t / 250U + (u32)i) % 3U == 0U ? 0xffe060U : 0x7a5a20U),
                sc_dot(138, 12 + i * 13, 3,
                       t && (t / 250U + (u32)i) % 3U == 1U ? 0xffe060U : 0x7a5a20U);
        break;
    case SC_COMPUTER:
        sc_sky(0x06140aU, 0x0e2a16U);
        for (int i = 0; i < 4; i++) {
            int w = 30 + (int)((h >> i * 4) % 60U);
            sc_bar(14, 14 + i * 13, 14 + w, 14 + i * 13, 4, 0x3ad06aU);
        }
        sc_bar(14, 66, 18, 70, 3, 0x8affa0U), sc_bar(18, 70, 14, 74, 3, 0x8affa0U);
        if (!t || !(t / 450U % 2U)) sc_box(26, 65, 8, 11, 0x8affa0U);
        break;
    case SC_VECTOR: {
        u32 spin = t / 16U + (h & 255U);
        sc_sky(0x000008U, 0x0a0a20U);
        for (u32 i = 0U; i < 6U; i++) {
            u32 p = spin + i * 256U / 6U, q = p + 256U / 6U;
            int x0 = U(74) + (sc_cos(p) * U(34) >> 8), y0 = U(44) + (sc_sin(p) * U(30) >> 8);
            int x1 = U(74) + (sc_cos(q) * U(34) >> 8), y1 = U(44) + (sc_sin(q) * U(30) >> 8);
            sc_line(x0, y0, x1, y1, U(3), 0x8af0ffU, 256U);
            sc_line(U(74), U(44), x0, y0, U(2), 0x4a90d0U, 256U);
        }
        a = (int)(t / 30U % 40U), b = 74 + a;
        sc_line(U(74 - a), U(10), U(b), U(10), U(2), 0x8af0ffU, 120U);
        break;
    }
    default: { /* a little console of the mind: bright confetti */
        static const u32 candy[5] = {0xff5a6aU, 0xffb03aU, 0xffe04aU, 0x5ad07aU, 0x4ab0ffU};
        sc_sky(0x1a2a5aU, 0x7a3a7aU);
        for (u32 i = 0U; i < 24U; i++) {
            u32 r = (seed + i) * 2654435761U;
            int y = (int)((r % 100U + t / (25U + r % 30U)) % 100U) - 4;
            sc_box((int)((r >> 4) % 144U), y, 5, 5, candy[r >> 16 & 7U ? (r >> 16) % 5U : 0U]);
        }
        sc_pixel_bird(50, 28 + sc_bob(t, 800U, 7), 3, candy[h % 5U], 0x1a2a5aU);
        break;
    }
    }
}

static int sc_has(const char *name, const char *part) {
    for (; *name; name++)
        if (string_starts_with(name, part)) return 1;
    return 0;
}

/* The world of a system, from its name in the library. */
static u32 sc_of_system(const char *name) {
    static const struct { const char *part; u8 kind; } table[] = {
        {"SUPER GAME BOY", SC_POCKET}, {"BOY ADVANCE", SC_HANDHELD}, {"BOY COLOR", SC_COLOUR},
        {"GAME BOY", SC_POCKET}, {"GAME AND WATCH", SC_POCKET}, {"MEGA DUCK", SC_POCKET},
        {"SUPERVISION", SC_POCKET}, {"POKEMON", SC_POCKET}, {"GAME GEAR", SC_COLOUR},
        {"LYNX", SC_COLOUR}, {"NEO GEO POCKET", SC_COLOUR}, {"NINTENDO DS", SC_HANDHELD},
        {"PSP", SC_POLYGON}, {"SNES", SC_SIXTEEN}, {"PC ENGINE", SC_SIXTEEN},
        {"SUPERGRAFX", SC_SIXTEEN}, {"MEGA DRIVE", SC_SPEED}, {"32X", SC_SPEED},
        {"SEGA CD", SC_SPEED}, {"NES", SC_EIGHT}, {"MASTER SYSTEM", SC_EIGHT},
        {"SG-1000", SC_EIGHT}, {"PLAYSTATION", SC_POLYGON}, {"NINTENDO 64", SC_POLYGON},
        {"SATURN", SC_POLYGON}, {"DREAMCAST", SC_POLYGON}, {"DOOM", SC_POLYGON},
        {"QUAKE", SC_POLYGON}, {"VECTREX", SC_VECTOR}, {"VIRTUAL BOY", SC_VECTOR},
        {"MAME", SC_ARCADE}, {"FINALBURN", SC_ARCADE}, {"CAPCOM", SC_ARCADE},
        {"NEO GEO", SC_ARCADE}, {"NAOMI", SC_ARCADE}, {"OPENBOR", SC_ARCADE},
        {"DOS", SC_COMPUTER}, {"AMSTRAD", SC_COMPUTER}, {"ATARI ST", SC_COMPUTER},
        {"ATARI 800", SC_COMPUTER}, {"MSX", SC_COMPUTER}, {"SHARP", SC_COMPUTER},
        {"COMMODORE", SC_COMPUTER}, {"AMIGA", SC_COMPUTER}, {"SPECTRUM", SC_COMPUTER},
        {"WOLFENSTEIN 3D", SC_POLYGON}, {"OUT RUN", SC_SPEED}, {"ONSCRIPTER", SC_COMPUTER}, {"APPLE II", SC_COMPUTER}, {"LASERDISC", SC_SPEED}, {"PC-88", SC_COMPUTER}, {"PC-98", SC_COMPUTER}, {"VIC-20", SC_COMPUTER},
        {"PLUS 4", SC_COMPUTER}, {"C128", SC_COMPUTER}, {"3DO", SC_POLYGON}, {"JAVA PHONE", SC_HANDHELD},
    };
    for (u32 i = 0U; i < sizeof(table) / sizeof(table[0]); i++)
        if (sc_has(name, table[i].part)) return table[i].kind;
    return SC_FANTASY;
}

/* Draws one scene into a card. */
static void sc_draw(struct pg_rect card, int radius, u32 kind, u32 t, u32 seed, u32 turn) {
    sc.card = card, sc.radius = radius, sc.turn = turn;
    /* As large as the card's height allows, in the middle; skies fill the rest. */
    sc.s = card.w * 256 / SC_W < card.h * 256 / SC_H ? card.w * 256 / SC_W : card.h * 256 / SC_H;
    sc.ox = (card.x * 256 + (card.w * 256 - SC_W * sc.s) / 2) >> 4;
    sc.oy = (card.y * 256 + (card.h * 256 - SC_H * sc.s) / 2) >> 4;
    if (kind < SC_POCKET) sc_menu_scene(kind, t, seed);
    else sc_game_scene(kind, t, seed);
}
#undef U
