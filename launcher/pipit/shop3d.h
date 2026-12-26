/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The shop, in metres: a mid-size game shop of 9 by 12 with a 3.1 ceiling.
 * The door is in the wall at z 0 and the player comes in looking up +z; x runs
 * from -4.5 (left) to 4.5. Everything is made here from numbers: no picture
 * files. Covers are stand-ins until the card's own box art goes on them. */

#define SH_QUADS 10000
#define SH_TALL 3.1f

static struct px_quad sh_quad[SH_QUADS];
static u32 sh_quads;
/* What a face stands for: 0 always drawn, 1 only from near by, 2 the same
 * things as one flat strip, only from further off. */
static u8 sh_range[SH_QUADS];
static u8 sh_ranging;
static float sh_range_x[SH_QUADS], sh_range_z[SH_QUADS];
static float sh_from_x, sh_from_z;
#define SH_FAR 4.2f

/* ---- textures ---- */

#define SH_TEXELS (1U << 19)
static u32 sh_texels[SH_TEXELS];
static u32 sh_used;

static struct px_tex sh_new(u32 w, u32 h) {
    struct px_tex t = {sh_texels + sh_used, (u16)w, (u16)h};
    if (sh_used + w * h > SH_TEXELS) t.px = sh_texels;
    else sh_used += w * h;
    return t;
}
static u32 sh_noise(u32 x, u32 y) {
    u32 n = x * 374761393U + y * 668265263U;
    n = (n ^ (n >> 13)) * 1274126177U;
    return n >> 24;
}
static u32 sh_shade(u32 tone, int by) {
    int r = (int)(tone >> 16 & 255U) + by, g = (int)(tone >> 8 & 255U) + by, b = (int)(tone & 255U) + by;
    r = r < 0 ? 0 : r > 255 ? 255 : r;
    g = g < 0 ? 0 : g > 255 ? 255 : g;
    b = b < 0 ? 0 : b > 255 ? 255 : b;
    return (u32)(r << 16 | g << 8 | b);
}
static void sh_fill(const struct px_tex *t, int x, int y, int w, int h, u32 tone) {
    for (int j = y; j < y + h; j++)
        for (int i = x; i < x + w; i++)
            if (i >= 0 && j >= 0 && i < t->w && j < t->h) t->px[j * t->w + i] = tone;
}
static struct px_tex sh_grain(u32 w, u32 h, u32 tone, int strength) {
    struct px_tex t = sh_new(w, h);
    for (u32 y = 0U; y < h; y++)
        for (u32 x = 0U; x < w; x++)
            t.px[y * w + x] = sh_shade(tone, ((int)sh_noise(x, y) - 128) * strength / 128);
    return t;
}
static u32 sh_length(const char *s) { u32 n = 0U; while (s[n]) n++; return n; }
/* A sign: words in the middle of a board. */
static struct px_tex sh_sign(u32 w, u32 h, const char *text, u32 ground, u32 ink, int size) {
    struct px_tex t = sh_new(w, h);
    sh_fill(&t, 0, 0, (int)w, (int)h, ground);
    sh_fill(&t, 1, 1, (int)w - 2, 1, ink);
    sh_fill(&t, 1, (int)h - 2, (int)w - 2, 1, ink);
    px_write(t.px, (int)w, (int)h, ((int)w - (int)sh_length(text) * 6 * size + size) / 2,
             ((int)h - 7 * size) / 2, text, ink, size);
    return t;
}

static struct px_tex sh_white, sh_carpet, sh_wall, sh_slat, sh_ceiling, sh_lamp, sh_board, sh_wood,
    sh_dark, sh_metal, sh_door, sh_night, sh_screen, sh_crt, sh_poster[3], sh_brand, sh_cover[24], sh_spines[4];

/* A case seen from the front, 32 by 64: the system's band, then a made-up
 * scene and a title. */
