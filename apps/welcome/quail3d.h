// SPDX-License-Identifier: GPL-2.0-or-later
/* The quail in three dimensions, for the welcome only (apps/welcome/README.md).
 *
 * A few rings of corners swept from the feet up into the curled feather, flat
 * facets, and a small picture with large hard pixels. All of it is numbers in
 * this file: nothing is read, nothing is allocated, and only the program that
 * includes it carries it. The shape is the approved one (brand/quail.py): one
 * outline, one curl, one body colour, yellow beak and feet, and the feather
 * says what it feels.
 *
 *     quail_do(QUAIL_HOP_IN, 360, 230, now);
 *     wait = quail_draw(now);      after your own drawing; restores what it covers
 *     quail_beak(60);              from the voice, whenever it likes
 *     quail_forget();              you drew the whole screen again
 *
 * Any quail_do takes over from where the bird is, so a press never waits. */
#ifndef QUAIL3D_H
#define QUAIL3D_H
#include "bird-kit.h"
#include <math.h>
#include <string.h>

/* How blocky: corners around the body, every which ring, and screen pixels to one of ours. */
#ifndef QUAIL_SIDES
#define QUAIL_SIDES 8
#define QUAIL_PIXEL 3
#define QUAIL_RINGS 0x3b6f
#endif

enum quail_move {
    QUAIL_IDLE, QUAIL_HOP_IN, QUAIL_WALK, QUAIL_LEAVE,  /* x, y: where its feet go */
    QUAIL_LOOK, QUAIL_POINT,                            /* x, y: what it is about */
    QUAIL_TALK, QUAIL_GLAD, QUAIL_SURPRISED             /* to the person */
};

#define QUAIL_SCALE 0.78f   /* screen pixels to a unit of the brand's drawing */
#define QUAIL_LW (248 * 78 / 100 / QUAIL_PIXEL)
#define QUAIL_LH (300 * 78 / 100 / QUAIL_PIXEL)
#define QUAIL_FOOT (QUAIL_LH - 24 / QUAIL_PIXEL)    /* the row of ours its feet stand on */
#define QUAIL_PI 3.14159265f
enum { Q_NONE, Q_BODY, Q_TAIL, Q_WING, Q_WING2, Q_BEAK, Q_FOOT, Q_FOOT2, Q_INK, Q_PALE, Q_MOUTH, Q_SHINE };
#define Q_BODY_RINGS 9
#define Q_RINGS (Q_BODY_RINGS + 6)

/* Rings of the body from the feet up: height, radius, centre. */
static const float q_body[Q_BODY_RINGS][3] = {
    { 3, 47, 0 }, { 13, 69, 0 }, { 30, 80, 0 }, { 54, 82, 0 }, { 74, 77, 0 },
    { 92, 62, -2 }, { 106, 46, -7 }, { 119, 30, -12 }, { 131, 21, -14 },
};
/* The feather's: along the curl, height, radius. One set a mood. */
enum { F_REST, F_SPRING, F_DROOP, F_FLAT, F_BANG };
static const float q_feather[5][6][3] = {
    { { -15, 147, 18 }, { -11, 166, 19 }, { 5, 181, 20 }, { 27, 181, 22 }, { 44, 167, 23 }, { 47, 153, 14 } },
    { { -14, 150, 18 }, { -11, 172, 19 }, { 2, 190, 21 }, { 20, 194, 22 }, { 35, 182, 23 }, { 40, 168, 13 } },
    { { -9, 141, 18 }, { 9, 148, 18 }, { 29, 147, 19 }, { 47, 135, 20 }, { 56, 120, 18 }, { 58, 107, 10 } },
    { { -10, 141, 17 }, { 8, 147, 15 }, { 28, 148, 15 }, { 48, 147, 17 }, { 66, 146, 17 }, { 78, 145, 9 } },
    { { -12, 146, 15 }, { -10, 166, 15 }, { -9, 184, 17 }, { -8, 203, 23 }, { -8, 220, 23 }, { -8, 232, 12 } },
};

