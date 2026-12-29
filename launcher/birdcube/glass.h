/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The glass shell. Coordinates run from -1 to 1, right, down and toward us.
 * Project the eight corners once. A wash of reflected light fills each front
 * pane, then the far edges, the contents, the near bevels and the lettering
 * are painted in that order. No depth buffer or stored animation. */

struct cube_vec { float x, y, z; };
struct cube_xy { float x, y; };
struct cube_pose {
    struct cube_vec x, y, z;
    float radius;
};
static float cube_abs(float a) { return a < 0.0f ? -a : a; }
static float cube_sat(float a) { return a < 0.0f ? 0.0f : a > 1.0f ? 1.0f : a; }

static struct cube_pose cube_pose_at(float yaw, float pitch, float roll, float radius) {
    float s = cube_sin(yaw), c = cube_cos(yaw), p = cube_sin(pitch), q = cube_cos(pitch);
    float a = cube_sin(roll), b = cube_cos(roll);
    struct cube_pose pose = {
        {b*c + a*p*s, a*c - b*p*s, -q*s},
        {-a*q, b*q, -p},
        {b*s - a*p*c, a*s + b*p*c, q*c}, radius
    };
    return pose;
}

static struct cube_vec cube_world(const struct cube_pose *pose, float x, float y, float z) {
    struct cube_vec r = {
        x * pose->x.x + y * pose->y.x + z * pose->z.x,
        x * pose->x.y + y * pose->y.y + z * pose->z.y,
        x * pose->x.z + y * pose->y.z + z * pose->z.z
    };
    return r;
}

static struct cube_xy cube_project(const struct cube_pose *pose, struct cube_vec p) {
    float scale = pose->radius * (CUBE_FAR - 1.0f) / (CUBE_FAR - p.z);
    return (struct cube_xy){CUBE_X + scale * p.x, CUBE_Y + scale * p.y};
}

static struct cube_xy cube_on(const struct cube_pose *pose, float x, float y) {
    return cube_project(pose, cube_world(pose, x, y, 1.0f));
}

/* Linear interpolation in three independent lanes, 8 fractional bits each.
 * Bias each difference before dividing by 16 so a borrow stays in its lane. */
#define CUBE_LANES ((1UL << 40) | (1UL << 20) | 1UL)
static inline u64 cube_step(u64 a, u64 b) {
    return (((b + 0x20008UL * CUBE_LANES - a) >> 4) & (0xffffUL * CUBE_LANES)) -
           0x2000UL * CUBE_LANES;
}
static inline u32 cube_rgb(u64 col) {
    return (u32)((col >> 8 & 255U) | (col >> 20 & 0xff00U) | (col >> 32 & 0xff0000U));
}

static float cube_pool(float x, float y) {
    float l = 1.0f - x*x - y*y;
    return l > 0.0f ? l*l : 0.0f;
}

static float cube_light_x, cube_light_y;

/* Broad lights move across the glass with its normal. Sample these only at
 * the corners of 16-pixel squares, even during a turn. */
