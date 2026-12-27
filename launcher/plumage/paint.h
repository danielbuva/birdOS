/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What plumage draws with. A page first becomes a list of things to draw. Those that
 * differ from the last frame's list say which parts of the screen to make anew,
 * and only those are drawn and shown. What a solid picture covers is left out.
 *
 * The list is also the limit on what a theme's file can ask for: it is so long, and
 * all its things together cover the screen so many times, and no more (PL_WORK). */

#define PLW 720
#define PLH 480
/* A theme that is a program (script.h) is drawn only by builds made with PL_PROGRAMS=1:
 * the web page's, and the tests'. No handheld build has it (docs/THEME_EDITOR.md). */
#ifndef PL_PROGRAMS
#define PL_PROGRAMS 0
#endif
/* A program draws its own letters one by one, so it needs room for more on a page. */
#define PL_THINGS (PL_PROGRAMS ? 1536U : 512U)
#define PL_WORDS (PL_PROGRAMS ? 12288U : 8192U)
/* Room a theme cannot fill, for the menu's own panel and messages. */
#define PL_SPARE_THINGS (PL_PROGRAMS ? 96U : 0U)
#define PL_SPARE_WORDS (PL_PROGRAMS ? 1024U : 0U)
#define PL_WORK (16 * PLW * PLH)
#define PL_RECTS 10U
#define PL_VSYNC 0x40044620UL

static u32 pl_back[PLW * PLH] __attribute__((aligned(4096)));

struct pl_rect { int x0, y0, x1, y1; };
enum { PL_FILL = 1, PL_PUT, PL_SCALED, PL_GAMES, PL_SAY, PL_GRAD, PL_TRI, PL_TURNED, PL_WAVE, PL_MIRROR };
enum { PL_FROM_PICTURE, PL_FROM_GAME, PL_FROM_LETTER }; /* what a turned thing is cut from */
struct pl_thing {
    struct pl_rect box;
    u8 kind, solid;            /* solid: covers all of its box */
    int x, y, w, h, extra;     /* extra: a radius, or how far a text has run by */
    int corner, x3, y3;        /* a shape's last numbers */
    int sides;                 /* 3 or 4 */
    u32 tone;                  /* or the share of a picture, of 256 */
    const void *what;          /* the picture in memory, or the letters */
    const char *text;
    const struct pl_picture *picture;
};
struct pl_was { u64 mark; struct pl_rect box; };
static struct {
    struct pl_thing thing[PL_THINGS + PL_SPARE_THINGS];
    struct pl_was now[PL_THINGS + PL_SPARE_THINGS], was[PL_THINGS + PL_SPARE_THINGS];
    char words[PL_WORDS + PL_SPARE_WORDS];
    u32 count, was_count, word;
    int left;                  /* of PL_WORK */
    int whole;                 /* all of the screen has to be drawn */
} pl_page; /* all zeros, so it takes no room in the program file */
static u8 pl_whole_once; /* the screen has been drawn whole once */
static struct pl_rect pl_clip; /* while drawing */
static u8 pl_effect; /* the list changes what is under it: it is drawn whole each time */

/* ---- pixels. A colour is AARRGGBB, a picture's are already multiplied by it ---- */

static inline u32 pl_over(u32 under, u32 light, u32 keep) {
    return light + ((((under & 0xff00ffU) * keep >> 8) & 0xff00ffU) | (((under & 0x00ff00U) * keep >> 8) & 0x00ff00U));
}
static inline u32 pl_part_of(u32 c, u32 share) { /* all four parts, share of 256 */
    return ((c & 0xff00ffU) * share >> 8 & 0xff00ffU) | ((c >> 8 & 0xff00ffU) * share & 0xff00ff00U);
}
static inline u32 pl_ready(u32 c) { /* a plain colour, multiplied */
    u32 a = c >> 24;
    return pl_part_of(c | 0xff000000U, a + (a >> 7));
}
static inline u32 pl_keep(u32 c) {
    u32 a = c >> 24;
    return 256U - a - (a >> 7);
}
static u32 pl_between(u32 a, u32 b, u32 share) { return pl_part_of(a, 256U - share) + pl_part_of(b, share); }

/* pl_over for four at once, to the same numbers. */
typedef u32 pl_four __attribute__((vector_size(16), aligned(4), may_alias));
static inline pl_four pl_over_four(pl_four under, pl_four light, pl_four keep) {
    return light + (((under & 0xff00ffU) * keep >> 8 & 0xff00ffU) | ((under & 0x00ff00U) * keep >> 8 & 0x00ff00U));
}

static inline pl_four pl_part_of_four(pl_four c, pl_four share) {
    return ((c & 0xff00ffU) * share >> 8 & 0xff00ffU) | ((c >> 8 & 0xff00ffU) * share & 0xff00ff00U);
}
static inline pl_four pl_between_four(pl_four a, pl_four b, pl_four share) {
    return pl_part_of_four(a, 256U - share) + pl_part_of_four(b, share);
}