/* What eases by itself: a value, its speed and where it goes. */
struct q_ease { float at, speed, to; };
static struct {
    enum quail_move move;
    int64_t begun, clock, blink;
    float x, y, from_x, to_x, to_y, from_y, up, hop;
    int hops, hop_at, side;
    struct q_ease heading, twist, pitch, roll, tall, size, wing, sway, open, feather[6][3];
    bool smile, here, moving;
    int mood, beak;
    int saved_x, saved_y, saved_w, saved_h;
} q;
static uint32_t q_under[(QUAIL_LW + 2) * QUAIL_PIXEL * (QUAIL_LH + 2) * QUAIL_PIXEL];
static uint8_t q_id[QUAIL_LH][QUAIL_LW], q_tone[QUAIL_LH][QUAIL_LW];
static float q_deep[QUAIL_LH][QUAIL_LW];

/* ---- The picture ---- */

struct q_point { float x, y, z; };  /* ours: right, down, towards the person */
static float q_sin, q_cos, q_psin, q_pcos, q_rsin, q_rcos, q_wide, q_high;

/* A point of the bird (to its left, up, forward) into our picture. */
static struct q_point q_place(float side, float up, float front)
{
    side *= q_wide, front *= q_wide, up *= q_high;
    float u = up * q_pcos - front * q_psin, f = up * q_psin + front * q_pcos;
    float x = f * q_sin + side * q_cos, z = f * q_cos - side * q_sin;
    float rx = x * q_rcos + u * q_rsin, ru = u * q_rcos - x * q_rsin;
    /* Seen from a little above. */
    float k = QUAIL_SCALE / QUAIL_PIXEL;
    return (struct q_point){ QUAIL_LW / 2.0f + rx * k, QUAIL_FOOT - (ru * 0.985f - z * 0.17f) * k, z * 0.985f + ru * 0.17f };
}

static int q_shade(struct q_point a, struct q_point b, struct q_point c)
{
    float ux = b.x - a.x, uy = b.y - a.y, vx = c.x - a.x, vy = c.y - a.y;
    float k = QUAIL_SCALE / QUAIL_PIXEL, uz = (b.z - a.z) * k, vz = (c.z - a.z) * k;
    float nx = uy * vz - uz * vy, ny = uz * vx - ux * vz, nz = ux * vy - uy * vx;
    float size = sqrtf(nx * nx + ny * ny + nz * nz);
    if (size < 1e-6f)
        return 3;
    if (nz < 0)
        size = -size;
    float light = (-0.42f * nx - 0.62f * ny + 0.66f * nz) / size;
    int tone = (int)(light * 4.6f + 0.9f);
    return tone < 0 ? 0 : tone > 5 ? 5 : tone;
}

static void q_triangle(struct q_point a, struct q_point b, struct q_point c, int id, int tone)
{
    float area = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
    if (area > -1e-4f && area < 1e-4f)
        return;
    float low = fminf(a.y, fminf(b.y, c.y)), high = fmaxf(a.y, fmaxf(b.y, c.y));
    float left = fminf(a.x, fminf(b.x, c.x)), right = fmaxf(a.x, fmaxf(b.x, c.x));
    int y0 = low < 0 ? 0 : (int)low, y1 = high >= QUAIL_LH ? QUAIL_LH - 1 : (int)high;
    int x0 = left < 0 ? 0 : (int)left, x1 = right >= QUAIL_LW ? QUAIL_LW - 1 : (int)right;
    float one = 1 / area;
    for (int y = y0; y <= y1; y++)
        for (int x = x0; x <= x1; x++) {
            float px = x + 0.5f, py = y + 0.5f;
            float wb = ((px - a.x) * (c.y - a.y) - (py - a.y) * (c.x - a.x)) * one;
            float wc = ((b.x - a.x) * (py - a.y) - (b.y - a.y) * (px - a.x)) * one;
            if (wb < 0 || wc < 0 || wb + wc > 1)
                continue;
            float z = a.z + wb * (b.z - a.z) + wc * (c.z - a.z);
            if (z > q_deep[y][x])
                q_deep[y][x] = z, q_id[y][x] = (uint8_t)id, q_tone[y][x] = (uint8_t)tone;
        }
}

