/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The first tile carries its four neighbors. Every other tile has a lit
 * miniature suspended inside the glass. Home itself stays in card order. */

struct cube_look { u32 tone; };
static struct cube_look cube_look_of(u32 node) {
    static const u32 light[] = {
        0x6c9bffU, 0xc258ffU, 0xba37f6U, 0x3a67ffU, 0x5fe0f0U,
        0xff88c7U, 0x7385ffU, 0xffbc13U, 0x82eb73U, 0xff6757U,
        0xffd226U, 0x7594ffU
    };
    return (struct cube_look){light[node < sizeof(light)/sizeof(light[0]) ? node : 0U]};
}

struct cube_word {
    u32 width;
    u8 mask[36][256];
};
struct cube_face {
    u32 says, node;
    int hub, clock, settings;
    u8 neighbor[5];
    struct cube_word label[5];
};
static struct cube_face cube_faces[2];
static struct cube_face *cube_face = cube_faces, *cube_from = cube_faces + 1;
static u64 cube_face_at;
#include "clock.h"
static struct cube_date cube_today;

/* Only the clock and the tiny covers need anything from the card. This
 * check runs on a frame already due for one of them, never on a timer of
 * its own. A missing marker leaves an ordinary face and plain blocks. */
static int cube_assets_ready(u64 now) {
    static int ready;
    static u64 check;
    if (!ready && storage_ready && now >= check) {
        long fd = fixed_open("/run/bird/application-contract-ready", O_RDONLY);
        if (fd >= 0) sys_close((int)fd), ready = 1;
        check = now + 200U;
    }
    return ready;
}

/* A small strip per line instead of two full-size face textures. Keep a
 * transparent pixel all around, for bilinear sampling. */
static void cube_write(struct cube_word *word, const char *name) {
    char title[72];
    const char *text = cube_title(name, title, sizeof(title));
    int width = cube_width(&cube_big, text);
    if (width > 246) width = 246;
    word->width = (u32)width + 6U;
    for (int y = 0; y < 36; y++)
        for (int x = 0; x < width + 6; x++) word->mask[y][x] = 0;
    if (cube_coded(text)) {
        volatile u8 *display = fb;
        fb = (volatile u8 *)cube_back;
        cube_fill(0, 0, 252, 36, 0U, 256U);
        draw_text_limited(3, 8, text, 3, 0xffffffU, 13U);
        fb = display;
        word->width = (u32)string_length(text) > 13 ? 240U : 6U + (u32)string_length(text)*18U;
        for (int y = 0; y < 36; y++)
            for (int x = 0; x < 252; x++)
                word->mask[y][x] = (u8)cube_back[y * CW + x];
        return;
    }
    int pen = 3;
    while (*text) {
        const struct wb_glyph *g = cube_next_glyph(&cube_big, &text);
        if (pen + g->advance > width + 3) break;
        const u8 *bits = cube_big.bits + g->at;
        for (int y = 0; y < g->height; y++) {
            int row = 18 - WB_BIG_MIDDLE + g->top + y;
            if (row < 1 || row >= 34) continue;
            for (int x = 0; x < g->width; x++) {
                int col = pen + x + g->left;
                if (col < 1 || col >= 253) continue;
                u8 a = bits[y*g->width + x], *p = word->mask[row] + col;
                if (a > *p) *p = a;
                if (a > p[1]) p[1] = a;
                if (a > word->mask[row+1][col]) word->mask[row+1][col] = a;
            }
        }
        pen += g->advance;
    }
}

/* A small penumbra in the mask, computed only when the face changes. */
static void cube_soften(struct cube_word *word) {
    for (int y = 1; y < 35; y++) {
        u8 *p = word->mask[y];
        u32 last = p[0];
        for (u32 x = 1; x+1 < word->width; x++) {
            u32 here = p[x];
            p[x] = (u8)((last + 3*here + p[x+1] + 2)/5);
            last = here;
        }
    }
    for (u32 x = 1; x+1 < word->width; x++) {
        u32 last = word->mask[0][x];
        for (int y = 1; y < 35; y++) {
            u32 here = word->mask[y][x];
            word->mask[y][x] = (u8)((last + 3*here + word->mask[y+1][x] + 2)/5);
            last = here;
        }
    }
}