static struct px_tex sh_make_cover(u32 i) {
    static const u32 sky[8] = {0x1c3f8a, 0x8a1c2c, 0x14604a, 0x4a1c6e, 0xc06014, 0x101828, 0x2a78a8, 0x6a5418};
    static const u32 ink[8] = {0xf0d040, 0xf0f0f0, 0x60e0a0, 0xff80c0, 0x302018, 0x40d0f0, 0xf8f0d0, 0xe85030};
    struct px_tex t = sh_new(32, 64);
    u32 a = sky[i % 8U], b = ink[(i * 3U + i / 8U) % 8U], kind = (i + i / 8U) % 4U;
    for (int y = 0; y < 64; y++) sh_fill(&t, 0, y, 32, 1, sh_shade(a, 50 - y * 3 / 2));
    for (int x = 0; x < 32; x++) {
        int ridge = 34 + (x < 14 ? 14 - x : x - 14) + (int)(sh_noise((u32)x / 3U + i * 11U, 9) % 6U);
        int hill = 50 + (int)(sh_noise((u32)x / 5U + i * 17U, 4) % 7U);
        if (kind == 0U) sh_fill(&t, x, ridge - 6, 1, 64, sh_shade(a, -30));
        if (kind == 1U) /* towers */
            sh_fill(&t, x, 24 + (int)(sh_noise((u32)x / 4U + i, 6) % 20U), 1, 64, sh_shade(a, x % 4 == 0 ? -20 : -55));
        if (kind == 2U) sh_fill(&t, x, 46 - x / 2, 1, 5, b), sh_fill(&t, x, 54 - x / 2, 1, 3, sh_shade(b, -60));
        sh_fill(&t, x, hill, 1, 64 - hill, sh_shade(a, -65));
    }
    if (kind == 3U) /* a planet and stars */
        for (int y = -10; y <= 10; y++)
            for (int x = -14; x <= 14; x++) {
                if (x * x + y * y <= 81) sh_fill(&t, 16 + x, 34 + y, 1, 1, sh_shade(b, -x * 6 - y * 4));
                else if (x * x + 9 * y * y <= 196) sh_fill(&t, 16 + x, 34 + y, 1, 1, 0xd0c8b0);
            }
    for (u32 k = 0U; k < 12U; k++)
        sh_fill(&t, (int)(sh_noise(i, k) % 30U), 20 + (int)(sh_noise(i, k + 20U) % 20U), 1, 1, 0xf0f0f0);
    sh_fill(&t, 0, 0, 32, 7, 0xb8bcc4);
    sh_fill(&t, 2, 2, 14, 3, sh_shade(a, -20));
    sh_fill(&t, 3, 10, 26, 7, b);
    for (int x = 5; x < 27; x += 3) sh_fill(&t, x, 12, 2, 3, sh_shade(a, -40));
    sh_fill(&t, 7, 19, 18, 2, 0xf4f4f4);
    sh_fill(&t, 0, 0, 1, 64, 0x20222a);
    sh_fill(&t, 31, 0, 1, 64, 0x20222a);
    return t;
}

static void sh_textures(void) {
    sh_white = sh_grain(8, 8, 0xffffff, 0);
    sh_carpet = sh_grain(32, 32, 0x2c2f44, 14);
    for (u32 i = 0U; i < 40U; i++) sh_carpet.px[sh_noise(i, 1) % 32U * 32U + sh_noise(i, 2) % 32U] = i & 1U ? 0x6a4a58 : 0x3f6068;
    sh_wall = sh_grain(32, 32, 0x8c8a86, 7);
    sh_slat = sh_grain(32, 32, 0x6c6e76, 6);
    for (int y = 0; y < 32; y += 8) sh_fill(&sh_slat, 0, y, 32, 1, 0x34363c), sh_fill(&sh_slat, 0, y + 1, 32, 1, 0x9a9ca4);
    sh_ceiling = sh_grain(32, 32, 0x84847c, 10);
    sh_fill(&sh_ceiling, 0, 0, 32, 1, 0x50504a);
    sh_fill(&sh_ceiling, 0, 0, 1, 32, 0x50504a);
    sh_lamp = sh_grain(16, 16, 0xf8f8ee, 4);
    sh_fill(&sh_lamp, 0, 0, 16, 1, 0x707068);
    sh_fill(&sh_lamp, 7, 0, 2, 16, 0xc8c8c0);
    sh_board = sh_grain(16, 16, 0xb4b6bc, 5);
    sh_wood = sh_grain(32, 32, 0x7a5230, 9);
    for (int y = 0; y < 32; y += 5) sh_fill(&sh_wood, 0, y, 32, 1, 0x5a3a20);
    sh_dark = sh_grain(16, 16, 0x24252c, 5);
    sh_metal = sh_grain(16, 16, 0x585c66, 7);
    sh_door = sh_grain(16, 16, 0x8890a0, 4);
    sh_night = sh_grain(32, 32, 0x141c38, 3);
    sh_fill(&sh_night, 3, 20, 6, 12, 0x0a0c18), sh_fill(&sh_night, 14, 14, 9, 18, 0x0c0f1c);
    for (u32 i = 0U; i < 18U; i++) sh_fill(&sh_night, 14 + (int)(sh_noise(i, 30) % 8U), 15 + (int)(sh_noise(i, 31) % 15U), 1, 1, 0xf0c860);
    sh_screen = sh_new(64, 48);
    for (int y = 0; y < 48; y++) sh_fill(&sh_screen, 0, y, 64, 1, y < 30 ? sh_shade(0x3060c0, y * 3) : 0x208048);
    sh_fill(&sh_screen, 26, 20, 8, 12, 0xf0a030), sh_fill(&sh_screen, 40, 26, 14, 4, 0x804820), sh_fill(&sh_screen, 8, 8, 12, 4, 0xf8f8f8);
    sh_fill(&sh_screen, 2, 2, 3, 3, 0xf04040), sh_fill(&sh_screen, 7, 2, 3, 3, 0xf04040);
    sh_crt = sh_sign(48, 32, "OPEN", 0x0c2014, 0x50f080, 1);
    static const char *const poster[3][2] = {{"TRADE", "IN"}, {"SAVE", "OFTEN"}, {"MIDNIGHT", "LAUNCH"}};
    static const u32 poster_ground[3] = {0xd8a020, 0x2050a0, 0x901830};
    for (u32 i = 0U; i < 3U; i++) {
        sh_poster[i] = sh_new(56, 80);
        sh_fill(&sh_poster[i], 0, 0, 56, 80, poster_ground[i]);
        sh_fill(&sh_poster[i], 6, 8, 44, 40, sh_shade(poster_ground[i], -50));
        for (int k = 0; k < 18; k++) sh_fill(&sh_poster[i], 28 - k, 14 + k, 2 * k + 1, 1, sh_shade(poster_ground[i], 90 - k * 3));
        px_write(sh_poster[i].px, 56, 80, (56 - (int)sh_length(poster[i][0]) * 6 + 1) / 2, 54, poster[i][0], 0xf8f8f0, 1);
        px_write(sh_poster[i].px, 56, 80, (56 - (int)sh_length(poster[i][1]) * 6 + 1) / 2, 66, poster[i][1], 0xf8f8f0, 1);
    }
    sh_brand = sh_sign(144, 24, "PIPIT GAMES", 0x102838, 0xffd048, 2);
    for (u32 i = 0U; i < 24U; i++) sh_cover[i] = sh_make_cover(i);
    static const u32 spine[4] = {0x9098a8, 0x282c38, 0x1c4890, 0x8c2028};
    for (u32 k = 0U; k < 4U; k++) { /* a run of 32 spines, each two texels */
        sh_spines[k] = sh_new(64, 32);
        for (u32 i = 0U; i < 32U; i++) {
            u32 tone = sh_noise(i, k + 40U) < 170U ? spine[k] : sh_cover[sh_noise(i, k) % 24U].px[20 * 32 + 16];
            sh_fill(&sh_spines[k], (int)i * 2, 0, 2, 32, tone);
            sh_fill(&sh_spines[k], (int)i * 2 + 1, 0, 1, 32, sh_shade(tone, -34));
            sh_fill(&sh_spines[k], (int)i * 2, 4, 1, 3, 0xe8e8e8);
            sh_fill(&sh_spines[k], (int)i * 2, 10 + (int)(sh_noise(i, k + 9U) % 5U), 1, 10, sh_shade(tone, 90));
        }
    }
}