static void q_quad(struct q_point a, struct q_point b, struct q_point c, struct q_point d, int id)
{
    int tone = q_shade(a, b, c);
    if ((c.x - a.x) * (c.x - a.x) + (c.y - a.y) * (c.y - a.y) < 1e-3f)
        tone = q_shade(a, b, d);
    q_triangle(a, b, c, id, tone);
    q_triangle(a, c, d, id, tone);
}

/* A spot of one colour on the bird, in whole pixels so that its shape stays the same while
 * the bird moves. Its corners are cut when it is large enough. */
static void q_spot(struct q_point at, float width, float height, int id)
{
    int w = (int)(width + 0.5f), h = (int)(height + 0.5f);
    w = w < 1 ? 1 : w, h = h < 1 ? 1 : h;
    int left = (int)floorf(at.x - w / 2.0f + 0.5f), top = (int)floorf(at.y - h / 2.0f + 0.5f);
    int cut = w >= 5 ? 2 : w >= 3 && h >= 4 ? 1 : 0;
    for (int y = 0; y < h; y++)
        for (int x = 0; x < w; x++) {
            int edge = (x < w - 1 - x ? x : w - 1 - x) + (y < h - 1 - y ? y : h - 1 - y);
            int px = left + x, py = top + y;
            if (edge >= cut && px >= 0 && py >= 0 && px < QUAIL_LW && py < QUAIL_LH && q_id[py][px] &&
                    q_deep[py][px] < at.z + 14)
                q_id[py][px] = (uint8_t)id;
        }
}

static float q_radius(float up)
{
    for (int i = 1; i < Q_BODY_RINGS; i++)
        if (up <= q_body[i][0]) {
            float t = (up - q_body[i - 1][0]) / (q_body[i][0] - q_body[i - 1][0]);
            return q_body[i - 1][1] + t * (q_body[i][1] - q_body[i - 1][1]);
        }
    return 0;
}

/* Corners stand out a little and sides in a little, so the outline keeps its width. */
#define Q_CORNER (1 + 0.55f * (1 / cosf(QUAIL_PI / QUAIL_SIDES) - 1))