/* One row of a picture: which colour each pixel has, and the colours. */
static void pl_row_over(u32 *out, const u8 *in, int count, const u32 *colors) {
    for (; count >= 4; count -= 4, in += 4, out += 4) {
        u32 a = colors[in[0]], b = colors[in[1]], c = colors[in[2]], d = colors[in[3]];
        if (!(a | b | c | d)) continue;
        if ((a & b & c & d) >= 0xff000000U) out[0] = a, out[1] = b, out[2] = c, out[3] = d;
        else {
            pl_four light = {a, b, c, d}, alpha = light >> 24;
            *(pl_four *)out = pl_over_four(*(pl_four *)out, light, 256U - alpha - (alpha >> 7));
        }
    }
    for (; count > 0; count--, in++, out++) {
        u32 c = colors[*in];
        *out = c >= 0xff000000U ? c : pl_over(*out, c, pl_keep(c));
    }
}

/* ---- drawing, inside pl_clip ---- */

static int pl_most(int a, int b) { return a > b ? a : b; }
static int pl_least(int a, int b) { return a < b ? a : b; }

static void pl_paint_fill(const struct pl_thing *t) {
    u32 light = pl_ready(t->tone), keep = pl_keep(t->tone);
    int radius = t->extra;
    pl_four lights = {light, light, light, light}, keeps = {keep, keep, keep, keep};
    for (int row = pl_most(0, pl_clip.y0 - t->y); row < t->h && t->y + row < pl_clip.y1; row++) {
        int in = 0, from, to, d = row < radius ? radius - row : row >= t->h - radius ? row - (t->h - radius) + 1 : 0;
        u32 *out, *end;
        while (d && in < radius && (radius - in) * (radius - in) + d * d > radius * radius + radius) in++;
        from = pl_most(t->x + in, pl_clip.x0), to = pl_least(t->x + t->w - in, pl_clip.x1);
        if (from >= to) continue;
        out = pl_back + (t->y + row) * PLW + from, end = pl_back + (t->y + row) * PLW + to;
        if (!keep) { /* nothing shows through: written, not mixed */
            for (; out + 4 <= end; out += 4) *(pl_four *)out = lights;
            while (out < end) *out++ = light;
            continue;
        }
        for (; out + 4 <= end; out += 4) *(pl_four *)out = pl_over_four(*(pl_four *)out, lights, keeps);
        for (; out < end; out++) *out = pl_over(*out, light, keep);
    }
}

/* A picture at its own size. */
static void pl_paint_put(const struct pl_thing *t) {
    const struct pl_picture *p = t->picture;
    const u8 *bytes = pl_bytes(t->what);
    u32 w = p->w, strips = (p->h + PL_STRIP - 1U) / PL_STRIP, share = t->tone, made = 0xffffffffU, faint[256];
    const u8 *index = bytes + strips * 1024U;
    int left = pl_most(0, pl_clip.x0 - t->x), right = pl_least((int)w, pl_clip.x1 - t->x);
    if (left >= right) return;
    for (int row = pl_most(0, pl_clip.y0 - t->y); row < (int)p->h && t->y + row < pl_clip.y1; row++) {
        u32 s = (u32)row / PL_STRIP;
        const u32 *colors = (const u32 *)(const void *)(bytes + s * 1024U);
        const u8 *in = index + (u32)row * w + left;
        u32 *out = pl_back + (t->y + row) * PLW + t->x + left;
        if (share < 256U) {
            if (made != s)
                for (u32 i = 0U; i < 256U; i++) faint[i] = pl_part_of(colors[i], share);
            made = s, colors = faint;
        } else if (p->flags & 1U) {
            int n = right - left;
            for (; n >= 4; n -= 4, in += 4, out += 4)
                out[0] = colors[in[0]], out[1] = colors[in[1]], out[2] = colors[in[2]], out[3] = colors[in[3]];
            while (n--) *out++ = colors[*in++];
            continue;
        }
        pl_row_over(out, in, right - left, colors);
    }
}