/* ---- light ---- */

struct sh_v { float x, y, z; };

/* What a corner gets: a little from everywhere, and more the nearer a lamp is
 * and the more the face is turned to it. */
static float sh_light(struct sh_v p, struct sh_v n) {
    static const float lamp[][3] = {{-3.0f, 3.0f, 2.2f}, {0.0f, 3.0f, 2.2f}, {3.0f, 3.0f, 2.2f},
                                    {-3.0f, 3.0f, 6.0f}, {0.0f, 3.0f, 6.0f}, {3.0f, 3.0f, 6.0f},
                                    {-3.0f, 3.0f, 9.8f}, {0.0f, 3.0f, 9.8f}, {3.0f, 3.0f, 9.8f}};
    float light = 118.0f;
    for (u32 i = 0U; i < sizeof(lamp) / sizeof(lamp[0]); i++) {
        float dx = lamp[i][0] - p.x, dy = lamp[i][1] - p.y, dz = lamp[i][2] - p.z;
        float far2 = dx * dx + dy * dy + dz * dz, far = __builtin_sqrtf(far2) + 0.001f;
        float toward = (dx * n.x + dy * n.y + dz * n.z) / far;
        if (toward > 0.0f) light += 190.0f * (0.35f + 0.65f * toward) / (1.0f + far2 * 0.55f);
    }
    return light > 330.0f ? 330.0f : light;
}

/* ---- faces ---- */

static struct sh_v sh_at(struct sh_v o, struct sh_v across, struct sh_v up, float a, float b) {
    struct sh_v p = {o.x + across.x * a + up.x * b, o.y + across.y * a + up.y * b, o.z + across.z * a + up.z * b};
    return p;
}

/* A flat face from its bottom left corner, "across" to the right and "up" as
 * its front is seen, cut into pieces of about "piece" metres so that light and
 * texture hold up. reps: how often the texture is laid across and up.
 * glow: not 0 for a face that makes its own light. */