static void q_shape(void)
{
    static struct q_point ring[Q_RINGS][QUAIL_SIDES];
    float line[Q_RINGS][3];
    int rings = 0;
    memset(q_id, 0, sizeof(q_id));
    for (int y = 0; y < QUAIL_LH; y++)
        for (int x = 0; x < QUAIL_LW; x++)
            q_deep[y][x] = -1e9f;
    for (int i = 0; i < Q_RINGS; i++) {
        if (!(QUAIL_RINGS >> i & 1))
            continue;
        if (i < Q_BODY_RINGS)
            line[rings][0] = q_body[i][2], line[rings][1] = q_body[i][0], line[rings][2] = q_body[i][1];
        else
            for (int n = 0; n < 3; n++)
                line[rings][n] = q.feather[i - Q_BODY_RINGS][n].at;
        rings++;
    }
    for (int i = 0; i < rings; i++) {
        float *at = line[i], bend = at[1] > 100 ? (at[1] - 100) / 100 : 0;
        float along = at[0] + q.sway.at * bend * bend, turn = q.twist.at * fminf(1, fmaxf(0, (at[1] - 70) / 60));
        float dc = 0, du = 1;
        if (i && at[1] > 112) {
            float *before = line[i - 1], *after = line[i + 1 < rings ? i + 1 : i];
            dc = after[0] - before[0], du = after[1] - before[1];
            float size = sqrtf(dc * dc + du * du);
            dc /= size, du /= size;
        }
        float s = sinf(turn), c = cosf(turn);
        for (int n = 0; n < QUAIL_SIDES; n++) {
            float a = (n + 0.5f) * 2 * QUAIL_PI / QUAIL_SIDES, r = at[2] * Q_CORNER;
            float in = r * cosf(a), across = r * sinf(a);
            float f = along + in * du, u = at[1] - in * dc;
            ring[i][n] = q_place(f * s + across * c, u, f * c - across * s);
        }
        for (int n = 0; i && n < QUAIL_SIDES; n++) {
            int m = (n + 1) % QUAIL_SIDES;
            q_quad(ring[i - 1][n], ring[i - 1][m], ring[i][m], ring[i][n], Q_BODY);
        }
    }
    for (int end = 0; end < rings; end += rings - 1)
        for (int n = 1; n + 1 < QUAIL_SIDES; n++)
            q_triangle(ring[end][0], ring[end][n], ring[end][n + 1], Q_BODY,
                       q_shade(ring[end][0], ring[end][QUAIL_SIDES / 3], ring[end][2 * QUAIL_SIDES / 3]));

    /* The tail: a short point at the back, a little up. */
    struct q_point tip = q_place(0, 93 , -106), base[4] = {
        q_place(-21, 66, -66), q_place(0, 92, -58), q_place(21, 66, -66), q_place(0, 46, -74) };
    for (int n = 0; n < 4; n++)
        q_triangle(base[n], base[(n + 1) & 3], tip, Q_BODY, q_shade(base[n], base[(n + 1) & 3], tip));

    /* The wings lie on the sides; one may be lifted to show something. */
    float flat = cosf(QUAIL_PI / QUAIL_SIDES) * Q_CORNER;
    for (int hand = -1; hand <= 1; hand += 2) {
        static const float edge[5][2] = { { 6, 58 }, { -22, 62 }, { -56, 46 }, { -30, 24 }, { 2, 30 } };
        float lift = hand == q.side ? q.wing.at : 0, s = sinf(lift), c = cosf(lift), out = 82 * flat;
        struct q_point rim[5], middle, foot[5];
        for (int n = 0; n < 5; n++) {
            /* It turns up about the shoulder, forward and out. */
            float f = edge[n][0], u = edge[n][1] - 56, away = 2;
            float hang = u * c - f * s * 0.9f, reach = f * c + u * s;
            rim[n] = q_place(hand * (out + away + s * 26 * (n == 2 ? 1.5f : 0.5f)), 56 + hang, reach + s * 20);
            foot[n] = q_place(hand * (out - 8), 56 + hang * 0.9f, reach * 0.9f + s * 20);
        }
        float f = -20, u = -12;
        middle = q_place(hand * (out + 11 + s * 20), 56 + u * c - f * s * 0.9f, f * c + u * s + s * 20);
        for (int n = 0; n < 5; n++) {
            q_triangle(rim[n], rim[(n + 1) % 5], middle, hand < 0 ? Q_WING : Q_WING2, q_shade(rim[n], rim[(n + 1) % 5], middle));
            q_quad(foot[n], foot[(n + 1) % 5], rim[(n + 1) % 5], rim[n], hand < 0 ? Q_WING : Q_WING2);
        }
    }

    /* The beak: a small point that opens as an O. Nothing below it. */
    float face = q_radius(60) * flat, open = q.open.at;
    float gape = open * 12, tip_at = face + 25 - open * 9;
    struct q_point left = q_place(-13 - open * 2, 60, face - 3), right = q_place(13 + open * 2, 60, face - 3);
    struct q_point top = q_place(0, 70 + gape * 0.7f, face - 3), under = q_place(0, 51 - gape, face - 3);
    struct q_point front = q_place(0, 57, tip_at);
    q_triangle(left, top, front, Q_BEAK, 4), q_triangle(top, right, front, Q_BEAK, 3);
    q_triangle(left, under, front, Q_BEAK, 2), q_triangle(under, right, front, Q_BEAK, 1);

    /* Feet: two flat blocks. In a hop they hang. */
    for (int hand = -1; hand <= 1; hand += 2) {
        float hang = q.up > 2 ? -5 : 0, step = q.up > 2 ? hand * 5 : 0, stiff = q_high;
        q_high = 1;
        struct q_point p[8];
        for (int n = 0; n < 8; n++)
            p[n] = q_place(hand * 25 + (n & 1 ? 13 : -13), (n & 2 ? 9 : -2) + hang, (n & 4 ? 48 : 12) + step);
        int id = hand < 0 ? Q_FOOT : Q_FOOT2;
        q_quad(p[4], p[5], p[7], p[6], id), q_quad(p[2], p[3], p[7], p[6], id);
        q_quad(p[0], p[2], p[6], p[4], id), q_quad(p[1], p[3], p[7], p[5], id);
        q_quad(p[0], p[1], p[3], p[2], id);
        q_high = stiff;
    }
}

