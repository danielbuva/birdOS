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
 *     quail_do(QUAIL_FLY_IN, 360, 230, now);
 *     wait = quail_draw(now);      after your own drawing; restores what it covers
 *     quail_beak(60);              from the voice, whenever it likes
 *     quail_forget();              you drew the whole screen again: call it before quail_draw
 *
 * It goes from place to place on its wings and lands on a perch nobody sees; on one
 * it folds them, and now and then tilts or ruffles. Once it has done what it was asked
 * it turns to face the person and stares. Any quail_do takes over from
 * where the bird is, in the air too, so a press never waits. */
#ifndef QUAIL3D_H
#define QUAIL3D_H
/* A program without a C library (launcher/bird-welcome-first.h) brings its own
 * canvas, math and memory copies, and defines QUAIL_BARE. */
#ifndef QUAIL_BARE
#include "bird-kit.h"
#include <math.h>
#include <string.h>
#endif

/* The first program flies him here. Welcome resumes on this same perch. */
#define QUAIL_HOME_X (KIT_W / 2)
#define QUAIL_HOME_Y (KIT_H / 2 - 4)

/* How blocky (big blocks, picked of three, 2026-12-25): corners around the
 * body, screen pixels to one of ours, and which of the rings below are used. */
#define QUAIL_SIDES 4
#define QUAIL_PIXEL 4
#define QUAIL_RINGS 0x7552

enum quail_move {
    QUAIL_IDLE, QUAIL_FLY_IN, QUAIL_FLY, QUAIL_FLY_OUT, /* x, y: where its feet go */
    QUAIL_LOOK, QUAIL_POINT,                            /* x, y: what it is about */
    QUAIL_TALK, QUAIL_GLAD, QUAIL_SURPRISED             /* to the person */
};

#define QUAIL_SCALE 0.78f   /* screen pixels to a unit of the brand's drawing */
#define QUAIL_LW (336 / QUAIL_PIXEL)       /* room for the open wings */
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
    float x, y, from_x, to_x, to_y, from_y, up;
    float vx, vy, from_vx, from_vy;     /* so that a new flight goes on from the old one */
    float flight, length, beat, swing;  /* seconds flown and to fly, where the wings are, how far they go */
    bool flying;
    struct q_ease heading, twist, pitch, tall, size, sway, open, spread, glide, square, feather[6][3];
    bool smile, here, moving, staring;
    int64_t fidget;                     /* the next small movement */
    int fidgets;
    int beak;
    int saved_x, saved_y, saved_w, saved_h;
} q;
static uint32_t q_under[(QUAIL_LW + 2) * QUAIL_PIXEL * (QUAIL_LH + 2) * QUAIL_PIXEL];
static uint8_t q_id[QUAIL_LH][QUAIL_LW], q_tone[QUAIL_LH][QUAIL_LW];
static float q_deep[QUAIL_LH][QUAIL_LW];

/* ---- The picture ---- */

struct q_point { float x, y, z; };  /* ours: right, down, towards the person */
static float q_sin, q_cos, q_psin, q_pcos, q_wide, q_high;

