/* SPDX-License-Identifier: GPL-2.0-or-later
 * nightjar's small textured 3D: rounded boxes, cylinders and balls with a
 * little moving part each, three lights, and a sprite with smoothed edges as
 * the result. It draws into its own room, never the screen, so a still object
 * is drawn once and then only copied. Included by nightjar.h. */

/* ---- numbers ---- */

static inline float ns_sin(u32 angle) { return (float)nj_sine[angle & 1023U] * (1.0f / 16384.0f); }
static inline float ns_cos(u32 angle) { return ns_sin(angle + 256U); }

static inline float ns_unit(float square) { /* 1 / sqrt */
    union { float f; u32 i; } v = {square > 1e-8f ? square : 1e-8f};
    v.i = 0x5f375a86U - (v.i >> 1);
    float y = v.f;
    y *= 1.5f - 0.5f * square * y * y;
    y *= 1.5f - 0.5f * square * y * y;
    return y;
}

/* ---- what a thing is made of ---- */

enum { NS_BOX, NS_DRUM, NS_POLE, NS_BALL, NS_END };
/* NS_DRUM faces the viewer (a button, a lens, a disc), NS_POLE stands upright. */

/* How a part moves. rate: turns of its own cycle against the thing's. */
enum { NS_STILL, NS_SWING_X, NS_SWING_Y, NS_SWING_Z, NS_SPIN_Y, NS_SPIN_Z, NS_HOP, NS_SLIDE_X, NS_PRESS };

struct ns_move {
    u8 how, rate;
    short amp;                       /* 1024 is a turn; or units */
    short phase;
    signed char x, y, z;             /* the point it turns about */
};

struct ns_part {
    u8 shape, tex, move, bevel;      /* tex: 0 none, else 1 + the thing's texture */
    signed char x, y, z;             /* middle */
    u8 w, h, d;                      /* half sizes */
    signed char rx, ry, rz;          /* 256 is a turn */
    u32 tone;                        /* 0: the thing's own colour */
};

#define NS_TEX 64
struct ns_piece {
    const struct ns_part *part;      /* 0: no such piece */
    const struct ns_move *move;      /* move 1 is move[0] */
    u32 own;                         /* its colour */
    float x, y, z, scale;            /* where it stands in the thing */
    u32 turn;                        /* about its own upright */
};
struct ns_thing {
    const u8 *mesh;                  /* a modelled thing instead of the pieces */
    struct ns_piece piece[2];
    const u32 *tex[2];               /* NS_TEX square each */
    u32 shell;                       /* plastic tint in units of 1/128 */
    u8 print, wide;                  /* jacket index, double-width game label */
};

/* ---- the room it is drawn in ---- */

#define NI_LARGE 176                 /* largest pose, on a page of its own */
#define NS_MOST (2 * NI_LARGE)       /* samples each way */
static u32 ns_colour[NS_MOST * NS_MOST];
static float ns_depth[NS_MOST * NS_MOST];
static int ns_side;

struct ns_vertex {
    float x, y, z;                   /* screen, and nearness */
    float u, v;
    float r, g, b, shine;
};

/* The paint every plain surface wears, as light and shade over its colour:
 * the first for fronts, the second for sides, backs and tops. 128 is as is. */
static u8 ns_paint_of[2][NS_TEX * NS_TEX];
static int ns_painted;