/* Lines where one part ends in front of another, then the eyes over it, then the outline. */
static void q_lines(int64_t now)
{
    static uint8_t mark[QUAIL_LH][QUAIL_LW];
    memset(mark, 0, sizeof(mark));
    for (int y = 0; y < QUAIL_LH; y++)
        for (int x = 0; x < QUAIL_LW; x++) {
            if (!q_id[y][x])
                continue;
            for (int way = 0; way < 2; way++) {
                int nx = x + !way, ny = y + way;
                if (nx >= QUAIL_LW || ny >= QUAIL_LH || !q_id[ny][nx])
                    continue;
                float jump = q_deep[y][x] - q_deep[ny][nx];
                bool other = q_id[y][x] != q_id[ny][nx] && !(q_id[y][x] == Q_MOUTH || q_id[ny][nx] == Q_MOUTH);
                if (!other && jump < 22 && jump > -22)
                    continue;
                if (jump > 0) mark[ny][nx] = 1;
                else mark[y][x] = 1;
            }
        }
    for (int y = 0; y < QUAIL_LH; y++)
        for (int x = 0; x < QUAIL_LW; x++)
            if (mark[y][x])
                q_id[y][x] = Q_INK;

    float around = QUAIL_SIDES > 4 ? 0.56f : 0.46f, k = QUAIL_SCALE / QUAIL_PIXEL;
    float facet = 2 * QUAIL_PI / QUAIL_SIDES, off = around - facet * floorf(around / facet + 0.5f);
    float r = q_radius(72) * cosf(QUAIL_PI / QUAIL_SIDES) * Q_CORNER / cosf(off);
    bool shut = now >= q.blink && now < q.blink + 130 && q.size.at < 1.1f;
    for (int hand = -1; hand <= 1; hand += 2) {
        float side = hand * sinf(around) * r, front = cosf(around) * r;
        struct q_point at = q_place(side, 72, front);
        float turned = q.heading.at + hand * around, seen = cosf(turned);
        if (seen < 0.25f)
            continue;
        float size = q.size.at, wide = 11.5f * size * k * (0.45f + 0.55f * seen), high = 17 * size * k;
        if (q.smile) {
            int w = (int)(9 * k * (0.4f + 0.6f * seen) + 0.5f), cx = (int)at.x, cy = (int)at.y;
            for (int n = -w; n <= w; n++) {
                int y = cy + (n < 0 ? -n : n) - w / 2;
                if (cx + n >= 0 && cx + n < QUAIL_LW && y >= 0 && y + 1 < QUAIL_LH && q_id[y][cx + n]) {
                    q_id[y][cx + n] = Q_INK;
                    if (QUAIL_PIXEL < 4) q_id[y + 1][cx + n] = Q_INK;
                }
            }
        } else if (shut)
            q_spot(at, wide + 1, 1, Q_INK);
        else {
            q_spot(at, wide, high, Q_INK);
            if (size > 1.2f)
                q_spot((struct q_point){ at.x + wide * 0.2f, at.y - high * 0.22f, at.z }, 6 * k, 7.5f * k, Q_SHINE);
        }
    }
    float open = q.open.at, front = cosf(q.heading.at);
    if (open > 0.15f && front > 0.1f)
        q_spot(q_place(0, 60, q_radius(60) * cosf(QUAIL_PI / QUAIL_SIDES) * Q_CORNER + 6), 15 * open * k * front, 21 * open * k, Q_MOUTH);
    for (int round = Q_INK; round <= Q_PALE; round++) {
        memset(mark, 0, sizeof(mark));
        for (int y = 0; y < QUAIL_LH; y++)
            for (int x = 0; x < QUAIL_LW; x++)
                if (!q_id[y][x] && ((x && q_id[y][x - 1]) || (y && q_id[y - 1][x]) ||
                        (x + 1 < QUAIL_LW && q_id[y][x + 1]) || (y + 1 < QUAIL_LH && q_id[y + 1][x])))
                    mark[y][x] = 1;
        for (int y = 0; y < QUAIL_LH; y++)
            for (int x = 0; x < QUAIL_LW; x++)
                if (mark[y][x])
                    q_id[y][x] = (uint8_t)round;
#ifdef QUAIL_THICK  /* the outline of small pixels is two of them wide */
        if (round == Q_INK && !(mark[0][0] & 2)) {
            static int again;
            if (!again++) { round--; continue; }
            again = 0;
        }
#endif
    }
}