static u64 cube_reflect(float x, float y, struct cube_vec n) {
    float head = n.z*n.z*n.z;
    float sx = 5.9f*n.x*head, sy = 4.6f*n.y*head;
    float through = cube_sat((1.0f - n.z)*3.6f);
    float sky = cube_pool((x + sx*.69f - .29f)*.55f, (y + sy*.77f + 1.20f)*.96f);
    float blue = cube_pool((x + sx*.95f + .18f)*.90f, (y + sy*.74f - 1.13f)*.92f);
    float mint = cube_pool((x + sx*1.02f - .33f)*.82f, (y + sy*.73f + .57f)*.94f);
    float amber = cube_pool((x - sx - .09f)*1.23f, (y + sy + .12f)*.69f);
    float bow = cube_pool(.84f*(x - n.x*1.8f), .64f*(y + .64f - n.y));
    float pearl = cube_pool(.80f*(x - n.x*1.7f - .27f), .62f*(y + .76f + n.y*.9f));
    /* The colored reflection on the far wall goes across the join
     * between panes. The white light only catches a turned pane. */
    float high = pearl * ((82.0f + 104.0f*n.x)*through + 26.0f);
    float leaf = bow*through;
    float violet = cube_pool((x+sx*.45f)*.84f, (y-1.09f)*.75f);
    float sea = cube_pool((x+sx*.88f-.87f)*.83f, (y+.20f)*.78f);
    float dusk = cube_pool((x-sx+.38f)*.81f, (y-.05f)*.90f);
    float silver = cube_pool((x-.32f)*.75f, (y+1.12f)*1.26f) * through;
    /* A second band crosses a pane obliquely while it turns. Passing
     * the same light in opposite directions shows two different colors. */
    float sweep = n.x + n.y;
    float flare = cube_pool((n.z-.91f)*12.6f, 0) *
                  cube_pool((x+.47f*y-sweep)*.75f, (y-.08f)*.64f);
    float far = cube_pool((n.z-.42f)*5.9f, y*.68f);
    float cobalt = flare*cube_sat(.5f + sweep*2.5f) + far;
    float jade = flare*cube_sat(.5f - sweep*2.5f);
    /* Outer and inner reflections share the light on the upper lip. */
    float lip = cube_pool((x+cube_light_x-.44f)*.92f, (y+.945f+n.y*.58f)*5.05f);
    high += 55*lip;
    float clear = cube_sat(n.z*2.0f-.64f);
    sea *= clear;
    dusk *= clear;
    float r = 3 + 65*sky + 9*blue + 13*mint + 23*amber + high + 37*leaf
                + 19*violet + 5*sea + 21*dusk + 58*silver + 45*cobalt + 38*jade;
    float g = 4 + 74*sky + 14*blue + 60*mint + 13*amber + high + 65*leaf
                + 18*violet + 24*sea + 11*dusk + 62*silver + 48*cobalt + 97*jade;
    float b = 8 + 73*sky + 51*blue + 53*mint + 3*amber + high + 10*leaf
                + 38*violet + 23*sea + 5*dusk + 66*silver + 102*cobalt + 70*jade;
    /* The rear pane is seen through a second thickness of glass. Its
     * opening slides behind the rim as the viewing direction changes.
     * The warm and blue pools stay on that pane, the light on the lip
     * is reflected from the front. */
    float u = x + n.x*1.43f, v = y + n.y*1.43f;
    float recess = cube_sat((.97f-cube_abs(u))*4.2f)*cube_sat((.99f-cube_abs(v))*4.1f);
    float transmission = 1.0f - cube_sat((n.z-.74f)*4.1f)*(.72f-.58f*recess);
    float top = cube_pool((u-.36f)*.68f, (v+.80f)*1.53f)*clear;
    float bevel = cube_pool((u-.83f)*8.8f, (v+.29f)*1.08f)*clear;
    transmission *= 1.0f-.29f*bevel;
    float floor = cube_pool((u+.29f)*1.45f, (v-1.04f)*1.08f)*clear;
    float bounce = cube_pool((u-.75f)*1.27f, (v-.76f)*.85f)*clear;
    r = r*transmission + top*24 + floor*24 + bounce*5 + lip*12;
    g = g*transmission + top*19 + floor*21 + bounce*33 + lip*14;
    b = b*transmission + top*13 + floor*30 + bounce*34 + lip*18;
    return ((u64)(r < 255 ? r * 256 + 128 : 65408) << 40) |
           ((u64)(g < 255 ? g * 256 + 128 : 65408) << 20) |
           (u64)(b < 255 ? b * 256 + 128 : 65408);
}

/* The span of a convex polygon at pixel centers, in either winding. */
static int cube_span(const struct cube_xy *corner, int count, float y, int *start, int *end) {
    float left = CW, right = 0.0f;
    struct cube_xy a = corner[count - 1];
    for (int k = 0; k < count; k++) {
        struct cube_xy b = corner[k];
        if ((a.y <= y) != (b.y <= y)) {
            float x = a.x + (b.x - a.x) * ((y - a.y) / (b.y - a.y));
            if (x < left) left = x;
            if (x > right) right = x;
        }
        a = b;
    }
    *start = left < 0 ? 0 : (int)(left + .5f);
    *end = right > CW ? CW : (int)(right + .5f);
    return *end > *start;
}