static void ns_make_paint(void) {
    u32 seed = 0x9e3779b9U;
    for (int y = 0; y < NS_TEX; y++)
        for (int x = 0; x < NS_TEX; x++) {
            seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5;
            int ex = x < NS_TEX - 1 - x ? x : NS_TEX - 1 - x;
            int ey = y < NS_TEX - 1 - y ? y : NS_TEX - 1 - y;
            int edge = ex < ey ? ex : ey;
            /* Lighter above, darker below, shaded into the corners. */
            int v = 146 - y * 30 / NS_TEX + (int)(seed & 15U) - 7;
            if (edge < 9) v -= (9 - edge) * 5;
            if (edge == 9 || edge == 10) v += 22; /* a moulded line, caught by light */
            if (y == 47) v -= 34;
            if (y == 48) v += 26;
            if ((x - 14) * (x - 14) + (y - 55) * (y - 55) < 6 ||
                (x - 50) * (x - 50) + (y - 55) * (y - 55) < 6) v -= 58; /* screws */
            ns_paint_of[0][y * NS_TEX + x] = (u8)(v < 0 ? 0 : v > 255 ? 255 : v);
            if (x > 13 && x < 50 && y > 14 && y < 40 && (y - 14) % 6 < 3) v -= 62; /* vents */
            ns_paint_of[1][y * NS_TEX + x] = (u8)(v < 0 ? 0 : v > 255 ? 255 : v);
        }
    ns_painted = 1;
}

/* One triangle, a span a row. */
static int ns_last_row;
static const u8 *ns_index;           /* a modelled thing's texture, by number */
static const u32 *ns_palette;

static void ns_triangle(const struct ns_vertex *a, const struct ns_vertex *b,
                        const struct ns_vertex *c, const u32 *tex, int span, u32 flat, const u8 *paint) {
    float area = (b->x - a->x) * (c->y - a->y) - (c->x - a->x) * (b->y - a->y);
    if (area <= 0.01f) return;       /* away from the viewer, or nothing */
    const struct ns_vertex *top = a, *mid = b, *low = c, *swap;
    if (mid->y < top->y) swap = top, top = mid, mid = swap;
    if (low->y < top->y) swap = top, top = low, low = swap;
    if (low->y < mid->y) swap = mid, mid = low, low = swap;
    if (low->y - top->y < 0.01f) return;
    float over = 1.0f / area;
#define NS_STEP(f)                                                                             \
    float f##_x = ((b->f - a->f) * (c->y - a->y) - (c->f - a->f) * (b->y - a->y)) * over;       \
    float f##_y = ((c->f - a->f) * (b->x - a->x) - (b->f - a->f) * (c->x - a->x)) * over
    NS_STEP(z); NS_STEP(u); NS_STEP(v); NS_STEP(r); NS_STEP(g); NS_STEP(b); NS_STEP(shine);
#undef NS_STEP
    int y = (int)(top->y + 0.5f), end = (int)(low->y + 0.5f);
    if (y < 0) y = 0;
    if (end > ns_side) end = ns_side;
    for (; y < end; y++) {
        float cy = (float)y + 0.5f;
        float longx = top->x + (low->x - top->x) * (cy - top->y) / (low->y - top->y);
        float shortx = cy < mid->y
            ? top->x + (mid->x - top->x) * (cy - top->y) / (mid->y - top->y)
            : mid->x + (low->x - mid->x) * (cy - mid->y) /
                  (low->y - mid->y > 0.0001f ? low->y - mid->y : 1.0f);
        float left = longx < shortx ? longx : shortx, right = longx < shortx ? shortx : longx;
        int x = (int)(left + 0.5f), stop = (int)(right + 0.5f);
        if (x < 0) x = 0;
        if (stop > ns_side) stop = ns_side;
        if (x >= stop) continue;
        float dx = (float)x + 0.5f - a->x, dy = cy - a->y;
        float z = a->z + z_x * dx + z_y * dy;
        /* Colour and texture walk in 1/65536. */
#define NS_AT(f, k) (int)((a->f + f##_x * dx + f##_y * dy) * (k))
        int u = NS_AT(u, 65536.0f), v = NS_AT(v, 65536.0f);
        int r = NS_AT(r, 65536.0f), g = NS_AT(g, 65536.0f), bl = NS_AT(b, 65536.0f);
        int shine = NS_AT(shine, 65536.0f);
#undef NS_AT
        int du = (int)(u_x * 65536.0f), dv = (int)(v_x * 65536.0f);
        int dr = (int)(r_x * 65536.0f), dg = (int)(g_x * 65536.0f), db = (int)(b_x * 65536.0f);
        int ds = (int)(shine_x * 65536.0f);
        u32 *out = ns_colour + y * ns_side;
        float *near = ns_depth + y * ns_side;
        for (; x < stop; x++, z += z_x, u += du, v += dv, r += dr, g += dg, bl += db, shine += ds) {
            if (z <= near[x]) continue;
            u32 base = flat;
            if (ns_index && !tex) {
                int tu = u >> 16, tv = v >> 16;
                tu = tu < 0 ? 0 : tu > 127 ? 127 : tu;
                tv = tv < 0 ? 0 : tv > ns_last_row ? ns_last_row : tv;
                base = ns_palette[ns_index[tv * 128 + tu]];
            } else if (!tex && paint) {
                u32 shade = paint[(v >> 16 & (NS_TEX - 1)) * NS_TEX + (u >> 16 & (NS_TEX - 1))];
                u32 rb = (flat & 0xff00ffU) * shade >> 7, gg = (flat & 0x00ff00U) * shade >> 7;
                u32 hi_r = rb >> 16, hi_b = rb & 0x1ffU, hi_g = gg >> 8;
                base = (hi_r > 255U ? 255U : hi_r) << 16 | (hi_g > 255U ? 255U : hi_g) << 8 |
                       (hi_b > 255U ? 255U : hi_b);
            }
            if (tex) {
                int tu = u >> 16, tv = v >> 16;
                tu = tu < 0 ? 0 : tu >= span ? span - 1 : tu;
                tv = tv < 0 ? 0 : tv > NS_TEX - 1 ? NS_TEX - 1 : tv;
                base = tex[tv * span + tu];
                if (base >> 24 == 0xffU) continue; /* a hole */
            }
            near[x] = z;
            int add = shine > 0 ? shine >> 16 : 0;
            int red = (int)((base >> 16 & 255U) * (u32)(r > 0 ? r >> 8 : 0) >> 16) + add;
            int green = (int)((base >> 8 & 255U) * (u32)(g > 0 ? g >> 8 : 0) >> 16) + add;
            int blue = (int)((base & 255U) * (u32)(bl > 0 ? bl >> 8 : 0) >> 16) + add;
            red = red > 255 ? 255 : red, green = green > 255 ? 255 : green;
            blue = blue > 255 ? 255 : blue;
            out[x] = 0x01000000U | (u32)red << 16 | (u32)green << 8 | (u32)blue;
        }
    }
}