static uint32_t q_color(int id, int tone)
{
    static const uint32_t orange[6] = { 0xd2601f, 0xe36f29, 0xf27d33, 0xff8a3c, 0xff984d, 0xffa660 };
    static const uint32_t yellow[6] = { 0xd99b1c, 0xe8ad2a, 0xf5c03c, 0xffd34d, 0xffde72, 0xffe68c };
    switch (id) {
    case Q_BEAK: case Q_FOOT: case Q_FOOT2: return yellow[tone];
    case Q_INK: return 0x0b0d15;
    case Q_PALE: return 0xfff8ee;
    case Q_MOUTH: return 0x5a1420;
    case Q_SHINE: return 0xffffff;
    default: return orange[tone];
    }
}

/* ---- How it moves ---- */

static void q_pull(struct q_ease *e, float stiff, float calm)
{
    float dt = 1 / 120.0f;
    e->speed += ((e->to - e->at) * stiff - e->speed * calm) * dt;
    e->at += e->speed * dt;
}

static bool q_busy(const struct q_ease *e, float small)
{
    float far = e->to - e->at;
    return far > small || far < -small || e->speed > small * 8 || e->speed < -small * 8;
}

static void q_feel(int mood)
{
    q.mood = mood;
    for (int i = 0; i < 6; i++)
        for (int n = 0; n < 3; n++)
            q.feather[i][n].to = q_feather[mood][i][n];
}

static void q_face(float heading)
{
    q.heading.to = heading;
    if (heading > 0.05f || heading < -0.05f)
        q.twist.to = heading > 0 ? 0.6f : -0.6f;
}

static void quail_beak(int open)
{
    q.beak = open;
}

static void quail_forget(void)
{
    q.saved_w = 0;
}

static void quail_do(enum quail_move move, int x, int y, int64_t now)
{
    float way;
    if (!q.here) {
        memset(&q, 0, sizeof(q));
        q.tall.at = q.size.at = 1;
        q_feel(F_REST);
        for (int i = 0; i < 6; i++)
            for (int n = 0; n < 3; n++)
                q.feather[i][n].at = q.feather[i][n].to;
        q.x = x, q.y = y, q.here = true;
        q.clock = now, q.blink = now + 1700;
        if (move == QUAIL_HOP_IN)
            q.x = x < KIT_W * 2 / 3 ? -90 : KIT_W + 90;
        q_face(0.42f);
        q.heading.at = q.heading.to, q.twist.at = q.twist.to;
    }
    q.move = move, q.begun = now;
    q.smile = move == QUAIL_GLAD;
    q.size.to = move == QUAIL_SURPRISED ? 1.5f : 1;
    q.wing.to = q.pitch.to = q.roll.to = 0;
    q.tall.to = 1;
    q.hops = q.hop_at = 0;
    way = x > q.x ? 1 : -1;
    switch (move) {
    case QUAIL_HOP_IN: case QUAIL_WALK: case QUAIL_LEAVE: {
        float far = fabsf(x - q.x), high = fabsf(y - q.y);
        q.from_x = q.x, q.from_y = q.y, q.to_x = x, q.to_y = y;
        q.hops = (int)(fmaxf(far, high) / 74 + 0.9f);
        if (!q.hops) q.hops = 1;
        q.hop = 0;
        q_face(way * 1.05f);
        q_feel(move == QUAIL_LEAVE ? F_REST : F_REST);
        break;
    }
    case QUAIL_LOOK:
        q_face(way * 0.95f);
        q_feel(F_REST);
        q.pitch.to = fminf(0.16f, fmaxf(-0.1f, (y - (q.y - 60)) * 0.0012f));
        break;
    case QUAIL_POINT:
        /* It leans over and the feather itself stretches out at the thing. */
        q_face(way * 0.92f);
        q_feel(F_FLAT);
        q.side = way > 0 ? 1 : -1;
        q.pitch.to = 0.17f;
        q.wing.to = 0;
        break;
    case QUAIL_GLAD:
        q_face(q.heading.to < 0 ? -0.3f : 0.3f);
        q_feel(F_SPRING);
        q.from_x = q.to_x = q.x, q.from_y = q.to_y = q.y, q.hops = 2, q.hop = 0;
        break;
    case QUAIL_SURPRISED:
        q_face(q.heading.to < 0 ? -0.25f : 0.25f);
        q_feel(F_BANG);
        q.from_x = q.to_x = q.x, q.from_y = q.to_y = q.y, q.hops = 1, q.hop = 0;
        break;
    default:
        q_face(q.heading.to < 0 ? -0.35f : 0.35f);
        q_feel(F_REST);
    }
}