static void cube_quad(struct cube_xy *p, u32 tone, u32 alpha) {
    int top = CH, end = 0;
    for (int k = 0; k < 4; k++) {
        int y = (int)(p[k].y+.5f);
        if (y < top) top = y;
        if (y > end) end = y;
    }
    if (end > CH) end = CH;
    /* One multiplication of the tint for the entire pane. Red and blue
     * are the low bytes, green and unused space are the high bytes. */
    typedef u16 lanes __attribute__((vector_size(16), aligned(4), may_alias));
    u16 keep = (u16)(256U-alpha);
    u16 b = (u16)((tone & 255U)*alpha), r = (u16)((tone >> 16)*alpha);
    u16 g = (u16)(((tone >> 8) & 255U)*alpha);
    lanes low = {b,r,b,r,b,r,b,r}, high = {g,0,g,0,g,0,g,0};
    for (int y = top < 0 ? 0 : top; y < end; y++) {
        int x, stop;
        if (!cube_span(p, 4, y+.5f, &x, &stop)) continue;
        u32 *row = cube_back + y*CW;
        if (alpha == 256U) {
            for (; x < stop; x++) row[x] = tone;
            continue;
        }
        for (; x+3 < stop; x += 4) {
            lanes *to = (lanes *)(row+x);
            lanes a = (*to & 255U)*keep + low;
            lanes c = (*to >> 8)*keep + high;
            *to = (a >> 8) | (c & 0xff00U);
        }
        for (; x < stop; x++) row[x] = cube_mix(row[x], tone, alpha);
    }
}

static void cube_pane(const struct cube_xy *p, struct cube_vec n, float radius) {
    u64 grid[2][CW/16 + 2];
    float xmin = CW, xmax = 0.0f, ymin = CH, ymax = 0.0f;
    for (int k = 0; k < 4; k++) {
        if (p[k].x < xmin) xmin = p[k].x;
        if (p[k].x > xmax) xmax = p[k].x;
        if (p[k].y < ymin) ymin = p[k].y;
        if (p[k].y > ymax) ymax = p[k].y;
    }
    int x0 = xmin < 0 ? 0 : (int)xmin / 16;
    int x1 = xmax > CW ? CW/16 : (int)xmax / 16 + 1;
    int y0 = ymin < 0 ? 0 : (int)ymin & ~15;
    int y1 = ymax > CH ? CH : (int)ymax + 1;
    float inv = 1.0f / radius;
    for (int y = y0; y < y1; y++) {
        int upper = (y >> 4) & 1;
        if (!(y & 15))
            for (int i = y == y0 ? 0 : 1; i < 2; i++)
                for (int u = x0; u <= x1; u++)
                    grid[upper ^ i][u] = cube_reflect((u*16 + .5f - CUBE_X)*inv,
                                                        (y + i*16 + .5f - CUBE_Y)*inv, n);
        int x, end;
        if (!cube_span(p, 4, y + .5f, &x, &end)) continue;
        u32 *to = cube_back + y * CW;
        int col = x >> 4;
        u64 v = (u64)(y & 15);
        u64 a = grid[upper][col];
        a += cube_step(a, grid[upper ^ 1][col]) * v;
        while (x < end) {
            col++;
            u64 b = grid[upper][col];
            b += cube_step(b, grid[upper ^ 1][col]) * v;
            u64 step = cube_step(a, b), pixel = a + (u64)(x & 15) * step;
            int stop = col * 16 < end ? col * 16 : end;
            for (; x + 3 < stop; x += 4) {
                to[x] = cube_rgb(pixel), to[x+1] = cube_rgb(pixel + step);
                to[x+2] = cube_rgb(pixel + 2*step), to[x+3] = cube_rgb(pixel + 3*step);
                pixel += 4*step;
            }
            for (; x < stop; x++, pixel += step) to[x] = cube_rgb(pixel);
            a = b;
        }
    }
}