/* ---- from a part to triangles ---- */

struct ns_point { float x, y, z, nx, ny, nz, u, v; };

/* a about z, then x, then y. */
static void ns_rotate(float *x, float *y, float *z, u32 rx, u32 ry, u32 rz) {
    float a, b;
    if (rz) a = *x, b = *y, *x = a * ns_cos(rz) - b * ns_sin(rz), *y = a * ns_sin(rz) + b * ns_cos(rz);
    if (rx) a = *y, b = *z, *y = a * ns_cos(rx) - b * ns_sin(rx), *z = a * ns_sin(rx) + b * ns_cos(rx);
    if (ry) a = *x, b = *z, *x = a * ns_cos(ry) + b * ns_sin(ry), *z = b * ns_cos(ry) - a * ns_sin(ry);
}

/* What every vertex of one drawing shares. */
static struct {
    float cx, cy, scale;
    u32 yaw, pitch;
    float x, y, z, size;             /* the piece being drawn */
    u32 turn;
} ns_view;

/* Where a turned point lands on the sprite, and how the one lighting of the
 * browser falls on it. */
static void ns_light(float x, float y, float z, float nx, float ny, float nz, u32 tone,
                     struct ns_vertex *out) {
    float far = 360.0f / (360.0f - z);
    out->x = ns_view.cx + x * far * ns_view.scale;
    out->y = ns_view.cy + y * far * ns_view.scale;
    /* Project depth too, so coplanar triangles agree along a painted label. */
    out->z = z * far;
    /* A warm lamp high on the left, a cool one on the right, a blue edge from
     * behind, and a little light from everywhere. */
    float key = nx * -0.48f + ny * -0.62f + nz * 0.62f;
    float fill = nx * 0.86f + ny * 0.12f + nz * 0.50f;
    float rim = nx * 0.55f + ny * -0.50f + nz * -0.67f;
    key = key > 0 ? key : 0, fill = fill > 0 ? fill : 0, rim = rim > 0 ? rim : 0;
    float r = 0.25f + 0.86f * key + 0.12f * fill + 0.20f * rim;
    float g = 0.25f + 0.83f * key + 0.14f * fill + 0.24f * rim;
    float b = 0.29f + 0.74f * key + 0.26f * fill + 0.48f * rim;
    /* Shine: half way between the lamp and the eye. */
    float h = nx * -0.27f + ny * -0.34f + nz * 0.90f;
    h = h > 0 ? h : 0;
    h *= h, h *= h, h *= h, h *= h;
    out->r = r * 255.0f, out->g = g * 255.0f, out->b = b * 255.0f;
    out->shine = h * (float)((tone >> 24) ? (tone >> 24) : 70U);
}