static void cube_paint(const u8 *row, u32 count, u32 at) {
    cube_face->says = cube_signature(row, count, at);
    cube_face->node = count ? row[at] : 0U;
    cube_face->clock = cube_face->settings = 0;
    cube_face->hub = !at && count > 2U;
    if (!count) return;
    if (!cube_face->hub) cube_write(cube_face->label, menu_node[row[at]].label);
    if (!cube_face->hub) cube_soften(cube_face->label);
    if (!cube_face->hub && cube_face->node == MENU_NODE_MANAGE &&
        language < menu_setting[SETTING_LANGUAGE].count && bar_battery_percent() &&
        battery_percent >= 0 && battery_percent <= 100) {
        char percent[12];
        append_text(percent, append_number(percent, 0U, (u32)battery_percent), "%");
        cube_write(cube_face->label+1, menu_node[MENU_NODE_MANAGE_SYSTEM_LANGUAGE].label);
        cube_write(cube_face->label+2, menu_language_choice[language].label);
        cube_write(cube_face->label+3, menu_node[MENU_NODE_MANAGE_APPEARANCE_TOPBAR_BATTERY].label);
        cube_write(cube_face->label+4, percent);
        cube_face->settings = 1;
        return;
    }
    for (int dir = CUBE_TURN_LEFT; dir <= CUBE_TURN_DOWN; dir++) {
        u32 next = cube_neighbour(at, count, dir);
        cube_face->neighbor[dir] = row[next];
        struct cube_word *line = &cube_face->label[dir];
        if (next == at) line->width = 0;
        else cube_write(line, menu_node[row[next]].label);
        if (cube_face->hub) cube_soften(line);
    }
}

static u32 cube_two_digits(char *text, u32 at, u32 value) {
    if (value < 10U) text[at++] = '0';
    return append_number(text, at, value);
}

/* Called only from the sway, after the first frame of a press. The strips
 * give the time at this visit. Like the glass, they rest after a minute. */
