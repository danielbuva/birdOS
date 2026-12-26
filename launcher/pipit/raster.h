/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A very small 3D renderer for Pipit: textured upright faces and flat faces,
 * seen from a camera that turns but never tilts, into a 240 x 160 picture that
 * the screen shows three times the size. Because the camera is level, an
 * upright face has one depth in each column and a flat face one depth in each
 * line, so no pixel needs a divide. Part of bird-launcher.c. */

#define PP_W 240
#define PP_H 160
#define PP_MID_X 120
#define PP_HORIZON 72
#define PP_F 170.0f          /* pixels for one unit at one unit away */
#define PP_NEAR 0.12f

struct pp_tex { u32 *px; u16 w, h; };

static u32 pp_screen[PP_W * PP_H] __attribute__((aligned(16)));
static u16 pp_depth[PP_W * PP_H];
static struct { float x, y, z, sin, cos; } pp_cam;

static float pp_abs(float v) { return v < 0.0f ? -v : v; }
static int pp_floor(float v) { int i = (int)v; return (float)i > v ? i - 1 : i; }
static int pp_ceil(float v) { int i = (int)v; return (float)i < v ? i + 1 : i; }

/* Sine by a fifth-order curve: within 0.0002, and no maths library. */
static float pp_sin(float a) {
    float turns = a * 0.15915494f, x;
    turns -= (float)pp_floor(turns + 0.5f);
    x = turns * 4.0f;                    /* -2 .. 2, a quarter turn is 1 */
    if (x > 1.0f) x = 2.0f - x;
    else if (x < -1.0f) x = -2.0f - x;
    float q = x * x;
    return x * (1.5707288f - q * (0.6434310f - q * 0.0727102f));
}

static void pp_look_from(float x, float y, float z, float yaw) {
    pp_cam.x = x, pp_cam.y = y, pp_cam.z = z;
    pp_cam.sin = pp_sin(yaw), pp_cam.cos = pp_sin(yaw + 1.5707963f);
}

static void pp_clear(u32 tone) {
    for (u32 i = 0U; i < PP_W * PP_H; i++) pp_screen[i] = tone, pp_depth[i] = 0U;
}