/* The moved, turned and lit vertex. */
static void ns_place(const struct ns_part *part, const struct ns_move *move, u32 t,
                     const struct ns_point *in, u32 tone, struct ns_vertex *out) {
    float x = in->x, y = in->y, z = in->z, nx = in->nx, ny = in->ny, nz = in->nz;
    u32 rx = (u32)(part->rx * 4), ry = (u32)(part->ry * 4), rz = (u32)(part->rz * 4);
    ns_rotate(&x, &y, &z, rx, ry, rz);
    ns_rotate(&nx, &ny, &nz, rx, ry, rz);
    x += part->x, y += part->y, z += part->z;
    if (move) {
        u32 at = t * move->rate / 4U + (u32)move->phase;
        u32 turn = 0U;
        float px = move->x, py = move->y, pz = move->z;
        rx = ry = rz = 0U;
        switch (move->how) {
        case NS_SWING_X: turn = 1U, rx = (u32)(int)(ns_sin(at) * move->amp); break;
        case NS_SWING_Y: turn = 1U, ry = (u32)(int)(ns_sin(at) * move->amp); break;
        case NS_SWING_Z: turn = 1U, rz = (u32)(int)(ns_sin(at) * move->amp); break;
        case NS_SPIN_Y: turn = 1U, ry = at; break;
        case NS_SPIN_Z: turn = 1U, rz = at; break;
        case NS_HOP: {
            float s = ns_sin(at);
            y -= (s > 0 ? s : -s) * move->amp;
            break;
        }
        case NS_SLIDE_X: x += ns_sin(at) * move->amp; break;
        case NS_PRESS: /* down for a fifth of its turn */
            if ((at & 1023U) < 200U) z -= move->amp;
            break;
        default: break;
        }
        if (turn) {
            x -= px, y -= py, z -= pz;
            ns_rotate(&x, &y, &z, rx, ry, rz);
            ns_rotate(&nx, &ny, &nz, rx, ry, rz);
            x += px, y += py, z += pz;
        }
    }
    ns_rotate(&x, &y, &z, 0U, ns_view.turn, 0U);
    ns_rotate(&nx, &ny, &nz, 0U, ns_view.turn, 0U);
    x = x * ns_view.size + ns_view.x, y = y * ns_view.size + ns_view.y,
    z = z * ns_view.size + ns_view.z;
    /* The whole thing turns about its upright, then leans to show its top. */
    ns_rotate(&x, &y, &z, 0U, ns_view.yaw, 0U);
    ns_rotate(&nx, &ny, &nz, 0U, ns_view.yaw, 0U);
    ns_rotate(&x, &y, &z, ns_view.pitch, 0U, 0U);
    ns_rotate(&nx, &ny, &nz, ns_view.pitch, 0U, 0U);
    ns_light(x, y, z, nx, ny, nz, tone, out);
    out->u = in->u, out->v = in->v;
}