/* The same at any size, for the moments a thing grows or shrinks. */
static void pl_paint_scaled(const struct pl_thing *t) {
    const struct pl_picture *p = t->picture;
    const u8 *bytes = pl_bytes(t->what);
    u32 strips = (p->h + PL_STRIP - 1U) / PL_STRIP, share = t->tone;
    u32 step_x = ((u32)p->w << 16) / (u32)t->w, step_y = ((u32)p->h << 16) / (u32)t->h;
    const u8 *index = bytes + strips * 1024U;
    for (int row = pl_most(0, pl_clip.y0 - t->y); row < t->h && t->y + row < pl_clip.y1; row++) {
        u32 v = (u32)row * step_y, v0 = v >> 16, v1 = v0 + 1U < p->h ? v0 + 1U : v0, fy = v >> 8 & 255U;
        const u32 *c0 = (const u32 *)(const void *)(bytes + v0 / PL_STRIP * 1024U);
        const u32 *c1 = (const u32 *)(const void *)(bytes + v1 / PL_STRIP * 1024U);
        const u8 *i0 = index + v0 * p->w, *i1 = index + v1 * p->w;
        int column = pl_most(0, pl_clip.x0 - t->x), end = pl_least(t->w, pl_clip.x1 - t->x);
        u32 *out = pl_back + (t->y + row) * PLW + t->x + column;
        for (; column < end; column += 4, out += 4) { /* four at once; the last ones of a row alone */
            int n = pl_least(end - column, 4);
            pl_four at[4] = {{0U}}, fx = {0U}, c;
            u32 any = 0U;
            for (int i = 0; i < n; i++) {
                u32 u = (u32)(column + i) * step_x, u0 = u >> 16, u1 = u0 + 1U < p->w ? u0 + 1U : u0;
                any |= at[0][i] = c0[i0[u0]], any |= at[1][i] = c0[i0[u1]];
                any |= at[2][i] = c1[i1[u0]], any |= at[3][i] = c1[i1[u1]], fx[i] = u >> 8 & 255U;
            }
            if (!any) continue;
            c = pl_between_four(pl_between_four(at[0], at[1], fx), pl_between_four(at[2], at[3], fx), (pl_four){fy, fy, fy, fy});
            if (share < 256U) c = pl_part_of_four(c, (pl_four){share, share, share, share});
            if (n == 4) {
                pl_four alpha = c >> 24;
                *(pl_four *)out = pl_over_four(*(pl_four *)out, c, 256U - alpha - (alpha >> 7));
            } else
                for (int i = 0; i < n; i++) out[i] = pl_over(out[i], c[i], pl_keep(c[i]));
        }
    }
}

/* A game's picture, its corners round. */
static void pl_paint_game(const struct pl_thing *t) {
    const u32 *head = (const u32 *)(const void *)pl_bytes(t->what), *in = head + 4;
    int own_w = (int)head[1], own_h = (int)head[2], w = t->w, h = t->h, radius = t->extra;
    u32 share = t->tone;
    for (int row = pl_most(0, pl_clip.y0 - t->y); row < h && t->y + row < pl_clip.y1; row++) {
        int d = row < radius ? radius - row : row >= h - radius ? row - (h - radius) + 1 : 0, inset = 0, from, to;
        const u32 *line = in + (row * own_h / h) * own_w;
        u32 *out = pl_back + (t->y + row) * PLW + t->x;
        while (d && inset < radius && (radius - inset) * (radius - inset) + d * d > radius * radius + radius) inset++;
        from = pl_most(inset, pl_clip.x0 - t->x), to = pl_least(w - inset, pl_clip.x1 - t->x);
        if (w == own_w && share >= 256U) {
            for (int c = from; c < to; c++) out[c] = line[c];
            continue;
        }
        for (int c = from; c < to; c++) {
            u32 p = line[c * own_w / w];
            out[c] = share >= 256U ? p : pl_over(out[c], pl_part_of(p, share), 256U - share);
        }
    }
}

/* ---- a program's shapes (script.h) ---- */

/* From one colour at the top to another at the bottom (extra). */
static void pl_paint_grad(const struct pl_thing *t) {
    for (int row = pl_most(0, pl_clip.y0 - t->y); row < t->h && t->y + row < pl_clip.y1; row++) {
        u32 tone = pl_between(t->tone, (u32)t->extra, t->h > 1 ? (u32)row * 256U / (u32)(t->h - 1) : 0U);
        u32 light = pl_ready(tone), keep = pl_keep(tone);
        int from = pl_most(t->x, pl_clip.x0), to = pl_least(t->x + t->w, pl_clip.x1);
        u32 *out = pl_back + (t->y + row) * PLW + from;
        int n = to - from;
        if (keep) for (; n > 0; n--, out++) *out = pl_over(*out, light, keep);
        else { /* covers what is under it: four at a time */
            const pl_four lights = {light, light, light, light};
            for (; n >= 4; n -= 4, out += 4) *(pl_four *)out = lights;
            for (; n > 0; n--) *out++ = light;
        }
    }
}

/* A shape with no dents: (x, y), (w, h), (extra, corner), (x3, y3), in order round
 * it. Its sides are smooth along a row. */
