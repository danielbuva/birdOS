/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A small renderer in the manner of the first disc consoles: low-poly
 * triangles, small textures laid on without perspective (so they swim a
 * little), corners snapped to whole dots, light worked out at the corners
 * only, haze, and 15-bit color with an ordered dither. 360 x 240, which the
 * screen shows exactly twice the size. No library: the includer gives u8, u16,
 * u32 and px_glyph(). */

#define PX_W 360
#define PX_H 240
#define PX_F 250.0f          /* dots for one meter at one meter away */
#define PX_NEAR 0.08f

struct px_tex { u32 *px; u16 w, h; };
struct px_point { float x, y, z, u, v, light; };
struct px_quad { struct px_point p[4]; const struct px_tex *tex; };

static u32 px_screen[PX_W * PX_H] __attribute__((aligned(16)));
static float px_near_of[PX_W * PX_H]; /* 1/z of what is drawn: more is nearer */
static struct { float x, y, z, sin, cos, pitch; } px_cam;
static u32 px_haze = 0x0c0d14U;
/* Longer for a thing held close, so that it is not bent by being near. */
static float px_focal = PX_F;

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

/* The shop with its lights off, and on the way up: lift 0 is dark, 256 lit.
 * What is near keeps a little of its color, what is far is nearly black. */
__attribute__((unused)) static void px_unlit(u32 lift) {
    for (u32 i = 0U; i < PX_W * PX_H; i++) {
        float near = px_near_of[i]; /* 1 / meters */
        u32 base = near > 0.2f ? 120U : near > 0.14f ? 92U : near > 0.11f ? 68U : 40U;
        u32 f = base + ((256U - base) * lift >> 8), c = px_screen[i];
        px_screen[i] = (((c & 0xff00ffU) * f >> 8 & 0xff00ffU) | ((c & 0x00ff00U) * f >> 8 & 0x00ff00U)) & 0xf8f8f8U;
    }
}

struct px_vert { float x, y, iz, u, v, light, haze; };

/* Four dots at a time: the compiler's vectors, NEON on the handheld. */
typedef int px_i4 __attribute__((vector_size(16)));
typedef float px_f4 __attribute__((vector_size(16)));
#define PX_I4(a) ((px_i4){(a), (a), (a), (a)})
#define PX_PICK(mask, a, b) (((a) & (mask)) | ((b) & ~(mask)))
static inline int px_any(px_i4 m) {
    union { px_i4 v; unsigned long long q[2]; } u = {m};
    return (u.q[0] | u.q[1]) != 0ULL;
}
static inline px_i4 px_load(const void *p) {
    px_i4 v;
    __builtin_memcpy_inline(&v, p, sizeof(v));
    return v;
}
static inline void px_store(void *p, px_i4 v) { __builtin_memcpy_inline(p, &v, sizeof(v)); }