static void sh_face(struct sh_v o, struct sh_v across, struct sh_v up, const struct px_tex *tex,
                    float reps_x, float reps_y, float piece, float glow) {
    float w = __builtin_sqrtf(across.x * across.x + across.y * across.y + across.z * across.z);
    float h = __builtin_sqrtf(up.x * up.x + up.y * up.y + up.z * up.z);
    struct sh_v n = {(up.y * across.z - up.z * across.y) / (w * h), (up.z * across.x - up.x * across.z) / (w * h),
                     (up.x * across.y - up.y * across.x) / (w * h)};
    int nx = px_ceil(w / piece), ny = px_ceil(h / piece);
    if (nx < 1) nx = 1;
    if (ny < 1) ny = 1;
    for (int j = 0; j < ny; j++)
        for (int i = 0; i < nx; i++) {
            if (sh_quads >= SH_QUADS) return;
            struct px_quad *q = &sh_quad[sh_quads++];
            q->tex = tex;
            sh_range[sh_quads - 1U] = sh_ranging;
            sh_range_x[sh_quads - 1U] = sh_from_x, sh_range_z[sh_quads - 1U] = sh_from_z;
            for (u32 k = 0U; k < 4U; k++) {
                float a = (float)(i + (k == 1U || k == 2U)) / (float)nx;
                float b = (float)(j + (k >= 2U)) / (float)ny;
                struct sh_v p = sh_at(o, across, up, a, b);
                q->p[k].x = p.x, q->p[k].y = p.y, q->p[k].z = p.z;
                q->p[k].u = a * reps_x * (float)tex->w;
                q->p[k].v = (1.0f - b) * reps_y * (float)tex->h;
                q->p[k].light = glow != 0.0f ? glow : sh_light(p, n);
                /* keep the far edge inside the texture */
                if (k == 1U || k == 2U) q->p[k].u -= 0.02f;
                if (k < 2U) q->p[k].v -= 0.02f;
            }
        }
}

#define SH_P(x, y, z) ((struct sh_v){(x), (y), (z)})

/* A block from (x0,y0,z0) to (x1,y1,z1): its four sides and its top. */
static void sh_block(float x0, float y0, float z0, float x1, float y1, float z1, const struct px_tex *tex, float piece) {
    float w = x1 - x0, h = y1 - y0, d = z1 - z0;
    sh_face(SH_P(x0, y0, z0), SH_P(w, 0, 0), SH_P(0, h, 0), tex, w, h, piece, 0);
    sh_face(SH_P(x1, y0, z1), SH_P(-w, 0, 0), SH_P(0, h, 0), tex, w, h, piece, 0);
    sh_face(SH_P(x0, y0, z1), SH_P(0, 0, -d), SH_P(0, h, 0), tex, d, h, piece, 0);
    sh_face(SH_P(x1, y0, z0), SH_P(0, 0, d), SH_P(0, h, 0), tex, d, h, piece, 0);
    sh_face(SH_P(x0, y1, z0), SH_P(w, 0, 0), SH_P(0, 0, d), tex, w, d, piece, 0);
}

#define SH_STRIPS 700
static struct px_tex sh_strip[SH_STRIPS];
static u32 sh_strips;

/* A shelving run seen from one side: "o" is its bottom left corner on the
 * floor, "along" runs to the right, "out" points at the person looking. Boards
 * at every step, cases face out, and on the lowest board spines. */