/* A point of the bird (to its left, up, forward) into our picture. */
static struct q_point q_place(float side, float up, float front)
{
    side *= q_wide, front *= q_wide, up *= q_high;
    float u = up * q_pcos - front * q_psin, f = up * q_psin + front * q_pcos;
    float x = f * q_sin + side * q_cos, z = f * q_cos - side * q_sin;
    /* Seen from a little above. */
    float k = QUAIL_SCALE / QUAIL_PIXEL;
    return (struct q_point){ QUAIL_LW / 2.0f + x * k, QUAIL_FOOT - (u * 0.985f - z * 0.17f) * k, z * 0.985f + u * 0.17f };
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

static void q_folded_wings(float out)
{
    for (int hand = -1; hand <= 1; hand += 2) {
        static const float edge[5][2] = { { 6, 58 }, { -22, 62 }, { -56, 46 }, { -30, 24 }, { 2, 30 } };
        int id = hand < 0 ? Q_WING : Q_WING2;
        struct q_point rim[5], foot[5], middle = q_place(hand * (out + 11), 44, -20);
        for (int n = 0; n < 5; n++) {
            rim[n] = q_place(hand * (out + 2), edge[n][1], edge[n][0]);
            foot[n] = q_place(hand * (out - 8), 56 + (edge[n][1] - 56) * 0.9f, edge[n][0] * 0.9f);
        }
        for (int n = 0; n < 5; n++) {
            q_triangle(rim[n], rim[(n + 1) % 5], middle, id, q_shade(rim[n], rim[(n + 1) % 5], middle));
            q_quad(foot[n], foot[(n + 1) % 5], rim[(n + 1) % 5], rim[n], id);
        }
    }
}

/* A point of an open wing: s out along it, f forward. It bends at Q_ELBOW, and the outer
 * part follows the inner one a little late, which is what makes a beat look like one. */
#define Q_ELBOW 36
static struct q_point q_on_wing(int hand, float root, float s, float f, float inner, float outer)
{
    float near = s < Q_ELBOW ? s : Q_ELBOW, far = s - near;
    float side = root + near * cosf(inner) + far * cosf(outer);
    float up = 66 + near * sinf(inner) + far * sinf(outer);
    return q_place(hand * side, up, f - 6);
}

/* Open wings: short and broad with a pointed tip, one leaf shape and no finger feathers, in
 * proportion to the body. The beat is shallow, so that they look one size all through it. */
static void q_open_wings(float out)
{
    static const float inner[4][2] = { { 0, 28 }, { Q_ELBOW, 30 }, { Q_ELBOW, -34 }, { 0, -32 } };
    static const float outer[5][2] = { { Q_ELBOW, 30 }, { 62, 18 }, { 82, -12 }, { 60, -32 }, { Q_ELBOW, -34 } };
    float open = q.spread.at > 1 ? 1 : q.spread.at;
    float a = 0.12f + 0.42f * q.swing * sinf(q.beat), b = 0.08f + 0.5f * q.swing * sinf(q.beat - 0.4f);
    /* Gliding they are stiff and bowed: up from the shoulder, down towards the tips. */
    a += (0.16f - a) * q.glide.at, b += (-0.22f - b) * q.glide.at;
    for (int hand = -1; hand <= 1; hand += 2) {
        int id = hand < 0 ? Q_WING : Q_WING2;
        struct q_point p[5], middle = q_on_wing(hand, out - 10, 17 * open, -2, a, b);
        for (int n = 0; n < 4; n++)
            p[n] = q_on_wing(hand, out - 10, inner[n][0] * open, inner[n][1], a, b);
        for (int n = 0; n < 4; n++)
            q_triangle(p[n], p[(n + 1) & 3], middle, id, q_shade(p[n], p[(n + 1) & 3], middle));
        middle = q_on_wing(hand, out - 10, 52 * open, -8, a, b);
        for (int n = 0; n < 5; n++)
            p[n] = q_on_wing(hand, out - 10, outer[n][0] * open, outer[n][1], a, b);
        for (int n = 0; n < 5; n++)
            q_triangle(p[n], p[(n + 1) % 5], middle, id, q_shade(p[n], p[(n + 1) % 5], middle));
    }
}

/* Corners stand out a little and sides in a little, so the outline keeps its width. */
#define Q_CORNER (1 + 0.55f * (1 / cosf(QUAIL_PI / QUAIL_SIDES) - 1))

static void q_shape(void)
{
    static struct q_point ring[Q_RINGS][QUAIL_SIDES];
    float line[Q_RINGS][3];
    int rings = 0, body = 0;
    memset(q_id, 0, sizeof(q_id));
    for (int y = 0; y < QUAIL_LH; y++)
        for (int x = 0; x < QUAIL_LW; x++)
            q_deep[y][x] = -1e9f;
    for (int i = 0; i < Q_RINGS; i++) {
        if (!(QUAIL_RINGS >> i & 1))
            continue;
        body += i < Q_BODY_RINGS;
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
        turn += ((i < body ? 0 : QUAIL_PI / 2) - turn) * q.square.at;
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
    struct q_point tip = q_place(0, 93, -106), base[4] = {
        q_place(-21, 66, -66), q_place(0, 92, -58), q_place(21, 66, -66), q_place(0, 46, -74) };
    for (int n = 0; n < 4; n++)
        q_triangle(base[n], base[(n + 1) & 3], tip, Q_BODY, q_shade(base[n], base[(n + 1) & 3], tip));

    float flat = cosf(QUAIL_PI / QUAIL_SIDES) * Q_CORNER;
    if (q.spread.at > 0.2f)
        q_open_wings(82 * flat);
    else
        q_folded_wings(82 * flat);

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
        bool reaching = q.flying && q.flight > q.length * 0.68f;
        float hang = q.flying ? reaching ? -9 : 7 : 0, step = q.flying ? reaching ? 14 : -18 : 0, stiff = q_high;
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

    float around = 0.46f, k = QUAIL_SCALE / QUAIL_PIXEL;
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
                if (cx + n >= 0 && cx + n < QUAIL_LW && y >= 0 && y < QUAIL_LH && q_id[y][cx + n])
                    q_id[y][cx + n] = Q_INK;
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
        q.clock = now, q.blink = now + 1700, q.fidget = now + 4000;
        if (move == QUAIL_FLY_IN) {
            q.y = -16;                      /* straight down from above the screen */
            q.spread.at = 1;
        }
        q_face(0.42f);
        q.heading.at = q.heading.to, q.twist.at = q.twist.to;
    }
    q.move = move, q.begun = now;
    q.staring = false;
    q.square.to = 0;
    q.smile = move == QUAIL_GLAD;
    q.size.to = move == QUAIL_SURPRISED ? 1.5f : 1;
    q.pitch.to = 0;
    q.tall.to = 1;
    q.fidget = now + 4000;
    way = x > q.x ? 1 : -1;
    switch (move) {
    case QUAIL_FLY_IN: case QUAIL_FLY: case QUAIL_FLY_OUT: {
        float far = sqrtf((x - q.x) * (x - q.x) + (y - q.y) * (y - q.y));
        q.from_x = q.x, q.from_y = q.y, q.to_x = x, q.to_y = y;
        q.from_vx = q.vx, q.from_vy = q.vy;
        q.length = move == QUAIL_FLY_IN ? 0.65f : 0.55f + far / 1500;
        q.flight = 0;
        q.flying = true;
        q_face(fabsf(x - q.x) < 40 ? 0.15f : way * 0.3f);       /* both wings show */
        q_feel(F_REST);
        q.pitch.to = 0.14f;
        break;
    }
    case QUAIL_LOOK:
        q_face(way * 0.8f);
        q_feel(F_REST);
        q.pitch.to = fminf(0.16f, fmaxf(-0.1f, (y - (q.y - 60)) * 0.0012f));
        break;
    case QUAIL_POINT:
        /* It leans over and the feather itself stretches out at the thing. */
        q_face(way * 0.92f);
        q_feel(F_FLAT);
        q.pitch.to = 0.17f;
        break;
    case QUAIL_GLAD:
        /* A little bob where it sits: on a perch its wings stay shut. */
        q_face(q.heading.to < 0 ? -0.3f : 0.3f);
        q_feel(F_SPRING);
        q.tall.speed -= 1.6f;
        break;
    case QUAIL_SURPRISED:
        q_face(q.heading.to < 0 ? -0.25f : 0.25f);
        q_feel(F_BANG);
        break;
    default:
        q_face(q.heading.to < 0 ? -0.35f : 0.35f);
        q_feel(F_REST);
    }
    /* Stopped in the air by something that goes nowhere: it stays where it is. */
    if (move != QUAIL_FLY_IN && move != QUAIL_FLY && move != QUAIL_FLY_OUT) {
        q.flying = false;
        q.vx = q.vy = 0;
    }
}

/* When it has done what it was asked, it looks straight out and holds it.
 * Its body and eyes stay still then. Only the tuft still moves. */
static int64_t q_stare_from(void)
{
    return q.begun + (q.move == QUAIL_POINT || q.move == QUAIL_SURPRISED ? 1700 : q.move == QUAIL_IDLE ? 350 : 1000);
}

static void q_stare(void)
{
    q.staring = true;
    q.smile = false;
    q.heading.to = 0;       /* dead ahead: both eyes alike, the beak in the middle */
    q.twist.to = 0;
    q.pitch.to = 0;
    q.tall.to = 1;
    q.size.to = 1;
    q.square.to = 1;        /* the curl turns to the side, where it is seen */
    q_feel(F_REST);
}

/* One step of 1/120 second. */
static void q_step(void)
{
    const float dt = 1 / 120.0f;
    q.up = 0;
    q.sway.to = 0;
    q.glide.to = 0;
    if (q.flying) {
        q.flight += dt;
        float t = q.flight / q.length;
        if (t >= 1) {
            /* Its feet are on the perch: the wings are already shut, and it settles. */
            q.x = q.to_x, q.y = q.to_y;
            q.spread.at = q.spread.speed = q.glide.at = q.glide.speed = 0;
            q.tall.speed -= 2.4f;
            quail_do(QUAIL_IDLE, 0, 0, q.clock);
        } else {
            /* A soft curve from the speed it had. Near the end it is a little above the
             * perch and drops onto it, so that the last beat is seen to be in the air. */
            float t2 = t * t, t3 = t2 * t, dip = q.from_y < 0 ? 0 : 34 * sinf(t * QUAIL_PI) * sinf(t * QUAIL_PI);
            float lift = t > 0.55f ? 22 * sinf((t - 0.55f) / 0.45f * QUAIL_PI) : 0;
            float from = 2 * t3 - 3 * t2 + 1, going = (t3 - 2 * t2 + t) * q.length, to = 3 * t2 - 2 * t3;
            float x = from * q.from_x + going * q.from_vx + to * q.to_x;
            float y = from * q.from_y + going * q.from_vy + to * q.to_y + dip - lift;
            q.vx = (x - q.x) / dt, q.vy = (y - q.y) / dt;
            q.x = x, q.y = y;
            q.sway.to = fminf(22, fmaxf(-22, q.vx * -0.035f));
            /* Quail leave with a burst of very fast beats, glide on bowed wings, then
             * rear up to brake with the legs reaching out. Their 20 beats a second
             * would only flicker here, so: eight, slowing as it brakes. */
            float brake = t > 0.66f ? (t - 0.66f) / 0.34f : 0;
            float out = fminf(1, q.flight / 0.07f) * (t > 0.84f ? (1 - t) / 0.16f : 1);
            q.spread.at = out, q.spread.speed = 0;
            q.glide.to = t > 0.42f && t < 0.64f;
            q.swing = 1 - 0.6f * brake;
            q.beat += dt * 2 * QUAIL_PI * (8 - 5 * brake);
            q.up = 3 * sinf(q.beat + 1.9f) * out * (1 - q.glide.at);
            if (brake > 0)
                q.pitch.to = -0.3f * fminf(1, brake * 2);
        }
    }
    q_pull(&q.glide, 500, 42);
    q.tall.to = 1;
    int64_t since = q.clock - q.begun;
    if (q.move == QUAIL_POINT && since > 420 && !q.staring) {
        /* Three small pecks towards it, then it holds still. */
        float t = (since - 420) / 1000.0f;
        q.pitch.to = 0.17f + (t < 1.05f ? 0.11f * fmaxf(0, sinf(t * 2 * QUAIL_PI / 0.35f)) : 0);
    }
    float open = q.move == QUAIL_SURPRISED && since < 1500 ? 0.9f : q.beak / 100.0f;
    q.open.to = open;
    q_pull(&q.heading, 150, 19), q_pull(&q.twist, 70, 11), q_pull(&q.pitch, 260, 24);
    q_pull(&q.tall, 620, 27), q_pull(&q.size, 420, 34), q_pull(&q.sway, 170, 9);
    q_pull(&q.open, 1500, 70);
    q_pull(&q.square, 150, 19);
    if (!q.flying)
        q_pull(&q.spread, 600, 49);         /* stopped in the air: they shut */
    q.sway.speed -= q.heading.speed * 0.5f;
    for (int i = 0; i < 6; i++)
        for (int n = 0; n < 3; n++)
            q_pull(&q.feather[i][n], 210 - i * 14, 15);
}

static bool q_calm(void)
{
    bool busy = q.flying || q_busy(&q.spread, 0.04f) || (q.move == QUAIL_POINT && q.clock - q.begun < 1700) || (q.move == QUAIL_SURPRISED && q.clock - q.begun < 1700) ||
        q_busy(&q.heading, 0.01f) || q_busy(&q.twist, 0.01f) || q_busy(&q.pitch, 0.005f) || q_busy(&q.tall, 0.004f) ||
        q_busy(&q.size, 0.01f) || q_busy(&q.sway, 0.4f) || q_busy(&q.open, 0.03f) || q_busy(&q.square, 0.01f);
    for (int i = 0; i < 6; i++)
        busy = busy || q_busy(&q.feather[i][0], 0.4f) || q_busy(&q.feather[i][1], 0.4f);
    return !busy;
}

/* The rest of a flight at once: the person pressed A and he is there. */
__attribute__((unused)) static void quail_arrive(int64_t now)
{
    if (!q.flying)
        return;
    while (q.flying) {
        q.clock += 8;
        q_step();
    }
    int64_t ahead = q.clock - now;
    q.clock -= ahead, q.begun -= ahead, q.blink -= ahead, q.fidget -= ahead;
}

/* As he is the moment he has landed there, having flown in: for a screen that takes over from
 * one that flew him in (welcome.c --landed). The flight's own steps, run without drawing, so
 * that his turn, tuft and settling go on from where they were. */
__attribute__((unused)) static void quail_landed(int x, int y, int64_t now)
{
    quail_do(QUAIL_FLY_IN, x, y, now);
    quail_arrive(now);
}

static int quail_draw(int64_t now)
{
    uint32_t *canvas = kit_canvas();
    if (!q.here)
        return -1;
    if (now - q.clock > 250)
        q.clock = now - 8;      /* it was still, or the lid was shut */
    if (!q.flying && !q.staring && now >= q_stare_from())
        q_stare();
    /* Sitting still it is still alive: now and then a tilt of the head, or a ruffle.
     * While it stares, only the tuft. */
    if (!q.flying && now >= q.fidget) {
        if (q.staring)
            q.sway.speed += q.fidgets++ & 1 ? -80 : 80;
        else if (q.fidgets++ & 1)
            q.sway.speed += 80, q.tall.speed -= 0.5f;
        else
            q.twist.speed += 5, q.pitch.speed += 0.9f;
        q.fidget = now + 3600 + (now * 7919 & 1023);
    }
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
    int64_t next = q.fidget < q.blink ? q.fidget : q.blink;
    if (!q.flying && !q.staring && q_stare_from() < next)
        next = q_stare_from();
    if (!q_calm() || now >= next)
        return 16;
    return (int)(next - now);
}
#endif