/* One step of 1/120 second. */
static void q_step(void)
{
    float squash = 1;
    q.up = 0;
    if (q.hops) {
        /* A hop: crouch, fly, land. Little ones in place, longer ones on the way. */
        bool on_way = q.move == QUAIL_WALK || q.move == QUAIL_HOP_IN || q.move == QUAIL_LEAVE;
        float length = on_way ? 0.34f : 0.36f, high = on_way ? 26 : q.move == QUAIL_SURPRISED ? 16 : 30;
        q.hop += 1 / 120.0f / length;
        if (q.hop >= 1) {
            q.hop = 0;
            if (++q.hop_at >= q.hops)
                q.hops = 0, q.x = q.to_x, q.y = q.to_y;
        }
        if (q.hops) {
            float t = (q.hop - 0.2f) / 0.62f;
            t = t < 0 ? 0 : t > 1 ? 1 : t;
            float done = (q.hop_at + t) / q.hops, x = q.x;
            q.x = q.from_x + (q.to_x - q.from_x) * done, q.y = q.from_y + (q.to_y - q.from_y) * done;
            q.up = 4 * t * (1 - t) * high;
            squash = t <= 0 ? 0.88f : t >= 1 ? 0.88f : 1.07f;
            q.sway.speed += (q.x - x) * -3.2f;
            q.sway.speed += t <= 0 || t >= 1 ? 1.4f : -0.6f;
        } else {
            squash = 0.9f;
            if (q.move == QUAIL_HOP_IN || q.move == QUAIL_WALK)
                quail_do(QUAIL_IDLE, 0, 0, q.clock);
            else if (q.move == QUAIL_SURPRISED)
                ;
            else if (q.move == QUAIL_GLAD)
                q.smile = true;
        }
    }
    q.tall.to = squash;
    int64_t since = q.clock - q.begun;
    if (q.move == QUAIL_POINT && since > 420) {
        /* Three small pecks towards it, then it holds still. */
        float t = (since - 420) / 1000.0f;
        q.pitch.to = 0.17f + (t < 1.05f ? 0.11f * fmaxf(0, sinf(t * 2 * QUAIL_PI / 0.35f)) : 0);
    }
    float open = q.move == QUAIL_SURPRISED && since < 1500 ? 0.9f : q.beak / 100.0f;
    q.open.to = open;
    q_pull(&q.heading, 150, 19), q_pull(&q.twist, 70, 11), q_pull(&q.pitch, 260, 24), q_pull(&q.roll, 160, 18);
    q_pull(&q.tall, 620, 27), q_pull(&q.size, 420, 34), q_pull(&q.wing, 180, 20), q_pull(&q.sway, 170, 9);
    q_pull(&q.open, 1500, 70);
    q.sway.speed -= q.heading.speed * 0.5f;
    for (int i = 0; i < 6; i++)
        for (int n = 0; n < 3; n++)
            q_pull(&q.feather[i][n], 210 - i * 14, 15);
}

