/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A dial of twelve prisms. The two caps are projected separately. The near
 * edges catch light from the center, with an extra reflection on one side. */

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

static void nj_rod(u32 a, u32 bank, int chosen) {
    struct nj_point cap[2][4], center[2];
    int c = nj_cos(a), s = nj_sin(a);
    int depth = nj_sin(a + bank);
    int glint = nj_cos(a + bank * 2U);
    int radius = chosen ? 16 : 14;
    for (int end = 0; end < 2; end++) {
        int r = end ? 91 : 71;
        int z = (end ? 61 : -88) + (depth * 55 >> 14);
        int x = c * r >> 10;
        int y = (s * r >> 10) - (depth * 12 >> 10);
        int scale = 226 * 302 / (302 - z);
        center[end].x = 157 * 16 + (x * scale >> 8);
        center[end].y = 229 * 16 + (y * scale >> 8);
        for (u32 i = 0; i < 4; i++) {
            u32 v = a + 128U + i * 256U + (u32)(glint * 34 >> 14);
            int dx = nj_cos(v) * radius * 23 >> 14, dy = nj_sin(v) * radius * 23 >> 14;
            int k = 226 * 302 / (302 - z - (dy >> 5));
            cap[end][i].x = 157 * 16 + ((x + dx) * k >> 8);
            cap[end][i].y = 229 * 16 + ((y + dy) * k >> 8);
        }
    }
    int sx = center[0].x >> 4, sy = center[0].y >> 4;
    int ex = center[1].x >> 4, ey = center[1].y >> 4;
    u32 shine = (u32)(124 + (glint * 86 >> 14));
    u32 light = chosen ? 0x35dfffU : 0x9bcaffU;
    nj_light(sx, sy, 29, 0x689eefU, chosen ? 175U : 91U);
    nj_light(sx, sy, 15, 0xe4f5ffU, chosen ? 245U : shine);
    nj_shape(cap[0], 4, light, chosen ? 182U : 64U);
    for (int i = 0; i < 4; i++) {
        int j = (i + 1) & 3;
        struct nj_point side[4] = {cap[1][i], cap[0][i], cap[0][j], cap[1][j]};
        u32 tone = i == 2 ? 0xb3ccedU : i == 1 ? 0x749beaU : i == 0 ? 0x112951U : 0x081433U;
        if (chosen) tone = nj_mix(tone, i < 2 ? 0x1c60dfU : 0x41d9fcU, 160U);
        nj_shape(side, 4, tone, chosen ? 139U : 77U);
        nj_bevel(side, light, chosen ? 146U : 71U, 16);
    }
    nj_shape(cap[1], 4, chosen ? 0x176ddcU : 0x222445U, chosen ? 182U : 121U);
    for (int i = 0; i < 4; i++) {
        struct nj_point face[4];
        for (int j = 0; j < 4; j++) face[j] = cap[1][(i + j) & 3];
        u32 edge = i == 2 ? 0xffffffU : light;
        nj_bevel(face, edge, i == 2 ? shine : 61U, i == 2 ? 28 : 9);
    }
    nj_light(ex, ey, chosen ? 42 : 30, light, chosen ? 99U : shine / 5U);
}

static void nj_rods(u32 t, u32 lit) {
    u32 bank = t / 46U + 64U, spin = t / 32U;
    nj_light(157, 229, 175, 0x060617U, 210U);
    /* Visit the far half first, alternating either side of the dial. */
    u32 rear = ((768U - spin - bank + 43U) & 1023U) * 12U / 1024U;
    for (u32 k = 0; k < 12; k++) {
        u32 i = (rear + (k & 1U ? (k + 1U) / 2U : 12U - k / 2U)) % 12U;
        nj_rod(spin + i * 1024U / 12U, bank, i == lit % 12U);
    }
}