/* A grid of points, ni by nj, filled with triangles. */
#define NS_GRID 21
static struct ns_vertex ns_grid[NS_GRID * NS_GRID];
static void ns_fill(u32 ni, u32 nj, const u32 *tex, u32 flat, const u8 *paint) {
    for (u32 j = 0U; j + 1U < nj; j++)
        for (u32 i = 0U; i + 1U < ni; i++) {
            const struct ns_vertex *a = &ns_grid[j * ni + i], *b = a + 1, *c = a + ni, *d = c + 1;
            ns_triangle(a, b, d, tex, NS_TEX, flat, paint);
            ns_triangle(a, d, c, tex, NS_TEX, flat, paint);
        }
}

/* A box whose edges are rounded off. Its front takes the texture. */
static void ns_box(const struct ns_part *part, const struct ns_move *move, u32 t,
                   const u32 *tex, u32 flat, u32 tone) {
    float half[3] = {part->w, part->h, part->d};
    float r = part->bevel * 0.7f;
    for (int a = 0; a < 3; a++)
        if (r > half[a]) r = half[a];
    for (u32 face = 0U; face < 6U; face++) {
        /* n: the axis the face looks along; i and j run across it. */
        static const u8 axis[6][3] = {{2, 0, 1}, {2, 0, 1}, {0, 2, 1}, {0, 2, 1}, {1, 0, 2}, {1, 0, 2}};
        static const signed char sign[6][3] = {{1, 1, 1}, {-1, -1, 1}, {1, -1, 1}, {-1, 1, 1},
                                               {-1, 1, 1}, {1, 1, -1}};
        u32 n = axis[face][0], p = axis[face][1], q = axis[face][2];
        float ci[6] = {-half[p], -half[p] + r * 0.45f, -half[p] + r, half[p] - r, half[p] - r * 0.45f, half[p]};
        float cj[6] = {-half[q], -half[q] + r * 0.45f, -half[q] + r, half[q] - r, half[q] - r * 0.45f, half[q]};
        for (u32 j = 0U; j < 6U; j++)
            for (u32 i = 0U; i < 6U; i++) {
                float at[3], inner[3], out[3];
                at[n] = sign[face][0] * half[n];
                at[p] = sign[face][1] * ci[i];
                at[q] = sign[face][2] * cj[j];
                for (int a = 0; a < 3; a++) {
                    float lim = half[a] - r;
                    inner[a] = at[a] > lim ? lim : at[a] < -lim ? -lim : at[a];
                    out[a] = at[a] - inner[a];
                }
                if (r <= 0.0f) out[0] = out[1] = out[2] = 0, out[n] = sign[face][0];
                float k = ns_unit(out[0] * out[0] + out[1] * out[1] + out[2] * out[2]);
                out[0] *= k, out[1] *= k, out[2] *= k;
                struct ns_point v = {inner[0] + out[0] * r, inner[1] + out[1] * r, inner[2] + out[2] * r,
                                     out[0], out[1], out[2], 0, 0};
                if (r <= 0.0f) v.x = at[0], v.y = at[1], v.z = at[2];
                v.u = ((face == 1U ? -at[0] : at[0]) / half[0] * 0.5f + 0.5f) * (NS_TEX - 0.01f);
                v.v = (at[1] / half[1] * 0.5f + 0.5f) * (NS_TEX - 0.01f);
                ns_place(part, move, t, &v, tone, &ns_grid[j * 6U + i]);
            }
        /* The front wears the picture, and the back too where it shows when turned. */
        ns_fill(6U, 6U, face == 0U || (face == 1U && part->tex == 1U && part->w >= 24U) ? tex : 0, flat,
                part->w < 14U || (part->h < 10U && part->d < 10U) ? 0
                : ns_paint_of[face == 0U ? 0 : 1]);
    }
}

