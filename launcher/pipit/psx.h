/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A small renderer in the manner of the first disc consoles: low-poly
 * triangles, small textures laid on without perspective (so they swim a
 * little), corners snapped to whole dots, light worked out at the corners
 * only, haze, and 15-bit colour with an ordered dither. 360 x 240, which the
 * screen shows exactly twice the size. No library: the includer gives u8, u16,
 * u32 and px_glyph(). */

#define PX_W 360
#define PX_H 240
#define PX_F 250.0f          /* dots for one metre at one metre away */
#define PX_NEAR 0.08f

struct px_tex { u32 *px; u16 w, h; };
struct px_point { float x, y, z, u, v, light; };
struct px_quad { struct px_point p[4]; const struct px_tex *tex; };

static u32 px_screen[PX_W * PX_H] __attribute__((aligned(16)));
static float px_near_of[PX_W * PX_H]; /* 1/z of what is drawn: more is nearer */
static struct { float x, y, z, sin, cos, pitch; } px_cam;
static u32 px_haze = 0x0c0d14U;

static int px_floor(float v) { int i = (int)v; return (float)i > v ? i - 1 : i; }
static int px_ceil(float v) { int i = (int)v; return (float)i < v ? i + 1 : i; }
static float px_sin(float a) {
    float turns = a * 0.15915494f, x, q;
    turns -= (float)px_floor(turns + 0.5f);
    x = turns * 4.0f;
    if (x > 1.0f) x = 2.0f - x;
    else if (x < -1.0f) x = -2.0f - x;
    q = x * x;
    return x * (1.5707288f - q * (0.6434310f - q * 0.0727102f));
}

/* pitch: how far the eye looks down, as dots the horizon moves up. */
static void px_look_from(float x, float y, float z, float yaw, float pitch) {
    px_cam.x = x, px_cam.y = y, px_cam.z = z, px_cam.pitch = pitch;
    px_cam.sin = px_sin(yaw), px_cam.cos = px_sin(yaw + 1.5707963f);
}

static void px_clear(void) {
    for (u32 i = 0U; i < PX_W * PX_H; i++) px_screen[i] = px_haze, px_near_of[i] = 0.0f;
}

struct px_vert { float x, y, iz, u, v, light, haze; };

static void px_triangle(const struct px_vert *a, const struct px_vert *b, const struct px_vert *c,
                        const struct px_tex *tex) {
    static const u8 bayer[4][4] = {{0, 4, 1, 5}, {6, 2, 7, 3}, {1, 5, 0, 4}, {7, 3, 6, 2}};
    const struct px_vert *t;
    if (b->y < a->y) t = a, a = b, b = t;
    if (c->y < a->y) t = a, a = c, c = t;
    if (c->y < b->y) t = b, b = c, c = t;
    float area = (b->x - a->x) * (c->y - a->y) - (c->x - a->x) * (b->y - a->y);
    if (area > -0.5f && area < 0.5f) return;
    float per = 1.0f / area;
#define PX_SLOPE(name) \
    float name##x = ((b->name - a->name) * (c->y - a->y) - (c->name - a->name) * (b->y - a->y)) * per; \
    float name##y = ((c->name - a->name) * (b->x - a->x) - (b->name - a->name) * (c->x - a->x)) * per
    PX_SLOPE(iz); PX_SLOPE(u); PX_SLOPE(v); PX_SLOPE(light); PX_SLOPE(haze);
#undef PX_SLOPE
    int top = px_ceil(a->y - 0.5f), bottom = px_ceil(c->y - 0.5f);
    if (top < 0) top = 0;
    if (bottom > PX_H) bottom = PX_H;
    /* a power of two repeats, any other size stops at its edge */
    int wm = tex->w & (tex->w - 1) ? 0 : tex->w - 1, hm = tex->h & (tex->h - 1) ? 0 : tex->h - 1;
    u32 hr = px_haze >> 16 & 255U, hg = px_haze >> 8 & 255U, hb = px_haze & 255U;
    for (int y = top; y < bottom; y++) {
        float line = (float)y + 0.5f;
        float long_x = a->x + (c->x - a->x) * (line - a->y) / (c->y - a->y);
        float short_x = line < b->y ? a->x + (b->x - a->x) * (line - a->y) / (b->y - a->y)
                                    : b->x + (c->x - b->x) * (line - b->y) / (c->y - b->y);
        int from = px_ceil((long_x < short_x ? long_x : short_x) - 0.5f);
        int to = px_ceil((long_x < short_x ? short_x : long_x) - 0.5f);
        if (from < 0) from = 0;
        if (to > PX_W) to = PX_W;
        float dx = (float)from + 0.5f - a->x, dy = line - a->y;
        float iz = a->iz + izx * dx + izy * dy;
        /* 16.16 from here on: whole numbers for every dot */
#define PX_FIX(name) int name = (int)((a->name + name##x * dx + name##y * dy) * 65536.0f), name##s = (int)(name##x * 65536.0f)
        PX_FIX(u); PX_FIX(v); PX_FIX(light); PX_FIX(haze);
#undef PX_FIX
        u32 *to_at = &px_screen[y * PX_W];
        float *near_at = &px_near_of[y * PX_W];
        const u8 *dither = bayer[y & 3];
        for (int x = from; x < to; x++, iz += izx, u += us, v += vs, light += lights, haze += hazes) {
            if (iz < near_at[x]) continue;
            int tu = u >> 16, tv = v >> 16;
            tu = wm ? tu & wm : tu < 0 ? 0 : tu >= tex->w ? tex->w - 1 : tu;
            tv = hm ? tv & hm : tv < 0 ? 0 : tv >= tex->h ? tex->h - 1 : tv;
            u32 texel = tex->px[tv * tex->w + tu];
            if (texel >> 24) continue; /* a hole */
            near_at[x] = iz;
            /* light, then haze */
            u32 l = (u32)(light >> 16), h = haze > 0 ? (u32)(haze >> 16) : 0U, k = 256U - h;
            u32 r = (texel >> 16 & 255U) * l >> 8, g = (texel >> 8 & 255U) * l >> 8, bl = (texel & 255U) * l >> 8;
            r = (r * k + hr * h) >> 8, g = (g * k + hg * h) >> 8, bl = (bl * k + hb * h) >> 8;
            u32 d = dither[x & 3];
            r += d, g += d, bl += d;
            r = r > 255U ? 255U : r & 0xf8U;
            g = g > 255U ? 255U : g & 0xf8U;
            bl = bl > 255U ? 255U : bl & 0xf8U;
            to_at[x] = (r << 16 | g << 8 | bl) | ((r << 16 | g << 8 | bl) >> 5 & 0x070707U);
        }
    }
}