static void sh_shelves(struct sh_v o, struct sh_v along, struct sh_v out, float tall, u32 first) {
    float len = __builtin_sqrtf(along.x * along.x + along.z * along.z);
    struct sh_v r = {along.x / len, 0, along.z / len};
    u32 k = first;
    for (float y = 0.14f, row = 0; y + 0.24f <= tall; y += 0.30f, row += 1) {
        struct sh_v at = {o.x + out.x * 0.14f, y - 0.025f, o.z + out.z * 0.14f};
        sh_face(at, along, SH_P(0, 0.025f, 0), &sh_board, len, 1, 0.8f, 0);       /* lip */
        if (y > 1.55f) sh_face(at, SH_P(out.x * -0.14f, 0, out.z * -0.14f), along, &sh_metal, 1, len, 0.8f, 0); /* under side */
        else sh_face(SH_P(o.x, y, o.z), along, SH_P(out.x * 0.14f, 0, out.z * 0.14f), &sh_board, len, 1, 0.8f, 0);
        if (row == 0) { /* spines */
            sh_face(SH_P(o.x + out.x * 0.10f, y, o.z + out.z * 0.10f), along, SH_P(0, 0.19f, 0), &sh_spines[first % 4U],
                    len / 0.64f, 1, 0.64f, 0);
            continue;
        }
        /* In runs of five: each case by itself near by, and one strip with the
         * same five painted on it for further off, where a case is a few dots. */
        for (float run = 0.05f; run + 0.135f < len - 0.03f; run += 0.79f) {
            struct px_tex strip = sh_new(40, 12);
            u32 cases = 0U;
            sh_fill(&strip, 0, 0, 40, 12, 0xff000000U);
            sh_from_x = o.x + r.x * (run + 0.39f), sh_from_z = o.z + r.z * (run + 0.39f);
            sh_ranging = 1U;
            for (float a = run; cases < 5U && a + 0.135f < len - 0.03f; a += 0.158f, k++, cases++) {
                u32 pick = sh_noise(k, (u32)(row * 7)) % 24U;
                if (sh_noise(k, 77) < 14U) continue; /* one is out */
                struct sh_v c = {o.x + r.x * a + out.x * 0.09f, y, o.z + r.z * a + out.z * 0.09f};
                sh_face(c, SH_P(r.x * 0.135f, 0, r.z * 0.135f), SH_P(out.x * -0.03f, 0.19f, out.z * -0.03f),
                        &sh_cover[pick], 1, 1, 1.0f, 0);
                for (int sy = 0; sy < 12; sy++)
                    for (int sx = 0; sx < 7; sx++)
                        strip.px[sy * 40 + (int)cases * 8 + sx] = sh_cover[pick].px[(sy * 5 + 3) * 32 + sx * 4 + 3];
            }
            if (!cases) break;
            sh_ranging = 2U;
            struct px_tex *kept = &sh_strip[sh_strips < SH_STRIPS ? sh_strips++ : 0U];
            *kept = strip;
            struct sh_v c = {o.x + r.x * run + out.x * 0.09f, y, o.z + r.z * run + out.z * 0.09f};
            sh_face(c, SH_P(r.x * 0.79f, 0, r.z * 0.79f), SH_P(out.x * -0.03f, 0.19f, out.z * -0.03f), kept, 1, 1, 1.0f, 0);
            sh_ranging = 0U;
        }
    }
}

/* Signs: a coloured board in the room, its words laid on at the end. */
struct sh_word { float x, y, z; const char *text; u32 tone; };
static struct sh_word sh_word[16];
static u32 sh_words;

static void sh_board_sign(struct sh_v o, struct sh_v across, float h, u32 ground, const char *text, u32 ink) {
    struct px_tex t = sh_grain(8, 8, ground, 4);
    static struct px_tex kept[16];
    if (sh_words >= 16U) return;
    kept[sh_words] = t;
    sh_face(o, across, SH_P(0, h, 0), &kept[sh_words], 1, 1, 0.4f, 240);
    struct sh_word *w = &sh_word[sh_words++];
    w->x = o.x + across.x / 2, w->y = o.y + h / 2, w->z = o.z + across.z / 2, w->text = text, w->tone = ink;
}

/* A hanging sign, readable from the front (-z). */
static void sh_hang(float x, float y, float z, float w, float h, u32 ground, const char *text) {
    sh_board_sign(SH_P(x - w / 2, y, z), SH_P(w, 0, 0), h, ground, text, 0xf4f4e8);
    for (int side = -1; side <= 1; side += 2)
        sh_face(SH_P(x + (float)side * w * 0.4f - 0.006f, y + h, z), SH_P(0.012f, 0, 0), SH_P(0, SH_TALL - y - h, 0), &sh_dark, 1, 1, 4.0f, 0);
}

/* A free-standing run of shelves, both sides, ends to the front and back. */
static void sh_island(float x, float z0, float z1, u32 first, u32 ground, const char *sign) {
    float tall = 2.05f, half = 0.19f;
    sh_block(x - 0.04f, 0, z0, x + 0.04f, tall, z1, &sh_slat, 0.8f);
    sh_block(x - half - 0.14f, 0, z0, x + half + 0.14f, 0.12f, z1, &sh_dark, 0.8f);
    sh_shelves(SH_P(x - 0.04f, 0, z1), SH_P(0, 0, z0 - z1), SH_P(-1, 0, 0), tall, first);
    sh_shelves(SH_P(x + 0.04f, 0, z0), SH_P(0, 0, z1 - z0), SH_P(1, 0, 0), tall, first + 1U);
    /* the end that faces the door */
    sh_block(x - half - 0.14f, 0, z0 - 0.08f, x + half + 0.14f, tall, z0, &sh_slat, 0.8f);
    sh_shelves(SH_P(x - half - 0.11f, 0, z0 - 0.08f), SH_P(2 * (half + 0.11f), 0, 0), SH_P(0, 0, -1), tall, first + 2U);
    sh_hang(x, 2.3f, z0 - 0.1f, 1.25f, 0.26f, ground, sign);
}

/* The front wall, the same from both sides: two shop windows and an open door.
 * Outside, a pavement and the shop's name over the door. */