static void pl_paint_tri(const struct pl_thing *t) {
    const int px[4] = {t->x, t->w, t->extra, t->x3}, py[4] = {t->y, t->h, t->corner, t->y3};
    u32 light = pl_ready(t->tone), keep = pl_keep(t->tone);
    int top = t->box.y0, bottom = t->box.y1;
    for (int y = pl_most(top, pl_clip.y0); y < bottom && y < pl_clip.y1; y++) {
        int middle = y * 16 + 8, left = 1 << 30, right = -(1 << 30);
        u32 *line = pl_back + y * PLW;
        for (int i = 0; i < t->sides; i++) {
            int j = i + 1 < t->sides ? i + 1 : 0, ax = px[i] * 16, ay = py[i] * 16, bx = px[j] * 16, by = py[j] * 16, x;
            if (ay == by || middle < pl_least(ay, by) || middle > pl_most(ay, by)) continue;
            x = ax + (int)((long long)(bx - ax) * (middle - ay) / (by - ay));
            left = pl_least(left, x), right = pl_most(right, x);
        }
        if (left >= right) continue;
        for (int x = pl_most(left >> 4, pl_clip.x0); x < pl_clip.x1 && x * 16 < right; x++) {
            int from = pl_most(left, x * 16), to = pl_least(right, x * 16 + 16);
            if (to - from >= 16) line[x] = pl_over(line[x], light, keep);
            else if (to > from) {
                u32 part = pl_part_of(light, (u32)(to - from) * 16U);
                line[x] = pl_over(line[x], part, pl_keep(part));
            }
        }
    }
}

/* ---- turned and tilted (script.h) ---- */

/* A point of what is being laid into four corners, empty outside it. */
static inline u32 pl_dot(const struct pl_thing *t, u32 light, int w, int h, int x, int y) {
    const u8 *bytes;
    if (x < 0 || y < 0 || x >= w || y >= h) return 0U;
    if ((t->sides & 3) == PL_FROM_LETTER) {
        u32 a = ((const u8 *)t->what)[y * w + x];
        return !a ? 0U : a == 255U ? light : pl_part_of(light, a + 1U);
    }
    bytes = pl_bytes(t->what);
    if ((t->sides & 3) == PL_FROM_GAME) return ((const u32 *)(const void *)bytes)[4 + y * w + x] | 0xff000000U;
    u32 strips = (t->picture->h + PL_STRIP - 1U) / PL_STRIP;
    const u32 *colors = (const u32 *)(const void *)(bytes + (u32)y / PL_STRIP * 1024U);
    return colors[bytes[strips * 1024U + (u32)y * (u32)w + (u32)x]];
}

/* A picture or a letter laid into (x, y), (w, h), (extra, corner), (x3, y3): its
 * top left corner, then on round it, all in 1/16 of a pixel. Each row runs from
 * one side of the four to the other, evenly. */
static void pl_paint_turned(const struct pl_thing *t) {
    const int px[4] = {t->x, t->w, t->extra, t->x3}, py[4] = {t->y, t->h, t->corner, t->y3};
    int type = t->sides & 3, w, h;
    u32 light = type == PL_FROM_LETTER ? pl_ready(t->tone) : 0U, share = type == PL_FROM_LETTER ? 256U : t->tone;
    if (type == PL_FROM_LETTER) w = t->sides >> 8 & 0xfff, h = t->sides >> 20 & 0xfff;
    else if (type == PL_FROM_GAME) w = (int)((const u32 *)(const void *)pl_bytes(t->what))[1], h = (int)((const u32 *)(const void *)pl_bytes(t->what))[2];
    else w = t->picture->w, h = t->picture->h;
    if (w <= 0 || h <= 0 || w > 4095 || h > 4095) return;
    /* where each corner is in the source, in 1/65536 of a point */
    const int cu[4] = {0, w << 16, w << 16, 0}, cv[4] = {0, 0, h << 16, h << 16};
    for (int y = pl_most(t->box.y0, pl_clip.y0); y < t->box.y1 && y < pl_clip.y1; y++) {
        int middle = y * 16 + 8, left = 1 << 30, right = -(1 << 30), u0 = 0, v0 = 0, u1 = 0, v1 = 0, from, to;
        u32 *line = pl_back + y * PLW;
        for (int i = 0; i < 4; i++) {
            int j = (i + 1) & 3, ay = py[i], by = py[j], x, u, v;
            if (ay == by || middle < pl_least(ay, by) || middle >= pl_most(ay, by)) continue;
            x = px[i] + (int)((long long)(px[j] - px[i]) * (middle - ay) / (by - ay));
            u = cu[i] + (int)((long long)(cu[j] - cu[i]) * (middle - ay) / (by - ay));
            v = cv[i] + (int)((long long)(cv[j] - cv[i]) * (middle - ay) / (by - ay));
            if (x < left) left = x, u0 = u, v0 = v;
            if (x > right) right = x, u1 = u, v1 = v;
        }
        if (left >= right) continue;
        from = pl_most((left + 7) >> 4, pl_clip.x0), to = pl_least((right + 7) >> 4, pl_clip.x1);
        if (from >= to) continue;
        /* a row under a point wide has one point, and no step */
        int du = right - left < 16 ? 0 : (int)((long long)(u1 - u0) * 16 / (right - left)), dv = right - left < 16 ? 0 : (int)((long long)(v1 - v0) * 16 / (right - left));
        int u = u0 + (int)((long long)(u1 - u0) * (from * 16 + 8 - left) / (right - left)) - 32768;
        int v = v0 + (int)((long long)(v1 - v0) * (from * 16 + 8 - left) / (right - left)) - 32768;
        for (int x = from; x < to; x++, u += du, v += dv) {
            int ix = u >> 16, iy = v >> 16;
            u32 fx = (u32)u >> 8 & 255U, fy = (u32)v >> 8 & 255U, c;
            u32 a = pl_dot(t, light, w, h, ix, iy), b = pl_dot(t, light, w, h, ix + 1, iy);
            u32 d = pl_dot(t, light, w, h, ix, iy + 1), e = pl_dot(t, light, w, h, ix + 1, iy + 1);
            if (!(a | b | d | e)) continue;
            c = pl_between(pl_between(a, b, fx), pl_between(d, e, fx), fy);
            if (share < 256U) c = pl_part_of(c, share);
            line[x] = pl_over(line[x], c, pl_keep(c));
        }
    }
}