static void cube_tick(u64 now) {
    static long second;
    static u64 next;
    if (cube_face->hub || cube_face->node != MENU_NODE_RECENT || !bar_clock() ||
        !cube_assets_ready(now)) return;
    cube_read_clock();
    if (cube_face->clock && now < next) return;
    long utc = cube_seconds();
    next = now + 250U;
    if (utc < 86400 || (cube_face->clock && utc == second)) return;
    second = utc;
    cube_today = cube_date_of(utc + cube_offset(utc));
    char label[32];
    u32 n = append_number(label, 0, cube_today.year);
    label[n++] = '-';
    n = cube_two_digits(label, n, cube_today.month);
    label[n++] = '-';
    cube_two_digits(label, n, cube_today.day);
    cube_write(&cube_face->label[1], label);
    u32 hour = cube_today.hour;
    if (cube_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    n = cube_clock.twelve ? append_number(label, 0, hour) : cube_two_digits(label, 0, hour);
    label[n++] = ':';
    n = cube_two_digits(label, n, cube_today.minute);
    label[n++] = ':';
    n = cube_two_digits(label, n, (u32)(utc%60L));
    if (cube_clock.twelve) append_text(label, n, cube_today.hour < 12U ? " AM" : " PM");
    cube_write(&cube_face->label[2], label);
    cube_face->clock = 1;
}

/* Project the two axes of a short inscription onto its pane. Only the strips
 * with type on them need a filtered sample. Keep all coverage subpixel as
 * a fraction of a degree is visible while the cube rocks. */
static void cube_label(const struct cube_pose *pose, const struct cube_word *word,
                       float x, float y, int vertical, float scale, u32 alpha) {
    if (!alpha || !word->width) return;
    float half = word->width * .5f;
    if (scale * half > .72f) scale = .72f / half;
    float dx = vertical ? 0 : scale, dy = vertical ? vertical*scale : 0;
    /* The big words float between the two panes. Smaller captions stay
     * with the strips, so they never slide off a button during a turn. */
    float z = (vertical || cube_abs(y) > .70f) ? .61f : 1.0f;
    struct cube_xy mid = cube_project(pose, cube_world(pose, x, y, z));
    struct cube_xy p = cube_project(pose, cube_world(pose, x+dx, y+dy, z));
    struct cube_xy q = cube_project(pose, cube_world(pose, x-dy, y+dx, z));
    float ax = p.x - mid.x, ay = p.y - mid.y, bx = q.x - mid.x, by = q.y - mid.y;
    float det = ax*by - ay*bx;
    if (det < .035f) return;
    float ix = 256.0f / det;
    int du = (int)(by * ix + (by > 0 ? .5f : -.5f));
    int dv = (int)(-ay * ix + (ay < 0 ? .5f : -.5f));
    float hx = cube_abs(ax)*half + cube_abs(bx)*18 + 1;
    float hy = cube_abs(ay)*half + cube_abs(by)*18 + 1;
    int left = (int)(mid.x - hx), right = (int)(mid.x + hx) + 1;
    int top = (int)(mid.y - hy), end = (int)(mid.y + hy) + 1;
    if (left < 0) left = 0;
    if (right > CW) right = CW;
    if (top < 0) top = 0;
    if (end > CH) end = CH;
    for (int j = top; j < end; j++) {
        float ry = j + .5f - mid.y, rx = left + .5f - mid.x;
        int u = (int)((rx*by - ry*bx)*ix + half*256.0f);
        int v = (int)((ry*ax - rx*ay)*ix + 4608.0f);
        for (int i = left; i < right; i++, u += du, v += dv) {
            if ((u32)u >= (word->width-1U)*256U || (u32)v >= 35U*256U) continue;
            const u8 *r = &word->mask[v >> 8][u >> 8], *s = &word->mask[(v >> 8)+1][u >> 8];
            u32 a = (u32)u & 255U, b = (u32)v & 255U;
            u32 lo = r[0]*(256U-a) + r[1]*a, hi = s[0]*(256U-a) + s[1]*a;
            u32 coverage = (lo*(256U-b) + hi*b) >> 16;
            if (coverage) {
                u32 *dst = cube_back + CW*j + i;
                coverage = (coverage*(248U + (coverage*8U >> 8))*alpha) >> 16;
                if (i+1 < CW && j+1 < CH)
                    dst[CW+1] = cube_mix(dst[CW+1], 0x01020dU, coverage*52U >> 8);
                *dst = cube_mix(*dst, 0xf8fafcU, coverage);
            }
        }
    }
}

/* The frosted strips sit just inside the front surface. */
/* A row near a slanted strip's top or bottom sees only part of its
 * height. Two samples on the slopes, one fill across the shared span. */
static void cube_frost(struct cube_xy *p, u32 tone, u32 alpha) {
    float lo = p[0].y, hi = p[0].y;
    for (int i = 1; i < 4; i++) {
        if (p[i].y < lo) lo = p[i].y;
        if (p[i].y > hi) hi = p[i].y;
    }
    for (int y = (int)lo; y < hi; y++) {
        int a, b, c, d;
        int upper = cube_span(p, 4, y+.23f, &a, &b);
        int lower = cube_span(p, 4, y+.77f, &c, &d);
        if (!upper || !lower || a >= d || c >= b) {
            if (upper) cube_fill(a, y, b-a, 1, tone, alpha/2U);
            if (lower) cube_fill(c, y, d-c, 1, tone, alpha/2U);
            continue;
        }
        int l = a > c ? a : c, r = b < d ? b : d;
        if (a != c) cube_fill(a+c-l, y, 2*l-a-c, 1, tone, alpha/2U);
        cube_fill(l, y, r-l, 1, tone, alpha);
        if (b != d) cube_fill(r, y, b+d-2*r, 1, tone, alpha/2U);
    }
}

static void cube_strip(const struct cube_pose *pose, float y, u32 alpha) {
    struct cube_xy p[4] = {cube_on(pose, -.83f, y-.144f), cube_on(pose, .83f, y-.144f),
                            cube_on(pose, .83f, y+.144f), cube_on(pose, -.83f, y+.144f)};
    cube_frost(p, 0xe1dfeaU, alpha*47U >> 8);
}

static void cube_pointer(const struct cube_pose *pose, float x, float y, int dir, u32 a) {
    float dx = dir == CUBE_TURN_LEFT ? -.037f : dir == CUBE_TURN_RIGHT ? .037f : 0;
    float dy = dir == CUBE_TURN_UP ? -.037f : dir == CUBE_TURN_DOWN ? .037f : 0;
    struct cube_xy p[4] = {cube_on(pose, x+dx, y+dy), cube_on(pose, x-dx-dy, y-dy+dx),
                            cube_on(pose, x-dx+dy, y-dy-dx), cube_on(pose, x+dx, y+dy)};
    cube_quad(p, 0xd7e0f2U, a);
}

static void cube_directions(const struct cube_pose *pose, const struct cube_face *face,
                            float y, int dir, u32 a) {
    const struct cube_word *words = face->label;
    if (!a || (!words[dir].width && !words[dir+1].width)) return;
    cube_strip(pose, y, a);
    if (!face->settings && face->neighbor[dir] == face->neighbor[dir+1]) {
        cube_pointer(pose, -.743f, y, dir, a);
        cube_pointer(pose, .743f, y, dir+1, a);
        cube_label(pose, words+dir, 0, y, 0, .0066f, a);
        return;
    }
    for (int i = 0; i < 2; i++) {
        const struct cube_word *line = words + dir+i;
        if (!line->width) continue;
        float side = i ? 1 : -1;
        float scale = face->settings && i ? .00675f : .00524f;
        float room = face->settings ? .715f : .634f;
        if (line->width * scale > room) scale = room / line->width;
        if (!face->settings) cube_pointer(pose, side*.743f, y, dir+i, a);
        cube_label(pose, line, side*(room + .046f - line->width*scale*.5f), y, 0, scale, a);
    }
}

/* A two-pixel line. Divide the light at its two edges by subpixel
 * coverage so a fine outline cannot flicker as the pane rocks. */
static void cube_seam(struct cube_xy a, struct cube_xy b, u32 color, u32 alpha) {
    int vertical = cube_abs(b.y-a.y) > cube_abs(b.x-a.x);
    float lo = vertical ? a.y : a.x, hi = vertical ? b.y : b.x;
    float first = vertical ? a.x : a.y, last = vertical ? b.x : b.y;
    if (lo > hi) {
        float tmp = lo;
        lo = hi, hi = tmp, tmp = first, first = last, last = tmp;
    }
    if (hi-lo < 1.0f) return;
    float slope = (last-first)/(hi-lo);
    int end = (int)(hi+.5f);
    for (int i = (int)(lo+.5f); i < end; i++) {
        float f = first + slope*(i+.5f-lo);
        int x = (int)f;
        u32 left = (u32)(alpha*(1.0f-(f-x)));
        cube_fill(vertical ? x-1 : i, vertical ? i : x-1, 1, 1, color, left);
        cube_fill(vertical ? x : i, vertical ? i : x, 1, 1, color, alpha);
        cube_fill(vertical ? x+1 : i, vertical ? i : x+1, 1, 1, color, alpha-left);
    }
}

/* Two open pages on Read. Each leaf casts a much fainter image just
 * inside its outline. The paper and the blue blocks move independently. */
static void cube_pages(const struct cube_pose *pose, float age, u32 alpha) {
    float rise = cube_sat((age-.42f)*1.95f);
    if (!rise) return;
    for (int k = 0; k < 2; k++) {
        float x = k ? .424f : -.424f;
        float lo = x-.35f, hi = x+.35f, top = -.51f, base = .362f;
        float line = base - rise*(k ? .48f : .26f);
        struct cube_xy glass[4] = {
            cube_on(pose, lo+.035f, line), cube_on(pose, hi-.035f, line),
            cube_on(pose, hi-.035f, base-.036f), cube_on(pose, lo+.035f, base-.036f)
        };
        cube_frost(glass, 0xeeeeffU, alpha*81U >> 8);
        struct cube_xy pane[4] = {cube_on(pose, lo, top), cube_on(pose, hi, top),
                                  cube_on(pose, hi, base), cube_on(pose, lo, base)};
        for (int i = 0; i < 4; i++)
            cube_seam(pane[i], pane[(i+1)&3], 0xf6fcffU, alpha*188U >> 8);
    }
}

static void cube_words(const struct cube_pose *pose, const struct cube_face *face,
                       float age, u32 alpha) {
    const struct cube_word *line = face->label;
    float unit = 1.0f / 118.0f;
    if (face->hub) {
        cube_label(pose, line+1, -.76f, 0, -1, unit, alpha);
        cube_label(pose, line+2, .76f, 0, 1, unit, alpha);
        cube_label(pose, line+3, 0, -.74f, 0, unit, alpha);
        cube_label(pose, line+4, 0, .77f, 0, unit, alpha);
    } else {
        cube_label(pose, line, 0, -.72f, 0, unit*1.07f, alpha);
        u32 a = (u32)(alpha*cube_sat((age-.40f)*4.5f));
        if (face->clock) {
            if (a) {
                cube_strip(pose, -.34f, a);
                cube_strip(pose, .54f, a);
                cube_label(pose, line+1, 0, -.34f, 0, unit*.94f, a);
                cube_label(pose, line+2, 0, .54f, 0, unit*.91f, a);
            }
        } else {
            int two = face->node == MENU_NODE_MANAGE;
            if (face->node == MENU_NODE_READ) cube_pages(pose, age, a);
            if (two) cube_directions(pose, face, .02f, CUBE_TURN_UP, a);
            cube_directions(pose, face, two ? .45f : .594f, CUBE_TURN_LEFT, a);
        }
    }
}

/* Light a little glass block once per color. Its soft outer reflection is
 * in the same stamp, so even a ring seen nearly edge on needs no blur. */
static void cube_bead(struct cube_xy center, float half, u32 tone, u32 alpha) {
    static u32 mineral[32][32], current;
    if (half < .7f || !alpha) return;
    if (current != tone) {
        current = tone;
        for (int y = 0; y < 32; y++) for (int x = 0; x < 32; x++) {
            float u = (x-15.5f)/11.5f, v = (y-15.5f)/11.5f;
            float d = cube_abs(u) > cube_abs(v) ? cube_abs(u) : cube_abs(v);
            float high = cube_pool((u+.32f)*.84f, (v+.36f)*.82f);
            float edge = cube_sat((d-.72f)*4.0f);
            float face = cube_sat(.88f - (u+v)*.16f - edge*.42f);
            float light = high*.53f + cube_sat((-u-v-.89f)*1.3f)*edge*.20f;
            u32 c = cube_mix(0x100625U, tone, (u32)(face*256.0f));
            c = cube_mix(c, 0xf1fff1U, (u32)(light*256.0f));
            float a = cube_sat((1.05f-d)*11.0f)*.87f + cube_sat((1.38f-d)*3.0f)*.13f;
            mineral[y][x] = (u32)(a*255.0f) << 24 | c;
        }
    }
    half *= 1.39f;
    int x0 = (int)(center.x-half), x1 = (int)(center.x+half);
    int y0 = (int)(center.y-half), y1 = (int)(center.y+half);
    if (x0 < 0) x0 = 0;
    if (x1 >= CW) x1 = CW-1;
    if (y0 < 0) y0 = 0;
    if (y1 >= CH) y1 = CH-1;
    int step = (int)(4096.0f/half);
    int v = 4096 + (int)((y0+.5f-center.y)*step);
    int left = 4096 + (int)((x0+.5f-center.x)*step);
    for (int y = y0; y <= y1; y++, v += step) {
        if ((u32)v >= 8192U) continue;
        int u = left;
        for (int x = x0; x <= x1; x++, u += step) {
            if ((u32)u >= 8192U) continue;
            u32 sample = mineral[v >> 8][u >> 8];
            u32 *to = cube_back + y*CW + x;
            *to = cube_mix(*to, sample, (sample >> 24)*alpha >> 8);
        }
    }
}

/* The little blocks share the figure's axes. At this size their sides
 * can use parallel projection, with perspective applied to the centers.
 * Paint the three visible facets, each lit by its own normal. */
static void cube_crystal(const struct cube_vec *axis, struct cube_xy center,
                         float half, u32 tone, u32 alpha) {
    struct cube_xy step[3];
    for (int i = 0; i < 3; i++) {
        float h = axis[i].z < 0 ? -half : half;
        step[i] = (struct cube_xy){axis[i].x*h, axis[i].y*h};
    }
    for (int i = 0; i < 3; i++) {
        struct cube_xy a = step[(i+1)%3], b = step[(i+2)%3];
        float width = cube_abs(a.x)+cube_abs(b.x), height = cube_abs(a.y)+cube_abs(b.y);
        float det = a.x*b.y - b.x*a.y;
        if (cube_abs(det) < .75f) continue;
        float cx = center.x + step[i].x, cy = center.y + step[i].y;
        float light = cube_sat(.51f + .37f*cube_abs(axis[i].z) -
                              (.22f*step[i].x + .36f*step[i].y)/half);
        u32 color = cube_mix(0x14052bU, tone, (u32)(light*239));
        u32 sheen = (u32)(light*light*92);
        float inv = 1.0f/det, size = 1.0f/half;
        float across = cube_abs(det)/(cube_abs(b.x)+cube_abs(b.y));
        float down = cube_abs(det)/(cube_abs(a.x)+cube_abs(a.y));
        int lo = (int)(cx-width-1), hi = (int)(cx+width+1);
        if (lo < 0) lo = 0;
        if (hi >= CW) hi = CW-1;
        for (int y = (int)(cy-height-1); y <= (int)(cy+height+1); y++) {
            if ((u32)y >= CH) continue;
            float ry = y+.5f-cy;
            for (int x = lo; x <= hi; x++) {
                float rx = x+.5f-cx;
                float u = (rx*b.y-ry*b.x)*inv, v = (ry*a.x-rx*a.y)*inv;
                /* Each outside edge spans one pixel of coverage. The
                 * two facets sharing an inside edge overlap slightly. */
                float au = (1.0f-cube_abs(u))*across + (u > 0 ? 1.15f : .5f);
                float av = (1.0f-cube_abs(v))*down + (v > 0 ? 1.15f : .5f);
                float cover = au < av ? au : av;
                if (cover <= 0) continue;
                float gleam = cube_pool(rx*size+.29f, ry*size+.28f);
                u32 c = cube_mix(color, 0xe5edffU, (u32)(gleam*sheen));
                u32 *p = cube_back + y*CW+x;
                *p = cube_mix(*p, c, (u32)(alpha*cube_sat(cover)));
            }
        }
    }
}

/* The contents contract into the middle of the shell at each quarter turn,
 * then spiral into place. Parts nearer the viewer are brighter and larger. */
static void cube_miniature(const struct cube_pose *pose, const struct cube_face *face,
                           float age, float phase, float visible) {
    if (face->hub || visible <= 0.0f || age <= .102f) return;
    static const u8 shapes[][9] = {
        {0,126,66,66,66,66,66,126},                              /* tile */
        {60,66,129,129,129,129,66,60},                           /* disc */
        {0},                                                     /* record */
        {0,126,66,66,66,66,126},                                 /* pages */
        {192,240,252,255,255,252,240,192},                       /* play */
        {3,7,14,28,56,112,224,192},                              /* pen */
        {12,12,29,31,56,112,224,192},                           /* wrench */
        {24,24,24,24,28,6,3,0},                                  /* hands */
        {255,129,129,129,129,129,129,255},                       /* screen */
        {24,90,153,153,129,129,66,60},                           /* power */
        {0,102,255,255,126,60,24},                               /* favorite */
        {0,255,0,255,0,255}                                      /* stack */
    };
    u32 id = face->node < sizeof(shapes)/sizeof(shapes[0]) ? face->node : 0U;
    u32 tone = cube_look_of(id).tone;
    int ring = id == MENU_NODE_PLAY || id == MENU_NODE_LISTEN;
    float spin = .295f*cube_sin(phase*1.47f);
    if (ring) spin = .61f*cube_sin(phase*1.1f);
    if (id == MENU_NODE_READ) spin = .54f*cube_sin(phase*.97f);
    if (id == MENU_NODE_RECENT) spin = .09f*cube_cos(phase*.92f);
    float a = cube_sin(spin), b = cube_cos(spin);
    float roll = id == MENU_NODE_RECENT ? 0 : .085f*cube_sin(phase*1.85f);
    float tilt = .14f*cube_cos(phase*1.22f);
    float st = cube_sin(tilt), ct = cube_cos(tilt);
    struct cube_vec axis[] = {cube_world(pose, b, 0, a), cube_world(pose, -a*st, ct, b*st),
                              cube_world(pose, -a*ct, -st, b*ct)};
    /* One block at the axis, then a train leaving it. Never project the
     * unformed blocks at different depths along a single horizontal line. */
    if (age < 1.04f) {
        float light = cube_sat((age-.102f)*11.3f)*cube_sat((1.04f-age)*3.5f);
        cube_bead((struct cube_xy){CUBE_X, CUBE_Y}, pose->radius*.071f, tone,
                  (u32)(225.0f*visible*light));
        if (age <= .344f) return;
    }
    int n = 0;
    for (int j = 0; j < 8; j++)
        for (int i = 0; i < 8; i++) {
            float dx = (i-3.5f)*.145f, dy = (j-3.5f)*.145f;
            float deep = 0;
            if (ring) {
                if (n >= 16) return;
                float f = n*.3926991f + phase*.67f;
                dx = .575f*cube_cos(f), dy = .565f*cube_sin(f) - .024f;
            } else if (id == MENU_NODE_RECENT && face->clock) {
                if (n >= 14) return;
                float f = n*1.5707963f, r = .752f;
                if (n >= 4 && n < 8) {
                    f = (cube_today.hour + cube_today.minute/60.0f)*.5235988f;
                    r = (n-4)*.086f;
                } else if (n >= 8) {
                    f = cube_today.minute*.1047198f;
                    r = (n-7)*.066f;
                }
                /* Leave room for both strips, even at twelve o'clock.
                 * Shorten a vertical hand without changing its angle. */
                float vertical = cube_cos(f);
                if (n >= 4) r *= 1.0f - .39f*vertical*vertical;
                dx = r*cube_sin(f), dy = .095f-r*vertical;
                if (n == 0) dy = -.545f;
                if (n == 2) dy = .758f;
            } else {
                if (!(shapes[id][j] & (128U >> i))) continue;
                if (id == MENU_NODE_READ) {
                    dx *= 1.08f;
                    dy = dy*1.08f-.013f;
                }
                if (id == MENU_NODE_TOOLS) {
                    dx += .05f;
                    dy = dy*.88f-.05f;
                    deep = .32f*dy;
                }
                if (id == MENU_NODE_MANAGE) {
                    dx *= 1.20f;
                    dy *= .97f;
                }
            }
            float f = cube_sat((age-.344f)*1.52f - n*.020f);
            if (!f) { n++; continue; }
            float t = f*f*(3.0f-2.0f*f);
            float turn = roll + 1.84f*(1.0f-t);
            float cs = cube_cos(turn), sn = cube_sin(turn);
            float x = (dx*cs - dy*sn)*t, y = (dx*sn + dy*cs)*t;
            float z = cube_sin(n*2.4f)*.86f*t*(1-t) + deep*t;
            float depth = y*st + z*ct;
            struct cube_vec pos = cube_world(pose, x*b - depth*a, y*ct-z*st+.018f*t, x*a + depth*b);
            float scale = 1.0f + pos.z*(ring ? .23f : .38f);
            u32 amount = (u32)(visible * (54.0f + 169.0f*t) * scale);
            struct cube_xy center = cube_project(pose, pos);
            /* As the ring foreshortens, its near and far arcs still
             * have a gap between their silhouettes. */
            float radius = pose->radius*(ring ? .065f - .012f*a*a : .068f);
            if (id == MENU_NODE_RECENT && face->clock) {
                radius = pose->radius * (n < 4 && (n & 1) ? .066f : .048f);
                struct cube_xy dial = cube_on(pose, dx, dy);
                center.x += (dial.x-center.x)*t;
                center.y += (dial.y-center.y)*t;
            }
            float half = radius*scale*(.72f+.28f*t);
            u32 opacity = amount < 255U ? amount : 255U;
            if (id == MENU_NODE_RECENT && face->clock)
                cube_bead(center, half, tone, opacity);
            else if (half > .8f)
                cube_crystal(axis, center, half*.78f, tone, opacity);
            n++;
        }
}

static float cube_turn(u64 now) {
    float f = cube_sat((float)(now-cube_anim_at) / (CUBE_TURN_MS + !CUBE_TURN_MS));
    return f - .006f * cube_sin(6.2831853f * f);
}

/* Retain only the pose. A can then dissolve the glass without the old
 * inscriptions showing through the new rows. */
static struct cube_pose cube_departing;

static void cube_scene(u64 now, float size) {
    float t = (float)cube_sway_ms * .001f;
    float yaw = -.148f * cube_cos(t*1.016f);
    float pitch = .064f * cube_cos(t*2.032f - .44f);
    float roll = .091f * cube_sin(t*1.105f - .75f);
    float progress = 1.0f, rx = 0.0f, ry = 0.0f;
    const struct cube_face *front = cube_face;
    float letters = 1.0f, age = (float)(now - cube_face_at)*.001f;
    if (cube_anim >= CUBE_TURN_LEFT && cube_anim <= CUBE_TURN_DOWN) {
        progress = cube_turn(now);
        if (progress < .5f) front = cube_from;
        float rad = 1.5707963f * (progress < .5f ? -progress : 1.0f - progress);
        if (cube_anim == CUBE_TURN_LEFT) rx = -rad;
        else if (cube_anim == CUBE_TURN_RIGHT) rx = rad;
        else if (cube_anim == CUBE_TURN_UP) ry = -rad;
        else ry = rad;
        letters = cube_sat(1.0f - cube_abs(rad)*2.2f);
        if (front == cube_from) age = .17f + 1.48f*letters;
    } else if (cube_anim == CUBE_INTRO) {
        float f = cube_sat((float)(now-cube_anim_at) / (CUBE_INTRO_MS + !CUBE_INTRO_MS));
        size *= .15f + .85f*(1.0f-(1.0f-f)*(1.0f-f)*(1.0f-f));
        rx = -2.7f*(1.0f-f)*(1.0f-f);
        ry = 1.34f*(1.0f-f);
        roll -= .75f*(1.0f-f);
        letters = cube_sat((f-.62f)*2.8f);
    }
    if (size < .02f) return;
    /* Turn in the rocking cube's local frame. Swapping which face is called
     * the front at 45 degrees must leave all eight corners in place. */
    struct cube_pose pose = cube_pose_at(yaw, pitch, roll, CUBE_HALF*size);
    if (rx || ry) {
        struct cube_pose b = pose;
        struct cube_pose turn = cube_pose_at(rx, ry, 0, 1);
        pose.x = cube_world(&b, turn.x.x, turn.x.y, turn.x.z);
        pose.y = cube_world(&b, turn.y.x, turn.y.y, turn.y.z);
        pose.z = cube_world(&b, turn.z.x, turn.z.y, turn.z.z);
    }
    if ((!CUBE_SWAY_MS || !look_may_animate()) && progress >= 1.0f) age = 1.65f;
    if (cube_anim == CUBE_DIVE) age += 1.65f;
    cube_departing = pose;
    struct cube_shell shell;
    cube_shell(&shell, &pose);
    cube_edges(&shell, pose.radius, 0);
    if (progress < .5f && front->hub && !cube_face->hub) {
        /* The seed appears on the axis while the near side is still
         * turning away. Do not wait for the next face to be in front. */
        cube_miniature(&pose, cube_face, (float)(now-cube_face_at)*.001f, t, .84f);
    } else cube_miniature(&pose, front, age, t, .80f + .20f*letters);
    cube_edges(&shell, pose.radius, 1);
    if (letters > 0) cube_words(&pose, front, age, (u32)(letters*256.0f));
}