static void sh_pane(float x0, float x1, float y0, float y1, const struct px_tex *tex, float z, float glow) {
    sh_face(SH_P(x0, y0, z), SH_P(x1 - x0, 0, 0), SH_P(0, y1 - y0, 0), tex, x1 - x0, y1 - y0, 0.6f, glow);
}
static void sh_front(void) {
    static struct px_tex brick, paving, big;
    brick = sh_grain(32, 32, 0x6a3c34, 12);
    for (int y = 0; y < 32; y += 8) {
        sh_fill(&brick, 0, y, 32, 1, 0x9a8a7c);
        for (int x = (y / 8 & 1) * 8; x < 32; x += 16) sh_fill(&brick, x, y, 1, 8, 0x9a8a7c);
    }
    paving = sh_grain(32, 32, 0x54565c, 12);
    sh_fill(&paving, 0, 0, 32, 1, 0x34363c), sh_fill(&paving, 0, 0, 1, 32, 0x34363c);
    big = sh_sign(96, 18, "PIPIT GAMES", 0x102838, 0xffd048, 1);
    sh_face(SH_P(-6, 0, -6), SH_P(12, 0, 0), SH_P(0, 0, 6), &paving, 12, 6, 0.6f, 150);
    sh_pane(-4.5f, -3.9f, 0, 2.6f, &brick, 0, 150);
    sh_pane(3.9f, 4.5f, 0, 2.6f, &brick, 0, 150);
    sh_pane(-3.9f, -1.0f, 0, 0.55f, &brick, 0, 150);
    sh_pane(1.0f, 3.9f, 0, 0.55f, &brick, 0, 150);
    sh_pane(-4.5f, 4.5f, 2.6f, 4.3f, &brick, 0, 150);
    sh_face(SH_P(-2.1f, 2.86f, -0.04f), SH_P(4.2f, 0, 0), SH_P(0, 0.79f, 0), &big, 1, 1, 0.5f, 280);
    static const float post[] = {-3.9f, -2.45f, -1.0f, 0.94f, 2.39f, 3.84f};
    for (u32 i = 0U; i < 6U; i++) sh_block(post[i], 0.0f, -0.03f, post[i] + 0.06f, 2.6f, 0.03f, &sh_door, 1);
    for (int side = -1; side <= 1; side += 2) {
        float x = side < 0 ? -3.9f : 1.0f;
        sh_block(x, 0.55f, -0.05f, x + 2.9f, 0.62f, 0.05f, &sh_door, 1);
        sh_block(x, 2.5f, -0.05f, x + 2.9f, 2.6f, 0.05f, &sh_door, 1);
    }
    sh_block(-1.0f, 2.45f, -0.05f, 1.0f, 2.6f, 0.05f, &sh_door, 1);
    sh_face(SH_P(-3.5f, 0.9f, -0.02f), SH_P(0.7f, 0, 0), SH_P(0, 1.0f, 0), &sh_poster[2], 1, 1, 0.3f, 210);
    sh_face(SH_P(2.75f, 0.9f, -0.02f), SH_P(0.7f, 0, 0), SH_P(0, 1.0f, 0), &sh_poster[0], 1, 1, 0.3f, 210);
}