/* ---- effects on what is drawn already (script.h) ---- */

static int ms_sin(int a);

/* Rows from t->y pushed sideways in a wave: t->w points far at most, t->h rows,
 * a wave every t->extra rows, t->corner 1024ths of a turn along. */
static void pl_paint_wave(const struct pl_thing *t) {
    static u32 line[PLW];
    for (int y = pl_most(t->box.y0, pl_clip.y0); y < t->box.y1 && y < pl_clip.y1; y++) {
        int by = ms_sin((y - t->y) * 1024 / t->extra + t->corner) * t->w / 1024;
        u32 *row = pl_back + y * PLW;
        if (!by) continue;
        for (int x = 0; x < PLW; x++) line[x] = row[x];
        for (int x = 0; x < PLW; x++) {
            int from = x - by;
            row[x] = line[from < 0 ? 0 : from >= PLW ? PLW - 1 : from];
        }
    }
}

/* What is above row t->y shown upside down below it, t->h rows, t->tone of 256
 * strong at the top and fading to nothing. */
static void pl_paint_mirror(const struct pl_thing *t) {
    for (int y = pl_most(t->box.y0, pl_clip.y0); y < t->box.y1 && y < pl_clip.y1; y++) {
        int down = y - t->y, from = t->y - 1 - down;
        u32 share = t->tone * (u32)(t->h - down) / (u32)t->h;
        u32 *row = pl_back + y * PLW;
        if (from < 0 || !share) continue;
        for (int x = 0; x < PLW; x++) row[x] = pl_between(row[x], pl_back[from * PLW + x], share);
    }
}

/* ---- letters ---- */

static const struct pl_font *pl_font_of(int id) {
    return &pl_fonts[id >= 0 && (u32)id < pl_pack.font_count ? id : 0];
}

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int pl_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}
static int pl_old_scale(const struct pl_font *font) { return font->px >= 34 ? 4 : font->px >= 24 ? 3 : font->px >= 14 ? 2 : 1; }

/* One character of UTF-8, and past it. Broken bytes count one each. */
static const struct pl_glyph *pl_letter(const struct pl_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 : s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 c = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            *text += 1;
            return &font->glyph['?' - 32];
        }
        c = c << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    return &font->glyph[c >= 32U && c < 127U ? c - 32U : c >= 160U && c < 256U ? c - 65U : c == 0x2019U ? 191U
                        : c == 0x2013U ? 192U : c == 0x2026U ? 193U : c == 0x2022U ? 194U : (u32)('?' - 32)];
}

static int pl_width(const struct pl_font *font, const char *text) {
    u32 width = 0U;
    if (pl_coded(text)) return (int)string_length(text) * 6 * pl_old_scale(font);
    while (*text) width += pl_letter(font, &text)->advance;
    return (int)((width + 8U) >> 4);
}

/* Goes along a text (t->w: where it stops, in 1/16) and returns where it ends.
 * Draws it, or says which box it fills. */
static int pl_letters(const struct pl_thing *t, struct pl_rect *box) {
    const struct pl_font *font = t->what;
    const char *text = t->text;
    u32 light = pl_ready(t->tone);
    int pen = (t->x - t->extra) * 16;
    while (*text) {
        const struct pl_glyph *g = pl_letter(font, &text);
        int gx = (pen >> 4) + g->left, gy = t->y + g->top;
        if (pen + g->advance > t->w + 16) break;
        if (pen < t->x * 16 - 8) { /* has run by */
        } else if (box) {
            if (PL_PROGRAMS) pl_page.left -= g->w * g->h / 2; /* letters on one spot are work each */
            box->x0 = pl_least(box->x0, gx), box->x1 = pl_most(box->x1, gx + g->w);
            box->y0 = pl_least(box->y0, gy), box->y1 = pl_most(box->y1, gy + g->h);
        } else
            for (int row = pl_most(0, pl_clip.y0 - gy); row < g->h && gy + row < pl_clip.y1; row++) {
                const u8 *in = font->bits + g->at + row * g->w;
                u32 *out = pl_back + (gy + row) * PLW + gx;
                for (int column = pl_most(0, pl_clip.x0 - gx); column < g->w && gx + column < pl_clip.x1; column++) {
                    u32 c;
                    if (!in[column]) continue;
                    c = in[column] == 255U ? light : pl_part_of(light, in[column] + 1U);
                    out[column] = pl_over(out[column], c, pl_keep(c));
                }
            }
        pen += g->advance;
    }
    return (pen + 8) >> 4;
}