/* A drum along z (or a pole along y): a face, a rounded rim, a side. */
#define NS_SIDES 15U
static void ns_drum(const struct ns_part *part, const struct ns_move *move, u32 t,
                    const u32 *tex, u32 flat, u32 tone, int upright) {
    float r = part->bevel;
    float rx = part->w, ry = upright ? (float)part->d : (float)part->h;
    float half = upright ? (float)part->h : (float)part->d;
    if (r > half) r = half;
    if (r > rx) r = rx;
    /* Rings from the middle of one face to the middle of the other. */
    float radius[8] = {0, 1.0f - r / rx, 1.0f - r / rx * 0.3f, 1, 1, 1.0f - r / rx * 0.3f, 1.0f - r / rx, 0};
    float along[8] = {half, half, half - r * 0.3f, half - r, -half + r, -half + r * 0.3f, -half, -half};
    float out_r[8] = {0, 0, 0.71f, 1, 1, 0.71f, 0, 0};
    float out_a[8] = {1, 1, 0.71f, 0, 0, -0.71f, -1, -1};
    for (u32 j = 0U; j < 8U; j++)
        for (u32 i = 0U; i < NS_SIDES; i++) {
            u32 angle = i * 1024U / (NS_SIDES - 1U);
            float c = ns_cos(angle), s = ns_sin(angle);
            struct ns_point v;
            if (upright) {
                v.x = c * rx * radius[j], v.z = s * ry * radius[j], v.y = -along[j];
                v.nx = c * out_r[j], v.nz = s * out_r[j], v.ny = -out_a[j];
                v.u = (float)i / (NS_SIDES - 1U) * (NS_TEX - 0.01f);
                v.v = j < 3U ? 0 : j > 4U ? NS_TEX - 1 : (j == 3U ? 0 : NS_TEX - 1);
            } else {
                v.x = c * rx * radius[j], v.y = -s * ry * radius[j], v.z = along[j];
                v.nx = c * out_r[j], v.ny = -s * out_r[j], v.nz = out_a[j];
                v.u = (v.x / rx * 0.5f + 0.5f) * (NS_TEX - 0.01f);
                v.v = (v.y / ry * 0.5f + 0.5f) * (NS_TEX - 0.01f);
            }
            ns_place(part, move, t, &v, tone, &ns_grid[j * NS_SIDES + i]);
        }
    for (u32 j = 0U; j < 7U; j++) {
        const u32 *wear = upright ? (j == 3U ? tex : 0) : (j < 2U ? tex : 0);
        const u8 *grain = part->w >= 14U && j > 1U && j < 5U ? ns_paint_of[0] : 0;
        for (u32 i = 0U; i + 1U < NS_SIDES; i++) {
            const struct ns_vertex *a = &ns_grid[j * NS_SIDES + i], *b = a + 1, *c = a + NS_SIDES,
                                   *e = c + 1;
            /* Rings run from the near face back; wind so the outside shows. */
            if (upright) ns_triangle(a, e, b, wear, NS_TEX, flat, grain), ns_triangle(a, c, e, wear, NS_TEX, flat, grain);
            else ns_triangle(a, b, e, wear, NS_TEX, flat, grain), ns_triangle(a, e, c, wear, NS_TEX, flat, grain);
        }
    }
}

static void ns_ball(const struct ns_part *part, const struct ns_move *move, u32 t,
                    const u32 *tex, u32 flat, u32 tone) {
    for (u32 j = 0U; j < 13U; j++)
        for (u32 i = 0U; i < 21U; i++) {
            u32 lat = j * 512U / 12U, lon = i * 1024U / 20U;
            float y = -ns_cos(lat), ring = ns_sin(lat);
            float x = ns_cos(lon) * ring, z = -ns_sin(lon) * ring;
            float k = ns_unit(x * x / ((float)part->w * part->w) + y * y / ((float)part->h * part->h) +
                              z * z / ((float)part->d * part->d));
            struct ns_point v = {x * part->w, y * part->h, z * part->d, x / part->w * k,
                                 y / part->h * k, z / part->d * k,
                                 (float)i / 20.0f * (NS_TEX - 0.01f), (float)j / 12.0f * (NS_TEX - 0.01f)};
            ns_place(part, move, t, &v, tone, &ns_grid[j * 21U + i]);
        }
    ns_fill(21U, 13U, tex, flat, 0);
}

/* ---- modelled things (tools/nightjar/generate-models.py) ---- */