/* A face of four corners, round it in order. Cut at the near plane, projected,
 * snapped to whole dots and drawn as a fan. */
static __attribute__((noinline)) void px_draw(const struct px_quad *q) {
    struct px_point seen[4], cut[8];
    struct px_vert out[8];
    u32 n = 0U;
    for (u32 i = 0U; i < 4U; i++) {
        float dx = q->p[i].x - px_cam.x, dz = q->p[i].z - px_cam.z;
        seen[i] = q->p[i];
        seen[i].x = dx * px_cam.cos - dz * px_cam.sin;
        seen[i].y = q->p[i].y - px_cam.y;
        seen[i].z = dx * px_cam.sin + dz * px_cam.cos;
    }
    for (u32 i = 0U; i < 4U; i++) {
        const struct px_point *a = &seen[i], *b = &seen[(i + 1U) & 3U];
        if (a->z >= PX_NEAR) cut[n++] = *a;
        if ((a->z >= PX_NEAR) != (b->z >= PX_NEAR)) {
            float t = (PX_NEAR - a->z) / (b->z - a->z);
#define PX_MIX(m) cut[n].m = a->m + (b->m - a->m) * t
            PX_MIX(x); PX_MIX(y); PX_MIX(u); PX_MIX(v); PX_MIX(light);
#undef PX_MIX
            cut[n++].z = PX_NEAR;
        }
    }
    if (n < 3U) return;
    for (u32 i = 0U; i < n; i++) {
        float iz = 1.0f / cut[i].z, haze = (cut[i].z - 3.5f) * 20.0f;
        out[i].x = (float)px_floor((float)(PX_W / 2) + cut[i].x * PX_F * iz + 0.5f);
        out[i].y = (float)px_floor((float)(PX_H / 2) - px_cam.pitch - cut[i].y * PX_F * iz + 0.5f);
        out[i].iz = iz, out[i].u = cut[i].u, out[i].v = cut[i].v, out[i].light = cut[i].light;
        out[i].haze = haze < 0.0f ? 0.0f : haze > 170.0f ? 170.0f : haze;
    }
    /* faces turned away are not drawn: the sum is twice the area, signed */
    float turn = 0.0f;
    for (u32 i = 0U; i < n; i++) turn += out[i].x * out[(i + 1U) % n].y - out[(i + 1U) % n].x * out[i].y;
    if (turn >= 0.0f) return;
    for (u32 i = 1U; i + 1U < n; i++) px_triangle(&out[0], &out[i], &out[i + 1U], q->tex);
}

/* Words straight on the picture, for what the game says to the player. */
static void px_write(u32 *to, int wide, int high, int x, int y, const char *text, u32 tone, int size) {
    for (; *text; text++, x += 6 * size)
        for (int row = 0; row < 7 * size; row++) {
            u32 bits = px_glyph(*text, row / size);
            for (int col = 0; col < 5 * size; col++)
                if ((bits >> (4 - col / size)) & 1U && x + col >= 0 && x + col < wide && y + row >= 0 &&
                    y + row < high)
                    to[(y + row) * wide + x + col] = tone;
        }
}

/* A sign's words, facing the person and always whole: dot for dot at the place
 * a point of the world falls, unless something nearer is there. */
static void px_label(float wx, float wy, float wz, const char *text, u32 tone, int size) {
    float dx = wx - px_cam.x, dz = wz - px_cam.z;
    float x = dx * px_cam.cos - dz * px_cam.sin, z = dx * px_cam.sin + dz * px_cam.cos;
    int n = 0;
    while (text[n]) n++;
    if (z < 0.5f || z > 7.2f) return; /* too far to read: the board alone */
    float iz = 1.0f / z;
    int left = px_floor((float)(PX_W / 2) + x * PX_F * iz) - (n * 6 - 1) * size / 2;
    int top = px_floor((float)(PX_H / 2) - px_cam.pitch - (wy - px_cam.y) * PX_F * iz) - 7 * size / 2;
    /* whole or not at all: its two ends and its middle have to be in view */
    for (int k = 0; k < 3; k++) {
        int sx = left + k * (n * 6 - 2) * size / 2, sy = top + 3 * size;
        if (sx < 0 || sx >= PX_W || sy < 0 || sy >= PX_H || px_near_of[sy * PX_W + sx] > iz * 1.3f) return;
    }
    for (int c = 0; c < n; c++)
        for (int row = 0; row < 7 * size; row++) {
            u32 bits = px_glyph(text[c], row / size);
            for (int col = 0; col < 5 * size; col++) {
                int sx = left + c * 6 * size + col, sy = top + row;
                if ((bits >> (4 - col / size)) & 1U && sx >= 0 && sx < PX_W && sy >= 0 && sy < PX_H)
                    px_screen[sy * PX_W + sx] = tone;
            }
        }
}