/* A polished edge seen across its thickness. Dark internal reflection, a
 * narrow white light, then a second, colored image on the inner bevel.
 * Filter the profile once, at a quarter of a pixel even on the near edge. */
struct cube_sample { u32 dark, light, alpha; };
static struct cube_sample cube_glass[64];
/* The same bevel profile runs along all twelve edges. Interpolate its
 * light here so a moving edge needs just one blend per pixel. */
static u32 cube_bands[65][64];

static void cube_polish(void) {
    static const struct cube_sample band[] = {
        {0x030617,0x454765,0},   {0x09102b,0x78869a,24},  {0x171d38,0x9ba8ba,72},
        {0x1b3d42,0xe0eeea,128}, {0x0f2d35,0xfaffff,203}, {0x091725,0xb9c8da,161},
        {0x02050f,0x34415b,142}, {0x050a14,0x1e2132,190}, {0x030714,0x121226,175},
        {0x111748,0x3f425e,156}, {0x1e306f,0x8e96a8,110}, {0x493450,0xb2a59f,82},
        {0x564627,0xababaa,65},  {0x2e4a31,0xafc9bf,50},  {0x1a3150,0xb3c8e1,37},
        {0x12183a,0xc7c6ce,18},  {0x060616,0x918b97,0}
    };
    if (cube_glass[4].alpha) return;
    for (int i = 0; i < 64; i++) {
        const struct cube_sample *a = &band[i >> 2], *b = a+1;
        u32 f = (u32)(i & 3)*64U + 32;
        cube_glass[i] = (struct cube_sample){cube_mix(a->dark, b->dark, f),
                                              cube_mix(a->light, b->light, f),
                                              (a->alpha*(256-f) + b->alpha*f) >> 8};
        const struct cube_sample *s = &cube_glass[i];
        for (u32 j = 0; j <= 64; j++)
            cube_bands[j][i] = cube_mix(s->dark, s->light, j*4U) | (s->alpha << 24);
    }
}

static float cube_glint(float x, float y) {
    x += cube_light_x;
    y += cube_light_y;
    return cube_sat(.022f + 1.04f*cube_pool((x - .73f)*1.32f, (y + .89f)*.94f)
                          + .20f*cube_pool((x + .95f)*1.08f, (y + .75f)*1.63f)
                          + .87f*cube_pool((x - .97f)*2.4f, (y + .25f)*1.03f)
                          + .27f*cube_pool((x - .89f)*1.72f, (y - .81f)*2.94f)
                          + .15f*cube_pool((x + .54f)*2.08f, (y - .92f)*2.47f));
}

/* Nonnegative squared distances. The freestanding menu has no libm. */
static inline float cube_sqrt(float x) {
#ifdef __aarch64__
    float root;
    __asm__("fsqrt %s0, %s1" : "=w"(root) : "w"(x));
    return root;
#else
    return __builtin_sqrtf(x);
#endif
}