#define NS_MESH_MOST 2048
#define NS_MESH_HEAD (12 + 256 * 4)
#define NS_TEXTURE_BYTES(m) (128U * (m)[5])
static struct ns_vertex ns_mesh_vertex[NS_MESH_MOST];

static u32 ns_word(const u8 *p) { return (u32)p[0] | (u32)p[1] << 8; }
static float ns_fixed(const u8 *p) { return (float)(short)ns_word(p) * (1.0f / 64.0f); }

static void ns_mesh(const struct ns_thing *thing, u32 t) {
    const u8 *m = thing->mesh;
    const u32 *cover = thing->tex[0], *disc = thing->tex[1];
    u32 verts = ns_word(m), tris = ns_word(m + 2), poses = m[4], loop = ns_word(m + 6);
    if (verts > NS_MESH_MOST || !poses || !loop) return;
    u32 moving = ns_word(m + 8);
    const u8 *shift = m + NS_MESH_HEAD + NS_TEXTURE_BYTES(m), *uv = shift + poses * 2U, *tri = uv + verts * 4U;
    const u8 *pose = tri + tris * 6U;
    u32 place = (t % loop) * poses, from = place / loop, to = (from + 1U) % poses;
    /* A console steps through the frames of its display. A book, record
     * or tape has a fixed offset on a sheet of four by four prints. */
    int du = (signed char)shift[from * 2U] + (int)(thing->print & 3U) * 31;
    int dv = (signed char)shift[from * 2U + 1U] + (int)(thing->print >> 2 & 3U) * 31;
    float share = (float)(place % loop) / (float)loop;
    const u8 *start = from ? pose + (verts + (from - 1U) * moving) * 10U : pose;
    const u8 *end = to ? pose + (verts + (to - 1U) * moving) * 10U : pose;
    for (u32 i = 0U; i < verts; i++) {
        if (i == moving) start = end = pose;
        const u8 *a = start + i * 10U, *b = end + i * 10U;
        float at[3], n[3];
        for (int k = 0; k < 3; k++) {
            float one = ns_fixed(a + k * 2), two = ns_fixed(b + k * 2);
            at[k] = one + (two - one) * share;
            one = (float)(signed char)a[6 + k], two = (float)(signed char)b[6 + k];
            n[k] = (one + (two - one) * share) * (1.0f / 127.0f);
        }
        ns_rotate(&at[0], &at[1], &at[2], 0U, ns_view.yaw, 0U);
        ns_rotate(&n[0], &n[1], &n[2], 0U, ns_view.yaw, 0U);
        ns_rotate(&at[0], &at[1], &at[2], ns_view.pitch, 0U, 0U);
        ns_rotate(&n[0], &n[1], &n[2], ns_view.pitch, 0U, 0U);
        struct ns_vertex *out = &ns_mesh_vertex[i];
        ns_light(at[0], at[1], at[2], n[0], n[1], n[2], 0x20000000U, out);
        const u8 *st = uv + i * 4U;
        out->u = (float)st[0] + 0.5f, out->v = (float)st[1] + 0.5f;
        if (thing->shell && !st[2]) {
            out->r *= (float)(thing->shell >> 16) * (1.0f / 128.0f);
            out->g *= (float)(thing->shell >> 8 & 255U) * (1.0f / 128.0f);
            out->b *= (float)(thing->shell & 255U) * (1.0f / 128.0f);
        }
        /* A strip of reflected light travels across the enamel as it
         * turns. The fourth texture byte holds the finish of the surface. */
        if (st[3]) {
            float d = n[0] + .37f + .0018f * at[0] + .0008f * at[1];
            float hit = 1.0f - 49.0f * d * d;
            if (hit > 0.0f && n[2] > 0.0f) {
                float white = hit * hit * n[2] * (float)st[3];
                out->r += white * .34f;
                out->g += white * .38f;
                out->b += white * .45f;
                out->shine += white * .14f;
            }
        }
        if (st[2] == 2U || st[2] == 3U) { /* printed label, shaded without bleaching the picture */
            if (st[2] == 2U && thing->wide) out->u *= 2.0f;
            out->r = 184 + out->r * .28f;
            out->g = 184 + out->g * .28f;
            out->b = 184 + out->b * .28f;
            out->shine *= .32f;
        } else if (st[2] == 1U) {
            out->u += (float)du;
            out->v += (float)dv;
            out->r = out->g = out->b = 262.0f;
        }
    }
    ns_palette = (const u32 *)(m + 12);
    ns_index = m + NS_MESH_HEAD;
    ns_last_row = m[5] - 1;
    for (u32 i = 0U; i < tris; i++) {
        u32 a = ns_word(tri + i * 6U), b = ns_word(tri + i * 6U + 2U), c = ns_word(tri + i * 6U + 4U);
        if (a >= verts || b >= verts || c >= verts) continue;
        u32 surface = uv[a * 4U + 2U];
        ns_triangle(&ns_mesh_vertex[a], &ns_mesh_vertex[b], &ns_mesh_vertex[c],
                    surface == 2U ? cover : surface == 3U ? disc : 0,
                    thing->wide && surface == 2U ? 2 * NS_TEX : NS_TEX, 0U, 0);
    }
    ns_index = 0;
}