static void sh_build(void) {
    sh_used = 0, sh_quads = 0, sh_words = 0, sh_strips = 0, sh_ranging = 0;
    sh_textures();

    /* the box */
    sh_face(SH_P(-4.5f, 0, 0), SH_P(9, 0, 0), SH_P(0, 0, 12), &sh_carpet, 9, 12, 0.5f, 0);
    sh_face(SH_P(-4.5f, SH_TALL, 12), SH_P(9, 0, 0), SH_P(0, 0, -12), &sh_ceiling, 15, 20, 0.5f, 0);
    sh_face(SH_P(-4.5f, 0, 12), SH_P(9, 0, 0), SH_P(0, SH_TALL, 0), &sh_wall, 9, 3, 0.75f, 0);
    sh_face(SH_P(-4.5f, 0, 0), SH_P(0, 0, 12), SH_P(0, SH_TALL, 0), &sh_wall, 12, 3, 0.75f, 0);
    sh_face(SH_P(4.5f, 0, 12), SH_P(0, 0, -12), SH_P(0, SH_TALL, 0), &sh_wall, 12, 3, 0.75f, 0);
    for (int row = 0; row < 3; row++)
        for (int col = -1; col <= 1; col++) {
            float x = (float)col * 3.0f, z = 2.2f + (float)row * 3.8f;
            sh_face(SH_P(x - 0.3f, SH_TALL - 0.01f, z + 0.6f), SH_P(0.6f, 0, 0), SH_P(0, 0, -1.2f), &sh_lamp, 1, 1, 0.3f, 300);
        }

    /* wall shelving, left and right */
    sh_face(SH_P(-4.48f, 0, 1.2f), SH_P(0, 0, 10.3f), SH_P(0, 2.55f, 0), &sh_slat, 12, 3, 0.75f, 0);
    sh_face(SH_P(4.48f, 0, 11.5f), SH_P(0, 0, -7.6f), SH_P(0, 2.55f, 0), &sh_slat, 9, 3, 0.75f, 0);
    sh_shelves(SH_P(-4.46f, 0, 1.2f), SH_P(0, 0, 10.2f), SH_P(1, 0, 0), 2.5f, 100);
    sh_shelves(SH_P(4.46f, 0, 11.4f), SH_P(0, 0, -7.4f), SH_P(-1, 0, 0), 2.5f, 400);
    sh_board_sign(SH_P(-4.44f, 2.56f, 2.0f), SH_P(0, 0, 1.6f), 0.3f, 0x801830, "FAVORITES", 0xffe890);
    sh_board_sign(SH_P(-4.44f, 2.56f, 7.0f), SH_P(0, 0, 1.6f), 0.3f, 0x483060, "SUPER NES", 0xf4f4e8);
    sh_board_sign(SH_P(4.44f, 2.56f, 8.6f), SH_P(0, 0, -1.6f), 0.3f, 0x403088, "ADVANCE", 0xf4f4e8);

    /* two islands */
    sh_island(-1.6f, 5.3f, 9.6f, 700, 0x283848, "GAME BOY");
    sh_island(1.6f, 5.3f, 9.6f, 900, 0x182850, "PLAYSTATION");

    /* back wall: shelves and the shop's name */
    sh_shelves(SH_P(-3.9f, 0, 11.98f), SH_P(2.6f, 0, 0), SH_P(0, 0, -1), 2.2f, 1200);
    sh_shelves(SH_P(1.3f, 0, 11.98f), SH_P(2.6f, 0, 0), SH_P(0, 0, -1), 2.2f, 1300);
    sh_face(SH_P(-1.5f, 2.32f, 11.9f), SH_P(3.0f, 0, 0), SH_P(0, 0.5f, 0), &sh_brand, 1, 1, 4, 270);
    sh_face(SH_P(-0.9f, 0.7f, 11.95f), SH_P(0.8f, 0, 0), SH_P(0, 1.15f, 0), &sh_poster[2], 1, 1, 0.6f, 0);
    sh_face(SH_P(0.1f, 0.7f, 11.95f), SH_P(0.8f, 0, 0), SH_P(0, 1.15f, 0), &sh_poster[1], 1, 1, 0.6f, 0);

    /* new arrivals table, ahead and left of the door */
    sh_block(-2.0f, 0.0f, 3.3f, -1.9f, 0.72f, 3.4f, &sh_metal, 1);
    sh_block(-0.9f, 0.0f, 3.3f, -0.8f, 0.72f, 3.4f, &sh_metal, 1);
    sh_block(-2.1f, 0.72f, 3.2f, -0.7f, 0.8f, 4.0f, &sh_wood, 0.5f);
    for (u32 i = 0U; i < 6U; i++) { /* stacks, the top one propped up to be read */
        float x = -1.97f + (float)i * 0.21f;
        sh_block(x, 0.8f, 3.65f, x + 0.135f, 0.8f + 0.016f * (float)(2U + sh_noise(i, 51) % 4U), 3.84f, &sh_dark, 1);
        sh_face(SH_P(x, 0.8f, 3.42f), SH_P(0.135f, 0, 0), SH_P(0, 0.175f, 0.075f), &sh_cover[i * 3U], 1, 1, 1, 0);
    }
    sh_board_sign(SH_P(-1.8f, 0.52f, 3.19f), SH_P(0.8f, 0, 0), 0.18f, 0x905010, "NEW IN", 0xfff0c0);

    /* the counter, right of the door, with the till's screen */
    sh_block(1.7f, 0, 2.9f, 2.2f, 1.02f, 4.4f, &sh_wood, 0.6f);
    sh_block(1.65f, 1.02f, 2.85f, 2.25f, 1.07f, 4.45f, &sh_dark, 0.6f);
    sh_block(2.2f, 0, 3.9f, 3.7f, 1.02f, 4.4f, &sh_wood, 0.6f);
    sh_block(2.2f, 1.02f, 3.85f, 3.7f, 1.07f, 4.45f, &sh_dark, 0.6f);
    sh_block(1.84f, 1.07f, 3.35f, 2.12f, 1.34f, 3.65f, &sh_metal, 1);
    sh_face(SH_P(1.835f, 1.11f, 3.62f), SH_P(0, 0, -0.24f), SH_P(0, 0.19f, 0), &sh_crt, 1, 1, 1, 256);
    for (u32 i = 0U; i < 4U; i++)
        sh_block(1.78f, 1.07f, 2.92f + (float)i * 0.1f, 1.92f, 1.09f + 0.015f * (float)(i % 3U), 3.0f + (float)i * 0.1f, i & 1U ? &sh_board : &sh_dark, 1);
    sh_hang(2.0f, 2.4f, 3.9f, 1.2f, 0.26f, 0x104838, "COUNTER");
    /* a screen high on the right wall behind the counter, and posters */
    sh_block(4.3f, 1.7f, 1.9f, 4.48f, 2.55f, 3.05f, &sh_dark, 1);
    sh_face(SH_P(4.29f, 1.76f, 2.99f), SH_P(0, 0, -1.03f), SH_P(0, 0.73f, 0), &sh_screen, 1, 1, 1, 256);
    sh_face(SH_P(4.47f, 1.0f, 1.4f), SH_P(0, 0, -0.7f), SH_P(0, 1.0f, 0), &sh_poster[0], 1, 1, 0.5f, 0);

    sh_front();
}