static void cube_edge(struct cube_xy a, struct cube_xy b, float radius, int front, int outline) {
    int vertical = cube_abs(a.y - b.y) > cube_abs(a.x - b.x);
    float x0 = vertical ? a.y : a.x, y0 = vertical ? a.x : a.y;
    float x1 = vertical ? b.y : b.x, y1 = vertical ? b.x : b.y;
    if (x0 > x1) {
        float temp = x0;
        x0 = x1, x1 = temp, temp = y0, y0 = y1, y1 = temp;
    }
    if (x1 - x0 < .8f) return;
    int along = vertical ? CH : CW, across = vertical ? CW : CH;
    int step = vertical ? 1 : CW, stride = vertical ? CW : 1;
    int start = x0 < 0 ? 0 : (int)(x0 + .5f), end = x1 > along ? along : (int)(x1 + .5f);
    float slope = (y1 - y0) / (x1 - x0);
    float width = radius * (front ? .097f : .062f) * cube_sqrt(1.0f + slope*slope);
    if (!outline && width > (x1-x0)*.21f) width = (x1-x0)*.21f;
    if (width < .85f) width = .85f;
    int reverse = (y0 + y1) * .5f > (vertical ? CUBE_X : CUBE_Y);
    int delta = (int)((reverse ? -8192.0f : 8192.0f) / width);
    float inv = 1.0f/radius;
    for (int x = start; x < end; x++) {
        float y = y0 + (x + .5f - x0) * slope;
        float rx = ((vertical ? y : x) - CUBE_X) * inv;
        float ry = ((vertical ? x : y) - CUBE_Y) * inv;
        u32 light = (u32)(cube_glint(rx, ry) * (front ? 64.0f : 36.0f) + .5f);
        /* Let the wall show through between the lights. Across the
         * middle of a turn, the near edge crosses two bright panes. */
        float rim = outline ? 1.0f : cube_sat(cube_abs(vertical ? rx : ry)*1.7f);
        float highlight = cube_sat(light*.027f);
        u32 opacity = (u32)((front ? 256 : 116)*(.42f+.58f*rim)*
                            (.64f+.36f*highlight));
        const u32 *band = cube_bands[light];
        int first = (int)(y - width), last = (int)(y + width);
        if (first < 0) first = 0;
        if (last >= across) last = across - 1;
        int f = 8192 + (int)((first + .5f - y) * delta);
        for (int j = first; j <= last; j++, f += delta) {
            if ((u32)f >= 16384U) continue;
            u32 c = band[f >> 8];
            u32 alpha = (c >> 24)*opacity >> 8;
            u32 *where = cube_back + x*stride + j*step;
            *where = cube_mix(*where, c, alpha);
        }
    }
}

/* Reflections at a junction inside the outline. */
static void cube_corner(struct cube_xy p, float radius, int front) {
    float w = radius * (front ? .109f : .067f);
    float inv = 1.0f/w;
    float side = p.x < CUBE_X ? 1.0f : -1.0f;
    float top_side = p.y < CUBE_Y ? 1.0f : -1.0f;
    float light = cube_glint((p.x-CUBE_X)/radius, (p.y-CUBE_Y)/radius);
    int left = (int)(p.x-w), end = (int)(p.x+w);
    int top = (int)(p.y-w), bottom = (int)(p.y+w);
    if (left < 0) left = 0;
    if (top < 0) top = 0;
    if (end >= CW) end = CW-1;
    if (bottom >= CH) bottom = CH-1;
    for (int j = top; j <= bottom; j++) {
        float y = (j+.5f-p.y)*inv;
        for (int i = left; i <= end; i++) {
            float x = (i+.5f-p.x)*inv;
            float d = x*x + y*y;
            if (d >= 1) continue;
            float u = x*side, v = y*top_side;
            float edge = u < v ? u : v;
            if (u < 0 && v < 0) edge = -(.16f + d*(1.52f - .56f*d));
            int at = (int)(32.0f + edge*32.0f);
            const struct cube_sample *s = &cube_glass[at < 0 ? 0 : at > 63 ? 63 : at];
            float shine = .90f*cube_pool((x+.12f)*3.1f, (y+.46f)*3.6f);
            float a = cube_sat((1.0f-d)*2.4f)*(front ? 1.0f : .39f);
            u32 l = (u32)(light * (front ? 186 : 102));
            u32 c = cube_mix(s->dark, s->light, l);
            u32 *to = cube_back + j*CW + i;
            *to = cube_mix(*to, cube_mix(c, 0xe9eff5U, (u32)(shine*(70 + 167*light))),
                           (u32)(a*s->alpha));
        }
    }
}

struct cube_shell {
    struct cube_xy points[8];
    float depth[8];
    u32 near;
};

/* Look through the four walls around the pane facing us. Each connects
 * an edge on the front to its mate on the far side. The highlight on
 * the inside is displaced by the depth of the glass, and vanishes with
 * the wall as it turns edge on. */