static void px_triangle(const struct px_vert *a, const struct px_vert *b, const struct px_vert *c,
                        const struct px_tex *tex) {
    static const px_i4 bayer[4] = {{0, 4, 1, 5}, {6, 2, 7, 3}, {1, 5, 0, 4}, {7, 3, 6, 2}};
    const px_i4 lane = {0, 1, 2, 3};
    const px_f4 lanef = {0.0f, 1.0f, 2.0f, 3.0f};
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
    if (top >= bottom) return;
    /* a power of two repeats, any other size stops at its edge */
    int wm = tex->w & (tex->w - 1) ? 0 : tex->w - 1, hm = tex->h & (tex->h - 1) ? 0 : tex->h - 1;
    px_i4 wide = PX_I4(tex->w), umax = PX_I4(tex->w - 1), vmax = PX_I4(tex->h - 1);
    const u32 *texels = tex->px;
    px_i4 hr = PX_I4((int)(px_haze >> 16 & 255U)), hg = PX_I4((int)(px_haze >> 8 & 255U)), hb = PX_I4((int)(px_haze & 255U));
    px_f4 izstep = lanef * izx;
    px_i4 us = lane * PX_I4((int)(ux * 65536.0f)), vs = lane * PX_I4((int)(vx * 65536.0f));
    px_i4 us4 = PX_I4((int)(ux * 65536.0f) * 4), vs4 = PX_I4((int)(vx * 65536.0f) * 4);
    float long_slope = (c->x - a->x) / (c->y - a->y);
    float upper_slope = b->y > a->y ? (b->x - a->x) / (b->y - a->y) : 0.0f;
    float lower_slope = c->y > b->y ? (c->x - b->x) / (c->y - b->y) : 0.0f;
    for (int y = top; y < bottom; y++) {
        float line = (float)y + 0.5f;
        float long_x = a->x + long_slope * (line - a->y);
        float short_x = line < b->y ? a->x + upper_slope * (line - a->y) : b->x + lower_slope * (line - b->y);
        int from = px_ceil((long_x < short_x ? long_x : short_x) - 0.5f);
        int to = px_ceil((long_x < short_x ? short_x : long_x) - 0.5f);
        if (from < 0) from = 0;
        if (to > PX_W) to = PX_W;
        if (from >= to) continue;
        int x = from & ~3; /* in fours: the screen is a whole number of them wide */
        float dx = (float)x + 0.5f - a->x, dy = line - a->y;
        px_f4 iz = a->iz + izx * dx + izy * dy + izstep;
        px_i4 u = PX_I4((int)((a->u + ux * dx + uy * dy) * 65536.0f)) + us;
        px_i4 v = PX_I4((int)((a->v + vx * dx + vy * dy) * 65536.0f)) + vs;
        /* light and haze move slowly: one value for each four dots */
        float light = a->light + lightx * (dx + 1.5f) + lighty * dy;
        float haze = a->haze + hazex * (dx + 1.5f) + hazey * dy;
        u32 *to_at = &px_screen[y * PX_W];
        float *near_at = &px_near_of[y * PX_W];
        px_i4 dither = bayer[y & 3];
        for (; x < to; x += 4, iz += izx * 4.0f, u += us4, v += vs4, light += lightx * 4.0f, haze += hazex * 4.0f) {
            px_i4 at = PX_I4(x) + lane;
            px_f4 old;
            __builtin_memcpy_inline(&old, near_at + x, sizeof(old));
            px_i4 keep = (at >= PX_I4(from)) & (at < PX_I4(to)) & (iz >= old);
            if (!px_any(keep)) continue;
            px_i4 tu = u >> 16, tv = v >> 16;
            if (wm) tu &= umax;
            else tu = PX_PICK(tu < PX_I4(0), PX_I4(0), tu), tu = PX_PICK(tu > umax, umax, tu);
            if (hm) tv &= vmax;
            else tv = PX_PICK(tv < PX_I4(0), PX_I4(0), tv), tv = PX_PICK(tv > vmax, vmax, tv);
            px_i4 n = tv * wide + tu;
            px_i4 texel = {(int)texels[n[0]], (int)texels[n[1]], (int)texels[n[2]], (int)texels[n[3]]};
            keep &= (texel >> 24) == PX_I4(0); /* a hole */
            int l = (int)light, h = (int)haze;
            h = h < 0 ? 0 : h > 256 ? 256 : h;
            l = l < 0 ? 0 : l;
            px_i4 m = PX_I4(l * (256 - h) >> 8), add = PX_I4(h);
            px_i4 r = (((texel >> 16 & PX_I4(255)) * m + hr * add) >> 8) + dither;
            px_i4 g = (((texel >> 8 & PX_I4(255)) * m + hg * add) >> 8) + dither;
            px_i4 bl = (((texel & PX_I4(255)) * m + hb * add) >> 8) + dither;
            r = PX_PICK(r > PX_I4(255), PX_I4(255), r & PX_I4(0xf8));
            g = PX_PICK(g > PX_I4(255), PX_I4(255), g & PX_I4(0xf8));
            bl = PX_PICK(bl > PX_I4(255), PX_I4(255), bl & PX_I4(0xf8));
            px_i4 tone = r << 16 | g << 8 | bl;
            tone |= tone >> 5 & PX_I4(0x070707);
            px_store(to_at + x, PX_PICK(keep, tone, px_load(to_at + x)));
            px_store(near_at + x, PX_PICK(keep, (px_i4)iz, (px_i4)old));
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
    { /* all four beyond one side of the view, or behind: nothing to do */
        u32 out_left = 0U, out_right = 0U, behind = 0U;
        for (u32 i = 0U; i < 4U; i++) {
            out_left += seen[i].x * px_focal < seen[i].z * -(float)(PX_W / 2);
            out_right += seen[i].x * px_focal > seen[i].z * (float)(PX_W / 2);
            behind += seen[i].z < PX_NEAR;
        }
        if (out_left == 4U || out_right == 4U || behind == 4U) return;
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
        out[i].x = (float)px_floor((float)(PX_W / 2) + cut[i].x * px_focal * iz + 0.5f);
        out[i].y = (float)px_floor((float)(PX_H / 2) - px_cam.pitch - cut[i].y * px_focal * iz + 0.5f);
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
    if (z < 0.5f || z > 8.5f) return; /* too far to read: the board alone */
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
            char letter = text[c] >= 'a' && text[c] <= 'z' ? (char)(text[c] - 32) : text[c];
            u32 bits = px_glyph(letter, row / size);
            for (int col = 0; col < 5 * size; col++) {
                int sx = left + c * 6 * size + col, sy = top + row;
                if ((bits >> (4 - col / size)) & 1U && sx >= 0 && sx < PX_W && sy >= 0 && sy < PX_H)
                    px_screen[sy * PX_W + sx] = tone;
            }
        }
}
/* The picture onto a 720 x 480 screen, each dot four times: only the rows
 * that differ from "shown", all of them while "right" is zero. */
__attribute__((unused)) static void px_show(volatile u8 *screen, u32 stride, u32 *shown, u8 *right) {
    for (u32 y = 0U; y < PX_H; y++) {
        const u32 *line = px_screen + y * PX_W;
        u32 *kept = shown + y * PX_W, changed = !*right;
        for (u32 x = 0U; x < PX_W && !changed; x++) changed = line[x] != kept[x];
        if (!changed) continue;
        unsigned long long *to = (unsigned long long *)(screen + (unsigned long long)(y * 2U) * stride);
        unsigned long long *under = (unsigned long long *)(screen + (unsigned long long)(y * 2U + 1U) * stride);
        for (u32 x = 0U; x < PX_W; x++) {
            unsigned long long two = (unsigned long long)line[x] | (unsigned long long)line[x] << 32;
            to[x] = two, under[x] = two;
            kept[x] = line[x];
        }
    }
    *right = 1U;
}