static void pl_paint_say(const struct pl_thing *t) {
    if (t->h) { /* the menu's own letters: always the whole screen (pl_say) */
        volatile u8 *display = fb;
        fb = (volatile u8 *)pl_back;
        draw_text_limited(t->x, t->y, t->text, t->h, t->tone & 0xffffffU, (u32)t->w);
        fb = display;
    } else (void)pl_letters(t, 0);
}

/* ---- the list ---- */

static u64 pl_mark(u64 mark, u64 with) {
    mark = (mark ^ with) * 0x9e3779b97f4a7c15ULL;
    return mark ^ mark >> 32;
}

/* No more fits, or enough is drawn. */
static int pl_ours; /* the menu is drawing, not the theme */
static int pl_enough(void) { return pl_ours ? pl_page.count >= PL_THINGS + PL_SPARE_THINGS : pl_page.left <= 0 || pl_page.count >= PL_THINGS; }

/* id: what the picture or the text is, for telling this thing from another. */
static void pl_add(struct pl_thing *t, u64 id) {
    struct pl_was *now;
    int area;
    u64 mark;
    t->box.x0 = pl_most(t->box.x0, 0), t->box.y0 = pl_most(t->box.y0, 0);
    t->box.x1 = pl_least(t->box.x1, PLW), t->box.y1 = pl_least(t->box.y1, PLH);
    pl_page.left -= 400; /* looking at it is work too */
    if (t->box.x0 >= t->box.x1 || t->box.y0 >= t->box.y1 || pl_enough()) return;
    area = (t->box.x1 - t->box.x0) * (t->box.y1 - t->box.y0);
    if (area > pl_page.left && !pl_ours) {
        pl_page.left = 0;
        return;
    }
    pl_page.left -= area;
    mark = pl_mark(pl_mark(id, t->kind), (u64)(u32)t->x << 32 | (u32)t->y);
    mark = pl_mark(pl_mark(mark, (u64)(u32)t->w << 32 | (u32)t->h), (u64)(u32)t->extra << 32 | t->tone);
    now = &pl_page.now[pl_page.count];
    now->mark = mark, now->box = t->box;
    pl_page.thing[pl_page.count++] = *t;
}

static void pl_fill(int x, int y, int w, int h, int radius, u32 tone) {
    struct pl_thing t = {.box = {x, y, x + w, y + h}, .kind = PL_FILL, .x = x, .y = y, .w = w, .h = h, .tone = tone};
    if (!(tone >> 24) || w <= 0 || h <= 0) return;
    if (radius > PLH / 2) radius = PLH / 2;
    if (radius * 2 > w) radius = w / 2;
    if (radius * 2 > h) radius = h / 2;
    t.extra = radius > 0 ? radius : 0, t.solid = tone >= 0xff000000U && radius <= 0;
    pl_add(&t, 0U);
}

static u64 pl_slot_mark(const struct pl_slot *slot) {
    return pl_mark(pl_mark((u64)pl_pack.serial << 32 | slot->id, slot->w), slot->h);
}

static void pl_put(const struct pl_slot *slot, const struct pl_picture *p, int x, int y, u32 share) {
    struct pl_thing t = {.box = {x, y, x + p->w, y + p->h}, .kind = PL_PUT, .solid = (p->flags & 1U) && share >= 256U,
                         .x = x, .y = y, .w = p->w, .h = p->h, .tone = share, .what = slot, .picture = p};
    if (share) pl_add(&t, pl_slot_mark(slot));
}

static void pl_put_scaled(const struct pl_slot *slot, const struct pl_picture *p, int x, int y, int w, int h, u32 share) {
    struct pl_thing t = {.box = {x, y, x + w, y + h}, .kind = PL_SCALED, .x = x, .y = y, .w = w, .h = h, .tone = share, .what = slot, .picture = p};
    if (w == p->w && h == p->h) pl_put(slot, p, x, y, share);
    else if (w > 0 && h > 0 && share) pl_add(&t, pl_slot_mark(slot));
}

