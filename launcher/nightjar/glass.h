/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Twelve blurred hour marks behind five independently turning glass cubes. */

static void nj_wedge(int x, int y, int dx, int dy, u32 color) {
    for (int i = 0; i < 2; i++) {
        int r = i ? 7 : 9;
        struct nj_point triangle[3] = {
            {(x + dx * r) * 16, (y + dy * r) * 16},
            {(x - dx * 4 + dy * r) * 16, (y - dy * 4 - dx * r) * 16},
            {(x - dx * 4 - dy * r) * 16, (y - dy * 4 + dx * r) * 16},
        };
        nj_shape(triangle, 3, i ? color : 0x080716U, 236U);
    }
}

static struct nj_point nj_between(struct nj_point a, struct nj_point b, int share) {
    struct nj_point c = {a.x + (b.x - a.x) * share / 256, a.y + (b.y - a.y) * share / 256};
    return c;
}

static void nj_bevel(const struct nj_point *face, u32 color, u32 opacity, int width) {
    struct nj_point edge[4] = {face[0], face[1], nj_between(face[1], face[2], width),
                                nj_between(face[0], face[3], width)};
    nj_shape(edge, 4, color, opacity);
}

/* In the distance, a backlit strip of glass. Work along the longer axis
 * in screen space. Soften the ends as well as both long edges. */
static void nj_hour(int cx, int cy, u32 angle, int chosen) {
    int dx = nj_cos(angle), dy = nj_sin(angle);
    int vertical = dy * dy > dx * dx;
    int major = vertical ? dy : dx, minor = vertical ? dx : dy;
    u32 tone[129], strength[129];
    for (int j = -64; j <= 64; j++) {
        int a = j < 0 ? -j : j;
        u32 rim = (u32)(a > 29 ? 64 - a : a) * 7U;
        tone[j + 64] = chosen ? nj_mix(0x91d6ffU, 0xe4faffU, rim)
                              : nj_mix(0x15316cU, j < 0 ? 0x629ae1U : 0x4270bfU, rim);
        strength[j + 64] = (a < 29 ? 35U : 64U - (u32)a) * (chosen ? 7U : 4U);
    }
    u32 glow = (u32)(184 + (nj_sin(angle * 7U + 53U) * 60 >> 14));
    int extent = (major < 0 ? -major : major) * 222 >> 14;
    for (int i = 44; i <= extent + 16; i++) {
        int along = major < 0 ? -i : i;
        int middle = along * minor / major;
        for (int other = middle - 23; other <= middle + 23; other++) {
            int side = (other * major - along * minor) >> 12;
            if (side < -64 || side > 64) continue;
            int r = (along * major + other * minor) >> 12;
            if (r < 300 || r > 888) continue;
            u32 cap = (u32)(r < 364 ? r - 300 : r > 824 ? 888 - r : 64);
            int x = cx + (vertical ? other : along), y = cy + (vertical ? along : other);
            u32 power = strength[side + 64] * cap >> 6;
            if (!chosen) power = power * (glow + (u32)(888 - r) / 6U) >> 8;
            nj_dot(x, y, tone[side + 64], power);
        }
    }
}

static void nj_dial(struct nj_date clock) {
    int cx = 284, cy = 224;
    nj_light(cx, cy, 248, 0x080415U, 234U);
    nj_light(cx, cy, 185, 0x060618U, 211U);
    for (u32 i = 0; i < 12; i++)
        nj_hour(cx, cy, 768U + (i * 1024U + 6U) / 12U, clock.month && i == clock.hour % 12U);
    for (u32 i = 0; i < 12; i++) {
        u32 a = 768U + (i * 1024U + 6U) / 12U;
        u32 s = (u32)(46 + (nj_sin(a * 7U + 53U) * 38 >> 14));
        nj_light(cx + (nj_cos(a) * 92 >> 14), cy + (nj_sin(a) * 92 >> 14), 21,
                 0x88cfffU, s);
    }
    nj_light(496, cy, 212, 0x251938U, 230U);
    nj_light(cx, 432, 152, 0x261d3cU, 170U);
    nj_light(cx, cy, 38, 0x4159a8U, 142U);
    nj_light(cx, cy, 21, 0x7ad0ffU, 225U);
    nj_light(cx, cy, 13, 0xeaffffU, 255U);
    nj_light(cx, cy, 7, 0xffffffU, 256U);
}