static void cube_walls(const struct cube_shell *shell, const u8 *face, int axis,
                       float facing, float radius) {
    float amount = cube_sat((facing-.765f)*5.35f);
    if (!amount) return;
    for (int k = 0; k < 4; k++) {
        int a = face[k], b = face[(k+1)&3];
        struct cube_xy p = shell->points[a], q = shell->points[b];
        struct cube_xy r = shell->points[b^axis], s = shell->points[a^axis];
        float x = ((p.x+q.x)*.5f-CUBE_X)/radius;
        float y = ((p.y+q.y)*.5f-CUBE_Y)/radius;
        float width = cube_abs((q.x-p.x)*(s.y-p.y) - (q.y-p.y)*(s.x-p.x));
        float light = cube_glint(x, y);
        float side = cube_sat((-y+.43f*x)*.95f);
        float strength = amount*cube_sat(width/(radius*radius*.19f));
        if (strength < .02f) continue;
        u32 shade = cube_mix(0x00000aU, 0x255053U, (u32)(light*233.0f));
        struct cube_xy wall[4] = {p,q,r,s};
        cube_quad(wall, shade, (u32)(strength*(161.0f-86.0f*side)));
        /* A reflection out of focus. Its three bands overlap, with
         * different widths at opposite ends of a receding wall. */
        u32 reflection = cube_mix(0x12277dU, 0xc7d2cfU, (u32)(light*243.0f));
        u32 alpha = (u32)(strength*(10.0f+12.0f*side));
        for (int pass = 0; pass < 3 && alpha; pass++) {
            for (int j = 0; j < 4; j++) {
                int left = j == 0 || j == 3;
                struct cube_xy u = left ? p : q, v = left ? s : r;
                float breadth = (.244f - pass*.085f)*(left ? .72f : 1.0f);
                float t = (left ? .40f : .49f) + (j < 2 ? -breadth : breadth);
                wall[j] = (struct cube_xy){u.x + (v.x-u.x)*t, u.y + (v.y-u.y)*t};
            }
            cube_quad(wall, reflection, alpha);
        }
    }
}

static void cube_shell(struct cube_shell *shell, const struct cube_pose *pose) {
    static const u8 faces[6][4] = {{1,5,7,3}, {4,0,2,6}, {2,3,7,6}, {4,5,1,0},
                                   {0,1,3,2}, {5,4,6,7}};
    struct cube_vec axes[3] = {pose->x, pose->y, pose->z};
    cube_polish();
    shell->near = 0U;
    /* The reflection travels continuously through a quarter turn, even
     * where the front and side exchange names. */
    cube_light_x = cube_light_y = 0;
    for (int i = 0; i < 3; i++) {
        float z = axes[i].z;
        cube_light_x += axes[i].x*z*z*z*2.45f;
        cube_light_y += axes[i].y*z*z*z*1.52f;
    }
    for (int k = 0; k < 8; k++) {
        struct cube_vec p = cube_world(pose, k & 1 ? .917f : -.917f,
                                       k & 2 ? .917f : -.917f, k & 4 ? -.917f : .917f);
        shell->points[k] = cube_project(pose, p);
        shell->depth[k] = .70f + .3f*cube_sat((p.z+1.0f)*.56f);
    }
    int front = 0;
    float facing = 0;
    for (int i = 0; i < 6; i++) {
        struct cube_vec n = axes[i / 2];
        if (i & 1) n.x = -n.x, n.y = -n.y, n.z = -n.z;
        if (n.z <= .917f / CUBE_FAR) continue;
        shell->near |= 1U << i;
        if (n.z > facing) facing = n.z, front = i;
        struct cube_xy p[4];
        for (int j = 0; j < 4; j++) p[j] = shell->points[faces[i][j]];
        cube_pane(p, n, pose->radius);
    }
    cube_walls(shell, faces[front], 1 << (front/2), facing, pose->radius);
}

/* At the silhouette the two edge strips must meet on a common circle.
 * Follow their actual projected directions, including during the tumble.
 * A pixel beyond both endpoints is on the arc. On either straight run
 * the perpendicular distance takes over at the tangent. */