/* zoom: 256 is its own size. */
static void pl_put_game(const struct pl_slot *slot, int cx, int cy, int zoom, int radius, u32 share) {
    const u32 *head = (const u32 *)(const void *)pl_bytes(slot);
    int w = (int)head[1] * zoom / 256, h = (int)head[2] * zoom / 256, x = cx - w / 2, y = cy - h / 2;
    struct pl_thing t = {.box = {x, y, x + w, y + h}, .kind = PL_GAMES, .x = x, .y = y, .w = w, .h = h, .tone = share, .what = slot};
    if (w <= 0 || h <= 0 || !share) return;
    if (radius * 2 > w) radius = w / 2;
    if (radius * 2 > h) radius = h / 2;
    t.extra = radius > 0 ? radius : 0, t.solid = share >= 256U && radius <= 0;
    pl_add(&t, pl_slot_mark(slot));
}

/* From x, on the baseline base, up to limit pixels, with three dots when it is
 * longer. from: pixels that have run by. end: where to stop reading, or 0.
 * Returns where it ends. */
static int pl_say(const struct pl_font *font, int x, int base, const char *text, const char *end, u32 tone, int limit, int from) {
    struct pl_thing t = {.box = {PLW, PLH, 0, 0}, .kind = PL_SAY, .x = x, .y = base, .w = (x + limit) * 16, .extra = from, .tone = tone, .what = font};
    u64 mark = (u64)(font - pl_fonts) + ((u64)pl_pack.serial << 32);
    int dots = 0, stop;
    if (!(tone >> 24) || limit <= 0 || pl_enough()) return x;
    t.text = pl_page.words + pl_page.word;
    for (const char *at = text; *at && (!end || at < end); at++) {
        if (pl_page.word + 2U > PL_WORDS + (pl_ours ? PL_SPARE_WORDS : 0U)) return x;
        pl_page.words[pl_page.word++] = *at, mark = pl_mark(mark, (u8)*at);
    }
    pl_page.words[pl_page.word++] = 0;
    if (pl_coded(text)) {
        int scale = pl_old_scale(font), top = base - (font->cap + 7 * scale) / 2;
        if (top < 0 || top + 8 * scale >= PLH || x < 0 || x >= PLW) return x;
        t.y = top, t.h = scale, t.w = pl_least(limit, PLW - x) / (6 * scale), t.extra = 0;
        t.box = (struct pl_rect){0, 0, PLW, PLH};
        pl_page.whole = 1;
        pl_add(&t, mark);
        return x + pl_width(font, text);
    }
    if (!from && !end && pl_width(font, text) > limit + 1) t.w -= font->glyph[193].advance, dots = 1;
    stop = pl_letters(&t, &t.box);
    pl_add(&t, mark);
    if (dots) (void)pl_say(font, stop, base, "\xe2\x80\xa6", 0, tone, 200, 0);
    return stop;
}

/* ---- the screen ---- */

static int pl_inside(const struct pl_rect *in, const struct pl_rect *of) {
    return in->x0 >= of->x0 && in->y0 >= of->y0 && in->x1 <= of->x1 && in->y1 <= of->y1;
}

/* All of the list inside one rectangle, but for what is under something solid. */
static void pl_paint(const struct pl_rect *clip) {
    static const struct pl_rect all = {0, 0, PLW, PLH};
    u32 solid[16], solids = 0U;
    if (PL_PROGRAMS && pl_effect) clip = &all;
    pl_clip = *clip;
    for (u32 i = pl_page.count; i-- && solids < 16U;)
        if (pl_page.thing[i].solid) solid[solids++] = i;
    for (u32 i = 0U; i < pl_page.count; i++) {
        const struct pl_thing *t = &pl_page.thing[i];
        struct pl_rect seen = {pl_most(t->box.x0, clip->x0), pl_most(t->box.y0, clip->y0), pl_least(t->box.x1, clip->x1), pl_least(t->box.y1, clip->y1)};
        int covered = 0;
        if (seen.x0 >= seen.x1 || seen.y0 >= seen.y1) continue;
        for (u32 k = 0U; k < solids && solid[k] > i && !covered; k++) covered = pl_inside(&seen, &pl_page.thing[solid[k]].box);
        if (covered) continue;
        switch (t->kind) {
        case PL_FILL: pl_paint_fill(t); break;
        case PL_PUT: pl_paint_put(t); break;
        case PL_SCALED: pl_paint_scaled(t); break;
        case PL_GAMES: pl_paint_game(t); break;
        case PL_GRAD: if (PL_PROGRAMS) pl_paint_grad(t); break;
        case PL_TRI: if (PL_PROGRAMS) pl_paint_tri(t); break;
        case PL_TURNED: if (PL_PROGRAMS) pl_paint_turned(t); break;
        case PL_WAVE: if (PL_PROGRAMS) pl_paint_wave(t); break;
        case PL_MIRROR: if (PL_PROGRAMS) pl_paint_mirror(t); break;
        default: pl_paint_say(t); break;
        }
    }
}