/* light: 256 is the colour as it is. */
static inline u32 pp_lit(u32 tone, u32 light) {
    if (light > 256U) {
        u32 r = (tone >> 16 & 255U) * light >> 8, g = (tone >> 8 & 255U) * light >> 8;
        u32 b = (tone & 255U) * light >> 8;
        return (r > 255U ? 255U : r) << 16 | (g > 255U ? 255U : g) << 8 | (b > 255U ? 255U : b);
    }
    u32 rb = ((tone & 0xff00ffU) * light) >> 8, g = ((tone & 0x00ff00U) * light) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* Further is darker, in steps, so that the store keeps its flat look. */
static u32 pp_fog(float z, u32 light) {
    int share = 304 - (int)(z * 13.0f);
    if (share > 256) share = 256;
    if (share < 128) share = 128;
    return ((u32)share & ~15U) * light >> 8;
}

static void pp_to_camera(float x, float z, float *cx, float *cz) {
    float dx = x - pp_cam.x, dz = z - pp_cam.z;
    *cx = dx * pp_cam.cos - dz * pp_cam.sin;
    *cz = dx * pp_cam.sin + dz * pp_cam.cos;
}

/* An upright face from (x0,z0) to (x1,z1), left to right as its front is seen,
 * from height y0 up to y1. u0..u1 are the texels across; they repeat in a
 * texture whose width is a power of two. The texture's whole height is used. */
static void pp_wall(float x0, float z0, float x1, float z1, float y0, float y1,
                    const struct pp_tex *tex, float u0, float u1, u32 light) {
    float ax, az, bx, bz;
    pp_to_camera(x0, z0, &ax, &az);
    pp_to_camera(x1, z1, &bx, &bz);
    if (az < PP_NEAR && bz < PP_NEAR) return;
    if (az < PP_NEAR) {
        float t = (PP_NEAR - az) / (bz - az);
        ax += (bx - ax) * t, u0 += (u1 - u0) * t, az = PP_NEAR;
    } else if (bz < PP_NEAR) {
        float t = (PP_NEAR - bz) / (az - bz);
        bx += (ax - bx) * t, u1 += (u0 - u1) * t, bz = PP_NEAR;
    }
    float ia = 1.0f / az, ib = 1.0f / bz;
    float sa = (float)PP_MID_X + PP_F * ax * ia, sb = (float)PP_MID_X + PP_F * bx * ib;
    if (sb <= sa || sb < 0.0f || sa > (float)PP_W) return; /* seen from behind, or off */
    int from = pp_ceil(sa - 0.5f), to = pp_ceil(sb - 0.5f);
    if (from < 0) from = 0;
    if (to > PP_W) to = PP_W;
    float wide = 1.0f / (sb - sa);
    float uza = u0 * ia, uzb = u1 * ib;
    u32 mask = tex->w & (tex->w - 1U) ? 0U : tex->w - 1U;
    for (int x = from; x < to; x++) {
        float t = ((float)x + 0.5f - sa) * wide;
        float iz = ia + (ib - ia) * t, z = 1.0f / iz;
        int u = pp_floor((uza + (uzb - uza) * t) * z);
        float top = (float)PP_HORIZON - PP_F * (y1 - pp_cam.y) * iz;
        float low = (float)PP_HORIZON - PP_F * (y0 - pp_cam.y) * iz;
        int y = pp_ceil(top - 0.5f), end = pp_ceil(low - 0.5f);
        if (y < 0) y = 0;
        if (end > PP_H) end = PP_H;
        if (y >= end) continue;
        u = mask ? (int)((u32)u & mask) : u < 0 ? 0 : u >= tex->w ? tex->w - 1 : u;
        u32 step = (u32)((float)tex->h * 65536.0f / (low - top));
        u32 v = (u32)(((float)y + 0.5f - top) * (float)step);
        u32 shade = pp_fog(z, light), last = (u32)tex->h - 1U;
        u16 near = (u16)(iz * 4000.0f);
        const u32 *column = tex->px + u;
        for (; y < end; y++, v += step) {
            u32 row = v >> 16, at = (u32)(y * PP_W + x);
            if (near < pp_depth[at]) continue;
            u32 tone = column[(row > last ? last : row) * tex->w];
            if (tone >> 24) continue;    /* a hole */
            pp_depth[at] = near;
            pp_screen[at] = pp_lit(tone, shade);
        }
    }
}

/* A flat face over x0..x1 and z0..z1 at height y. Its texture, with sides that
 * are powers of two, is laid over the floor: `scale` texels to a unit. */
static void pp_flat(float x0, float z0, float x1, float z1, float y,
                    const struct pp_tex *tex, float scale, u32 light) {
    float in[4][2], out[8][2];
    const float corner[4][2] = {{x0, z0}, {x1, z0}, {x1, z1}, {x0, z1}};
    int count = 0;
    float rise = pp_cam.y - y;
    if (pp_abs(rise) < 0.01f) return;
    for (int i = 0; i < 4; i++) pp_to_camera(corner[i][0], corner[i][1], &in[i][0], &in[i][1]);
    for (int i = 0; i < 4; i++) {            /* cut at the near plane */
        const float *a = in[i], *b = in[(i + 1) % 4];
        if (a[1] >= PP_NEAR) out[count][0] = a[0], out[count][1] = a[1], count++;
        if ((a[1] >= PP_NEAR) != (b[1] >= PP_NEAR)) {
            float t = (PP_NEAR - a[1]) / (b[1] - a[1]);
            out[count][0] = a[0] + (b[0] - a[0]) * t, out[count][1] = PP_NEAR, count++;
        }
    }
    if (count < 3) return;
    float sx[8], sy[8], top = 10000.0f, low = -10000.0f;
    for (int i = 0; i < count; i++) {
        float iz = 1.0f / out[i][1];
        sx[i] = (float)PP_MID_X + PP_F * out[i][0] * iz;
        sy[i] = (float)PP_HORIZON + PP_F * rise * iz;
        if (sy[i] < top) top = sy[i];
        if (sy[i] > low) low = sy[i];
    }
    int line = pp_ceil(top - 0.5f), end = pp_ceil(low - 0.5f);
    if (rise > 0.0f && line <= PP_HORIZON) line = PP_HORIZON + 1;
    if (line < 0) line = 0;
    if (rise < 0.0f && end > PP_HORIZON) end = PP_HORIZON;
    if (end > PP_H) end = PP_H;
    u32 wm = tex->w - 1U, hm = tex->h - 1U;
    for (; line < end; line++) {
        float yc = (float)line + 0.5f, left = 10000.0f, right = -10000.0f;
        for (int i = 0; i < count; i++) {
            int j = (i + 1) % count;
            if ((sy[i] <= yc) == (sy[j] <= yc)) continue;
            float x = sx[i] + (sx[j] - sx[i]) * (yc - sy[i]) / (sy[j] - sy[i]);
            if (x < left) left = x;
            if (x > right) right = x;
        }
        int x = pp_ceil(left - 0.5f), stop = pp_ceil(right - 0.5f);
        if (x < 0) x = 0;
        if (stop > PP_W) stop = PP_W;
        if (x >= stop) continue;
        float z = PP_F * rise / (yc - (float)PP_HORIZON);
        float side = ((float)x + 0.5f - (float)PP_MID_X) * z / PP_F, step = z / PP_F;
        float wx = pp_cam.x + side * pp_cam.cos + z * pp_cam.sin;
        float wz = pp_cam.z - side * pp_cam.sin + z * pp_cam.cos;
        /* Far from 0, so that the shift below rounds down. */
        int u = (int)((wx + 64.0f) * scale * 65536.0f), du = (int)(step * pp_cam.cos * scale * 65536.0f);
        int v = (int)((wz + 64.0f) * scale * 65536.0f), dv = (int)(-step * pp_cam.sin * scale * 65536.0f);
        u32 shade = pp_fog(z, light);
        u16 near = (u16)(4000.0f / z);
        for (u32 at = (u32)(line * PP_W + x); x < stop; x++, at++, u += du, v += dv) {
            if (near < pp_depth[at]) continue;
            u32 tone = tex->px[(((u32)v >> 16) & hm) * tex->w + (((u32)u >> 16) & wm)];
            pp_depth[at] = near;
            pp_screen[at] = pp_lit(tone, shade);
        }
    }
}

/* A picture that always faces the eyes, at whole sizes, so that its letters
 * stay sharp at any distance: its middle over (x, z) at height y. */
static void pp_label(float x, float y, float z, const struct pp_tex *tex, int wide, float pull) {
    float cx, cz;
    pp_to_camera(x, z, &cx, &cz);
    if (cz < 0.6f) return;
    int scale = cz < 1.6f ? 2 : 1;
    int left = PP_MID_X + pp_floor(PP_F * cx / cz) - wide * scale / 2;
    int top = PP_HORIZON - pp_floor(PP_F * (y - pp_cam.y) / cz) - tex->h * scale / 2;
    u16 near = (u16)(4000.0f / (cz - pull > 0.3f ? cz - pull : 0.3f));
    for (int row = 0; row < tex->h * scale; row++) {
        if (top + row < 0 || top + row >= PP_H) continue;
        for (int at = 0; at < wide * scale; at++) {
            if (left + at < 0 || left + at >= PP_W) continue;
            u32 i = (u32)((top + row) * PP_W + left + at);
            u32 tone = tex->px[(row / scale) * tex->w + at / scale];
            if (tone >> 24 || near < pp_depth[i]) continue;
            pp_depth[i] = near;
            pp_screen[i] = tone;
        }
    }
}

/* ---- flat drawing over the picture ---- */

static void pp_fill(int x0, int y0, int x1, int y1, u32 tone) {
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > PP_W) x1 = PP_W;
    if (y1 > PP_H) y1 = PP_H;
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) pp_screen[y * PP_W + x] = tone;
}

/* The picture to the screen, three times the size. Only lines that changed are
 * written: the screen is slow memory. */
static u32 pp_shown[PP_W * PP_H] __attribute__((aligned(16)));
static int pp_has_shown;

static void pp_present(void) {
    static u32 wide[PP_W * 3] __attribute__((aligned(16)));
    for (u32 y = 0U; y < PP_H; y++) {
        const u32 *row = pp_screen + y * PP_W;
        u32 *was = pp_shown + y * PP_W, changed = !pp_has_shown;
        for (u32 x = 0U; x < PP_W; x++) changed |= was[x] ^ row[x];
        if (!changed) continue;
        for (u32 x = 0U; x < PP_W; x++)
            wide[3U * x] = wide[3U * x + 1U] = wide[3U * x + 2U] = was[x] = row[x];
        for (u32 i = 0U; i < 3U; i++) {
            volatile u64 *out = (volatile u64 *)(fb + (u64)(3U * y + i) * RG34XX_FB_STRIDE);
            const u64 *from = (const u64 *)wide;
            for (u32 x = 0U; x < PP_W * 3U / 2U; x++) out[x] = from[x];
        }
    }
    pp_has_shown = 1;
}