static void cube_round(struct cube_xy p, struct cube_xy a, struct cube_xy b, float radius) {
    float w = radius*.097f;
    if (w < 1) return;
    a.x -= p.x, a.y -= p.y;
    b.x -= p.x, b.y -= p.y;
    float aa = a.x*a.x + a.y*a.y, bb = b.x*b.x + b.y*b.y;
    if (aa < .001f || bb < .001f) return;
    float sa = 1.0f/cube_sqrt(aa), sb = 1.0f/cube_sqrt(bb);
    a.x *= sa, a.y *= sa, b.x *= sb, b.y *= sb;
    float sign = a.x*b.y > a.y*b.x ? 1.0f : -1.0f;
    /* Inset the center along the angle bisector. The inner and outer
     * highlights now both have a radius and meet the runs tangentially. */
    float inset = .69f;
    float spread = 1.0f - (a.x*b.x+a.y*b.y);
    float miter = inset/(spread < .5f ? .5f : spread);
    float bend = cube_sat((2.0f-spread)*1.5f);
    float ox = sign*(a.y-b.y)*miter, oy = sign*(b.x-a.x)*miter;
    float inv = 1.0f/w;
    float light = cube_glint((p.x-CUBE_X)/radius, (p.y-CUBE_Y)/radius);
    float opacity = .64f+.36f*cube_sat(light*1.73f);
    const u32 *band = cube_bands[(u32)(64*light+.5f)];
    int left = (int)(p.x-1.55f*w), right = (int)(p.x+1.55f*w);
    if (left < 0) left = 0;
    if (right >= CW) right = CW-1;
    for (int j = (int)(p.y-1.55f*w); j <= (int)(p.y+1.55f*w); j++) {
        if ((u32)j >= CH) continue;
        float y = (j+.5f-p.y)*inv;
        for (int i = left; i <= right; i++) {
            float x = (i+.5f-p.x)*inv, r2 = x*x+y*y;
            if (r2 >= 2.4f) continue;
            float da = sign*(a.y*x-a.x*y), db = sign*(b.x*y-b.y*x);
            float d = da > db ? da : db;
            float u = x+ox, v = y+oy;
            if (a.x*u+a.y*v < 0 && b.x*u+b.y*v < 0)
                d = cube_sqrt(u*u+v*v) - inset;
            if (d < -.48f) continue;
            u32 *pixel = cube_back+j*CW+i;
            float blend = cube_sat((2.4f-r2)*1.1f)*cube_sat((d+.42f*bend)*6.0f);
            u32 c = d >= 1 ? 0 : band[(int)(32.0f - d*32.0f)];
            u32 tone = cube_mix(0, c, (u32)((c >> 24)*opacity));
            /* The same band continues around the bend. Its brightness
             * follows the radius alone, with no seam at the bisector. */
            *pixel = cube_mix(*pixel, tone, (u32)(blend*256));
        }
    }
}

static void cube_edges(const struct cube_shell *shell, float radius, int front) {
    for (u32 j = 0; j < 8; j++) {
        u32 mask = (j & 1 ? 1U : 2U) | (j & 2 ? 4U : 8U) | (j & 4 ? 32U : 16U);
        for (u32 i = 0; i < 3; i++) {
            if (j & (1U << i)) continue;
            u32 shared = mask & ~(3U << (2*i));
            if (!!(shared & shell->near) == front) {
                u32 end = j | (1U << i);
                u32 visible = shared & shell->near;
                int outline = visible && !(visible & (visible-1));
                float reach = outline ? 1.0f :
                              (shell->depth[j] + shell->depth[end])*.5f;
                cube_edge(shell->points[j], shell->points[end], radius*reach, front, outline);
            }
        }
    }
    for (u32 j = 0; j < 8; j++) {
        u32 mask = (j & 1 ? 1U : 2U) | (j & 2 ? 4U : 8U) | (j & 4 ? 32U : 16U);
        if (!!(mask & shell->near) != front) continue;
        struct cube_xy ends[3];
        int n = 0;
        for (int i = 0; i < 3; i++) {
            u32 visible = mask & shell->near & ~(3U << (2*i));
            if (visible && !(visible & (visible-1))) ends[n++] = shell->points[j ^ (1U << i)];
        }
        if (n == 2) cube_round(shell->points[j], ends[0], ends[1], radius);
        else cube_corner(shell->points[j], radius*shell->depth[j], front);
    }
}