/* ---- the sprite ---- */

/* side pixels square, each the mean of four samples. A pixel is its colour
 * times how much of it is covered, with that cover in the top byte. t turns the
 * moving parts, size is how many pixels 128 units span. */
static void ns_render(const struct ns_thing *thing, u32 *sprite, int side, float size,
                      u32 yaw, u32 pitch, u32 t) {
    if (!ns_painted) ns_make_paint();
    ns_side = side * 2;
    if (ns_side > NS_MOST) return;
    for (int i = 0; i < ns_side * ns_side; i++) ns_colour[i] = 0U, ns_depth[i] = -1e9f;
    ns_view.cx = (float)ns_side * 0.5f, ns_view.cy = (float)ns_side * 0.5f;
    ns_view.scale = size / 64.0f;
    ns_view.yaw = yaw & 1023U, ns_view.pitch = pitch & 1023U;
    if (thing->mesh) {
        ns_view.scale *= 1.2f;
        ns_mesh(thing, t);
        goto average;
    }
    for (u32 k = 0U; k < 2U; k++) {
        const struct ns_piece *piece = &thing->piece[k];
        if (!piece->part) continue;
        ns_view.x = piece->x, ns_view.y = piece->y, ns_view.z = piece->z, ns_view.size = piece->scale;
        ns_view.turn = piece->turn & 1023U;
        for (const struct ns_part *part = piece->part; part->shape != NS_END; part++) {
            const struct ns_move *move = part->move ? &piece->move[part->move - 1U] : 0;
            const u32 *tex = part->tex && !(k == 1U) ? thing->tex[part->tex - 1U] : 0;
            u32 tone = part->tone & 0xffffffU ? part->tone : piece->own | (part->tone & 0xff000000U);
            u32 flat = tone & 0xffffffU;
            if (part->shape == NS_BOX) ns_box(part, move, t, tex, flat, tone);
            else if (part->shape == NS_BALL) ns_ball(part, move, t, tex, flat, tone);
            else ns_drum(part, move, t, tex, flat, tone, part->shape == NS_POLE);
        }
    }
average:
    /* A painted sample starts with 01 in the top byte, an empty one
     * with 00. Add the counts with green. The other two channels have
     * room for their sums between them. */
    for (int y = 0; y < side; y++) {
        const u32 *top = ns_colour + y * 2 * ns_side, *bottom = top + ns_side;
        for (int x = 0; x < side; x++) {
            u32 a = top[2 * x], b = top[2 * x + 1], c = bottom[2 * x], d = bottom[2 * x + 1];
            u32 rb = (a & 0xff00ffU) + (b & 0xff00ffU) + (c & 0xff00ffU) + (d & 0xff00ffU);
            u32 ag = a + b + c + d - rb;
            u32 alpha = (ag >> 24) * 255U / 4U;
            sprite[y * side + x] = alpha << 24 | (rb >> 2 & 0xff00ffU) | (ag >> 2 & 0x00ff00U);
        }
    }
}