/* Nearest first, so that what is behind is passed over at once: the faces are
 * put into bins by how far their middle is. */
static void sh_draw_near_first(void) {
    static u16 next[SH_QUADS];
    u16 head[64];
    for (u32 b = 0U; b < 64U; b++) head[b] = 0xffffU;
    for (u32 i = 0U; i < sh_quads; i++) {
        const struct px_quad *q = &sh_quad[i];
        float dx = (q->p[0].x + q->p[2].x) * 0.5f - px_cam.x, dz = (q->p[0].z + q->p[2].z) * 0.5f - px_cam.z;
        float z = dx * px_cam.sin + dz * px_cam.cos;
        if (sh_range[i]) {
            float rx = sh_range_x[i] - px_cam.x, rz = sh_range_z[i] - px_cam.z;
            if ((sh_range[i] == 2U) != (rx * rx + rz * rz > SH_FAR * SH_FAR)) continue;
        }
        int bin = (int)(z * 5.0f);
        bin = bin < 0 ? 0 : bin > 63 ? 63 : bin;
        next[i] = head[bin], head[bin] = (u16)i;
    }
    for (u32 b = 0U; b < 64U; b++)
        for (u32 i = head[b]; i != 0xffffU; i = next[i]) px_draw(&sh_quad[i]);
}

static void sh_draw(void) {
    px_clear();
    sh_draw_near_first();
    for (u32 i = 0U; i < sh_words; i++)
        px_label(sh_word[i].x, sh_word[i].y, sh_word[i].z, sh_word[i].text, sh_word[i].tone, 1);
}

/* What the game says, along the bottom. */
static void sh_say(const char *name, const char *hint) {
    for (int y = PX_H - 30; y < PX_H; y++)
        for (int x = 0; x < PX_W; x++) {
            u32 *at = &px_screen[y * PX_W + x];
            *at = (*at >> 2) & 0x3f3f3fU;
        }
    px_write(px_screen, PX_W, PX_H, 8, PX_H - 24, name, 0xfff4d0, 1);
    px_write(px_screen, PX_W, PX_H, 8, PX_H - 12, hint, 0x9aa0b4, 1);
}

/* ---- a box in the hand ---- */

/* One face of a box turned about its upright middle: the face "out" away from
 * the middle along its own facing, "wide" across. */
static void sh_side(const struct px_tex *tex, float x, float y, float z, float yaw, float out, float wide,
                    float tall, float light) {
    float fx = -px_sin(yaw), fz = -px_sin(yaw + 1.5707963f); /* towards who looks */
    float rx = px_sin(yaw + 1.5707963f), rz = -px_sin(yaw);  /* and to their right */
    struct px_quad q;
    q.tex = tex;
    for (u32 k = 0U; k < 4U; k++) {
        float side = (k == 1U || k == 2U) ? 0.5f : -0.5f, top = k >= 2U ? 0.5f : -0.5f;
        q.p[k].x = x + fx * out + rx * wide * side, q.p[k].z = z + fz * out + rz * wide * side;
        q.p[k].y = y + tall * top;
        q.p[k].u = side > 0 ? (float)tex->w - 0.02f : 0.0f;
        q.p[k].v = top > 0 ? 0.0f : (float)tex->h - 0.02f;
        q.p[k].light = light;
    }
    px_draw(&q);
}

/* A box held up at (x,y,z): yaw is where its front faces (0: at someone looking
 * along +z), turn how far it is turned from there. */
static void sh_box(float x, float y, float z, float yaw, float w, float h, float d, float turn,
                   const struct px_tex *front, const struct px_tex *back, const struct px_tex *spine) {
    float a = yaw + turn;
    for (u32 i = 0U; i < PX_W * PX_H; i++) px_near_of[i] = 0.0f; /* the hand is in front of the room */
    sh_side(front, x, y, z, a, d / 2, w, h, 262.0f);
    sh_side(back, x, y, z, a + 3.14159265f, d / 2, w, h, 262.0f);
    sh_side(spine, x, y, z, a + 1.5707963f, w / 2, d, h, 190.0f);
    sh_side(spine, x, y, z, a - 1.5707963f, w / 2, d, h, 190.0f);
}