static void nj_cube(u32 t, u32 i, int chosen) {
    static const u8 corners[6][4] = {
        {0, 2, 6, 4}, {1, 5, 7, 3}, {0, 4, 5, 1},
        {2, 3, 7, 6}, {0, 1, 3, 2}, {4, 6, 7, 5},
    };
    u32 a = t / 56U + i * 1024U / 5U;
    u32 rx = i * 105U + t / 32U, ry = i * 47U - t / 23U;
    u32 rz = (u32)(nj_sin(a + t / 40U) * 42 >> 14);
    float cx = 143.f + 76.f * ns_cos(a);
    float cy = 224.f + 111.f * ns_sin(a);
    float size = (chosen ? 30.f : 27.f) + 2.f * ns_sin(a + t / 14U);
    struct nj_point p[8];
    for (int k = 0; k < 8; k++) {
        float x = k & 1 ? 1.f : -1.f, y = k & 2 ? 1.f : -1.f, z = k & 4 ? 1.f : -1.f;
        ns_rotate(&x, &y, &z, rx, ry, rz);
        float s = size / (1.f - z * .065f);
        p[k] = (struct nj_point){(int)((cx + x * s) * 16), (int)((cy + y * s) * 16)};
    }
    if (chosen) nj_light((int)cx, (int)cy, 51, 0x0470f9U, 74U);
    /* Draw the three faces behind the glass first. The reflection depends
     * on the direction each face points in, independent of its orbit. */
    for (int front = 0; front < 2; front++) {
        for (int k = 0; k < 6; k++) {
            float n = k & 1 ? 1.f : -1.f;
            float x = k < 2 ? n : 0.f, y = k / 2 == 1 ? n : 0.f, z = k > 3 ? n : 0.f;
            ns_rotate(&x, &y, &z, rx, ry, rz);
            if ((z > .065f) != front) continue;
            struct nj_point face[4];
            for (int j = 0; j < 4; j++) face[j] = p[corners[k][j]];
            float dot = x * .58f - y * .70f + z * .40f;
            u32 glow = (u32)(127.f * (1.f + dot));
            u32 rim = (u32)(222.f * (1.f - z * z));
            u32 light = chosen ? 0x50eeffU : 0xc8c0edU;
            u32 body = chosen ? nj_mix(0x00043fU, 0x006dffU, glow)
                              : nj_mix(0x080616U, 0x8888b6U, glow * glow >> 8);
            nj_shape(face, 4, body, chosen ? 122U : front ? 100U : 77U);
            nj_shape(face, 4, light, rim * glow >> (front ? 9 : 10));
            nj_bevel(face, light, 18U + (glow >> 2), 13);
            if (front) {
                u32 reflection = (u32)(128 + (nj_sin(t / 7U + i * 83U + (u32)k * 457U) * 123 >> 14));
                struct nj_point edge2[] = {face[3], face[0], face[1], face[2]};
                nj_bevel(edge2, chosen ? 0x0bdbffU : 0xe5e4ffU, 12U + (reflection * rim >> 9), 20);
                nj_bevel(edge2, 0xfcffffU, 14U + (reflection * glow >> 9), 5);
            }
            if (chosen && front) {
                struct nj_point edge[] = {face[1], face[2], face[3], face[0]};
                nj_bevel(edge, 0x008affU, 103U + (glow >> 2), 36);
                nj_bevel(edge, 0x1cffffU, 49U + (glow * glow * 3U >> 10), 13);
            }
            if (front) {
                u32 spec = glow * glow >> 8;
                spec = spec * spec >> 8;
                nj_bevel(face, 0xf9ffffU, 14U + spec * 241U / 256U, 6 + (int)(spec >> 4));
                if (spec > 80U) {
                    struct nj_point flash[] = {face[0], nj_between(face[0], face[1], 42),
                                               nj_between(face[0], face[3], 44)};
                    nj_shape(flash, 3, 0xffffffU, spec);
                }
            }
        }
    }
}

static void nj_cubes(u32 t, u32 lit) {
    for (u32 i = 0U; i < 5U; i++)
        if (i != lit % 5U) nj_cube(t, i, 0);
    nj_cube(t, lit % 5U, 1);
}
