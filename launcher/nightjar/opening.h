/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Looking down through a field of glass towers. The grid is still idle at
 * this point. Use a quarter of its buffer for a soft, distant picture. */
#define NJ_SKY_W (NW / 2)
#define NJ_SKY_H (NH / 2)

static void nj_plane(const struct nj_point *p, u32 tone) {
    int top = NJ_SKY_H, bottom = 0;
    for (int i = 0; i < 4; i++) {
        int y = (p[i].y + 7) >> 4;
        if (y < top) top = y;
        if (y > bottom) bottom = y;
    }
    if (top < 0) top = 0;
    if (bottom > NJ_SKY_H) bottom = NJ_SKY_H;
    int depth = bottom - top;
    for (int y = top; y < bottom; y++) {
        int line = y * 16 + 8, left = NJ_SKY_W, right = 0;
        for (int i = 0; i < 4; i++) {
            struct nj_point a = p[i], b = p[(i + 1) & 3];
            if ((a.y > line) == (b.y > line)) continue;
            int x = (int)((a.x + (long)(b.x - a.x) * (line - a.y) / (b.y - a.y) + 7) >> 4);
            if (x < left) left = x;
            if (x > right) right = x;
        }
        if (left < 0) left = 0;
        if (right > NJ_SKY_W) right = NJ_SKY_W;
        u32 *to = nj_still + y * NJ_SKY_W;
        u32 shade = nj_mix(tone, 0x080e3cU, (u32)(y - top) * 81U / (u32)depth);
        for (int x = left; x < right; x++) to[x] = shade;
    }
}

struct nj_camera {
    float distance, focal, bank, level, down, ahead, rise, drift;
};

static struct nj_point nj_project(const struct nj_camera *c, float x, float z, float height) {
    float depth = c->distance - c->ahead * z - c->down * height;
    float zoom = c->focal / (depth < 36 ? 36 : depth);
    float y = c->down * z - c->ahead * height;
    return (struct nj_point){
        16 * 170 + (int)((x * c->level - y * c->bank) * zoom),
        16 * 117 + (int)((x * c->bank + y * c->level) * zoom)};
}

static void nj_tower(const struct nj_camera *c, int col, int row) {
    u32 seed = (u32)(row * 1459 + col * 73 + 63481) * 2654435761U;
    seed ^= seed >> 15;
    float x = (float)(col * 58) + c->drift, z = (float)(row * 58 + 4);
    float height = (float)(8 + (seed >> 27));
    if ((seed & 15U) < 3U) height += 78;
    height *= c->rise;
    struct nj_point mid = nj_project(c, x, z, height * .54f);
    int dx = (mid.x >> 4) - 150, dy = (mid.y >> 4) - 128;
    if (dx < -320 || dx > 320 || dy < -320 || dy > 320) return;
    int light = 198 - (dx * dx + dy * dy * 2) / 155;
    if (light < 20) light = 20;
    light = light * (int)(135 + (seed >> 18 & 119U)) >> 8;
    int right = x >= 0 ? -23 : 23;
    int back = z >= c->distance * c->ahead ? -23 : 23;
    struct nj_point cap[4], foot[3];
    for (int i = 0; i < 4; i++) {
        float u = x + (float)((i == 1 || i == 2) ? right : -right);
        float v = z + (float)((i < 2) ? back : -back);
        cap[i] = nj_project(c, u, v, height);
        if (i < 3) foot[i] = nj_project(c, u, v, 0);
    }
    struct nj_point front[] = {cap[0], cap[1], foot[1], foot[0]};
    struct nj_point side[] = {cap[1], cap[2], foot[2], foot[1]};
    nj_plane(front, nj_mix(0x070d2bU, 0x464889U, (u32)light));
    nj_plane(side, nj_mix(0x060924U, 0x24295dU, (u32)light));
    nj_plane(cap, nj_mix(0x0c1032U, 0x9692cbU, (u32)light));
}

/* Four different paths continue off the edges. The near lights leave
 * narrow trails and a diffuse glow, like the lights that stay on Home. */