static int pl_area(const struct pl_rect *r) { return (r->x1 - r->x0) * (r->y1 - r->y0); }
static struct pl_rect pl_both(const struct pl_rect *a, const struct pl_rect *b) {
    return (struct pl_rect){pl_least(a->x0, b->x0), pl_least(a->y0, b->y0), pl_most(a->x1, b->x1), pl_most(a->y1, b->y1)};
}

/* One more part to draw. Joined with another where that costs little. */
static void pl_changed(struct pl_rect *rects, u32 *count, struct pl_rect box) {
    for (;;) {
        u32 best = PL_RECTS;
        int least = 0;
        for (u32 i = 0U; i < *count; i++) {
            struct pl_rect both = pl_both(&rects[i], &box);
            int more = pl_area(&both) - pl_area(&rects[i]) - pl_area(&box);
            if (best == PL_RECTS || more < least) best = i, least = more;
        }
        if (best == PL_RECTS || (least > 2000 && *count < PL_RECTS)) break;
        box = pl_both(&rects[best], &box);
        rects[best] = rects[--*count];
    }
    rects[(*count)++] = box;
}

static void pl_begin(void) {
    pl_page.count = pl_page.word = 0U;
    pl_page.left = PL_WORK, pl_effect = 0;
    pl_fill(0, 0, PLW, PLH, 0, 0xff101014U); /* under it all */
}

static void pl_show(void) {
    struct pl_rect rects[PL_RECTS + 1U];
    u32 count = 0U, at = 0U, crtc = 0U;
    int area = 0;
    if (!pl_whole_once) pl_whole_once = 1, pl_page.whole = 1;
    if (!pl_page.whole) {
        /* Both lists are in drawing order. What is not found further on is new, and what
         * was passed over is gone. */
        for (u32 i = 0U; i < pl_page.count; i++) {
            u32 k = at;
            while (k < pl_page.was_count && pl_page.was[k].mark != pl_page.now[i].mark) k++;
            if (k == pl_page.was_count) pl_changed(rects, &count, pl_page.now[i].box);
            else {
                for (; at < k; at++) pl_changed(rects, &count, pl_page.was[at].box);
                at = k + 1U;
            }
        }
        for (; at < pl_page.was_count; at++) pl_changed(rects, &count, pl_page.was[at].box);
        for (u32 i = 0U; i < count; i++) {
            rects[i].x0 &= ~3, rects[i].x1 = (rects[i].x1 + 3) & ~3; /* shown four pixels at a time */
            area += pl_area(&rects[i]);
        }
    }
    if (pl_page.whole || area > PLW * PLH * 3 / 4) rects[0] = (struct pl_rect){0, 0, PLW, PLH}, count = 1U;
    for (u32 i = 0U; i < count; i++) pl_paint(&rects[i]);
    pl_page.whole = 0;
    for (u32 i = 0U; i < pl_page.count; i++) {
        pl_page.was[i] = pl_page.now[i];
        if (pl_page.thing[i].kind == PL_SAY && pl_page.thing[i].h) pl_page.whole = 1; /* and to take it away again */
    }
    pl_page.was_count = pl_page.count;
#ifdef PL_MEASURE
    {
        area = 0;
        for (u32 i = 0U; i < count; i++) area += pl_area(&rects[i]);
        fprintf(stderr, "m drawn %d %d %u\n", area, PL_WORK - pl_page.left, pl_page.count);
#ifdef PL_COMPARE /* the parts must give what all of it gives. Not where work is counted */
        static u32 parts[PLW * PLH];
        struct pl_rect all = {0, 0, PLW, PLH};
        u32 wrong = 0U;
        if (count != 1U || area != PLW * PLH) {
            memcpy(parts, pl_back, sizeof(parts));
            pl_paint(&all);
            for (u32 i = 0U; i < PLW * PLH; i++) wrong += ((parts[i] ^ pl_back[i]) & 0xffffffU) != 0U;
            if (wrong) fprintf(stderr, "m WRONG %u pixels\n", wrong);
            memcpy(pl_back, parts, sizeof(parts));
        }
#endif
    }
#endif
    if (!count) return;
    (void)sys_ioctl(fb_fd, PL_VSYNC, &crtc);
    for (u32 i = 0U; i < count; i++) {
        const struct pl_rect *r = &rects[i];
        BIRD_PROFILE_RECTANGLE(r->x0, r->y0, r->x1 - r->x0, r->y1 - r->y0);
        for (int y = r->y0; y < r->y1; y++) {
            const u32 *from = pl_back + y * PLW + r->x0;
            volatile u32 *to = (volatile u32 *)(volatile void *)fb + y * PLW + r->x0;
            for (int n = r->x1 - r->x0; n; n -= 4, from += 4, to += 4) *(volatile xrgb_quad *)to = *(const xrgb_quad *)from;
        }
    }
    framebuffer_barrier();
}