static bool q_still(void)
{
    bool busy = q.hops || (q.move == QUAIL_POINT && q.clock - q.begun < 1700) || (q.move == QUAIL_SURPRISED && q.clock - q.begun < 1700) ||
        q_busy(&q.heading, 0.01f) || q_busy(&q.twist, 0.01f) || q_busy(&q.pitch, 0.005f) || q_busy(&q.tall, 0.004f) ||
        q_busy(&q.size, 0.01f) || q_busy(&q.sway, 0.4f) || q_busy(&q.open, 0.03f) || q_busy(&q.wing, 0.02f);
    for (int i = 0; i < 6; i++)
        busy = busy || q_busy(&q.feather[i][0], 0.4f) || q_busy(&q.feather[i][1], 0.4f);
    return !busy;
}

static int quail_draw(int64_t now)
{
    uint32_t *canvas = kit_canvas();
    if (!q.here)
        return -1;
    if (now - q.clock > 250)
        q.clock = now - 8;      /* it was still, or the lid was shut */
    for (; q.clock + 8 <= now; q.clock += 8)
        q_step();
    if (now >= q.blink + 130)
        q.blink = now + 2200 + (now * 7919 & 2047);
    if (q.saved_w) {
        for (int y = 0; y < q.saved_h; y++)
            memcpy(canvas + (q.saved_y + y) * KIT_W + q.saved_x, q_under + y * q.saved_w, (size_t)q.saved_w * 4);
        kit_changed(q.saved_x, q.saved_y, q.saved_w, q.saved_h);
        q.saved_w = 0;
    }
    q_sin = sinf(q.heading.at), q_cos = cosf(q.heading.at);
    q_psin = sinf(q.pitch.at), q_pcos = cosf(q.pitch.at);
    q_rsin = sinf(q.roll.at), q_rcos = cosf(q.roll.at);
    q_high = q.tall.at, q_wide = 1 + (1 - q.tall.at) * 0.5f;
    q_shape();
    q_lines(now);

    int left = QUAIL_LW, right = 0, top = QUAIL_LH, bottom = 0;
    for (int y = 0; y < QUAIL_LH; y++)
        for (int x = 0; x < QUAIL_LW; x++)
            if (q_id[y][x]) {
                left = x < left ? x : left, right = x >= right ? x + 1 : right;
                top = y < top ? y : top, bottom = y + 1;
            }
    /* Its pixels stay on one grid of the screen. */
    int ox = ((int)(q.x / QUAIL_PIXEL + 200.5f) - 200 - QUAIL_LW / 2) * QUAIL_PIXEL;
    int oy = ((int)((q.y - q.up) / QUAIL_PIXEL + 200.5f) - 200 - QUAIL_FOOT) * QUAIL_PIXEL;
    int x0 = ox + left * QUAIL_PIXEL, x1 = ox + right * QUAIL_PIXEL, y0 = oy + top * QUAIL_PIXEL, y1 = oy + bottom * QUAIL_PIXEL;
    x0 = x0 < 0 ? 0 : x0, y0 = y0 < 0 ? 0 : y0, x1 = x1 > KIT_W ? KIT_W : x1, y1 = y1 > KIT_H ? KIT_H : y1;
    if (x0 < x1 && y0 < y1) {
        q.saved_x = x0, q.saved_y = y0, q.saved_w = x1 - x0, q.saved_h = y1 - y0;
        for (int y = y0; y < y1; y++) {
            uint32_t *row = canvas + y * KIT_W;
            const uint8_t *id = q_id[(y - oy) / QUAIL_PIXEL], *tone = q_tone[(y - oy) / QUAIL_PIXEL];
            memcpy(q_under + (y - y0) * q.saved_w, row + x0, (size_t)q.saved_w * 4);
            for (int x = x0; x < x1; x++) {
                int at = (x - ox) / QUAIL_PIXEL;
                if (id[at])
                    row[x] = q_color(id[at], tone[at]);
            }
        }
        kit_changed(x0, y0, x1 - x0, y1 - y0);
    }
    if (!q_still() || now >= q.blink)
        return 16;
    return (int)(q.blink - now);
}
#endif