static void nj_comets(u32 since, u32 share) {
    static const u32 hue[] = {0x3563ffU, 0x2ceda2U, 0xff2844U, 0x4c8bffU};
    for (u32 i = 0; i < 4; i++) {
        u32 start = 394U + i * 263U + since * (4U + i) / 14U;
        for (int j = 42; j >= 0; j--) {
            u32 a = start - (u32)j;
            int x = 323 + ((nj_cos(a) * 324 + nj_sin(a * 2U) * 58) >> 14);
            int y = 244 + ((nj_sin(a + i * 41U) * 211 + nj_cos(a * 3U) * 34) >> 14);
            if (x < -50 || x > NW + 50 || y >= 415 || y <= 45) continue;
            /* Fade before a streak can cross the clock or the controls. */
            int edge = y < 230 ? y - 45 : 415 - y;
            u32 light = edge >= 40 ? share : share * (u32)edge / 40U;
            if (j) {
                u32 power = light * (u32)(43 - j) / 60U;
                nj_light(x, y, 4, hue[i], power);
                if (!(j & 3)) nj_light(x, y, 13, hue[i], power / 4U);
            } else {
                nj_light(x, y, 39, hue[i], light / 4U);
                nj_light(x, y, 17, hue[i], light / 2U);
                nj_light(x, y, 8, hue[i], light);
                nj_light(x, y, 4, 0xffffffU, light);
            }
        }
    }
}

static inline u32 nj_mean(u32 a, u32 b) {
    return (a & b) + (((a ^ b) & 0xfefefeU) >> 1);
}

static void nj_towers(u32 since) {
    u32 share = since < 150U ? since * 256U / 150U :
                since + 600U > NJ_OPENING_MS ? (NJ_OPENING_MS - since) * 256U / 600U : 256U;
    if (!share) return;
    float t = (float)since / (NJ_OPENING_MS + 1U);
    u32 bank = (u32)-36 + (u32)(t * 62), lean = 12U + (u32)(t * t * 72);
    struct nj_camera c = {666 - 295 * t * t, 16 * (266 + 80 * t), ns_sin(bank), ns_cos(bank),
                          ns_cos(lean), ns_sin(lean), .55f + t, 14 - 25 * t};
    for (int i = 0; i < NJ_SKY_W * NJ_SKY_H; i++) nj_still[i] = 0x050821U;
    /* Paint the most distant rows first on either side of the camera.
     * Within a row, work in from both ends. */
    int near = (int)(c.distance * c.ahead / 58.0f);
    for (int i = -8; i <= 8; i++) {
        int row = i < near ? i : 8 - (i - near);
        for (int j = 20; j >= 0; j--) nj_tower(&c, (j & 1) ? -(j + 1) / 2 : j / 2, row);
    }
    /* A soft focus for the distance. Keep the menu and the streaks sharp. */
    u32 *soft = nj_still + NJ_SKY_W * NJ_SKY_H;
    for (int y = 0; y < NJ_SKY_H; y++) {
        const u32 *line = nj_still + y * NJ_SKY_W;
        int before = y ? -NJ_SKY_W : 0, after = y + 1 < NJ_SKY_H ? NJ_SKY_W : 0;
        for (int x = 0; x < NJ_SKY_W; x++) {
            u32 sides = nj_mean(line[x ? x - 1 : x], line[x + 1 == NJ_SKY_W ? x : x + 1]);
            u32 above = nj_mean(line[x + before], line[x + after]);
            soft[y * NJ_SKY_W + x] = nj_mean(nj_mean(sides, above), line[x]);
        }
    }
    for (int y = 0; y < NJ_SKY_H; y++) {
        const u32 *top = soft + y * NJ_SKY_W;
        const u32 *bottom = y + 1 < NJ_SKY_H ? top + NJ_SKY_W : top;
        u32 *out = nj_back + y * 2 * NW;
        for (int x = 0; x < NJ_SKY_W; x++) {
            int right = x + 1 < NJ_SKY_W ? x + 1 : x;
            u32 a = top[x], b = nj_mean(a, top[right]), d = nj_mean(bottom[x], bottom[right]);
            out[2 * x] = nj_mix(0x030408U, a, share);
            out[2 * x + 1] = nj_mix(0x030408U, b, share);
            out[2 * x + NW] = nj_mix(0x030408U, nj_mean(a, bottom[x]), share);
            out[2 * x + NW + 1] = nj_mix(0x030408U, nj_mean(b, d), share);
        }
    }
    nj_comets(since, share);
    nj_light(252, 232, 188, 0x0b0e35U, share * 2U / 3U);
    nj_light(474, 230, 245, 0x020517U, share * 7U / 8U);
}
