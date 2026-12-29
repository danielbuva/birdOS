/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What a compartment shows: a picture of its own for each part of the menu and
 * for each kind of game system, drawn at build time by tools/pigeonholes/art.py
 * and unpacked here the first time it is wanted. A compartment is 148 by 92
 * units. t is the chosen one's own clock in ms; at 0 it stands as it rests.
 * Part of pigeonholes.h. */

#define SC_W 148
#define SC_H 92

static struct {
    struct pg_rect card;  /* nothing is drawn outside it, corners rounded */
    int radius;
    const u8 *inset;      /* or how far in each row of the card starts */
} sc;

static int sc_sin(u32 angle) { return pg_sine[angle & 255U]; }

/* 0 to amp and back, once in period ms. */
static int sc_bob(u32 t, u32 period, int amp) {
    return (sc_sin(t * 256U / period - 64U) + 256) * amp / 512;
}

/* The pixel columns of a row that are inside the card. */
static void sc_span(int y, int *from, int *to) {
    const struct pg_rect *c = &sc.card;
    int dy = y - c->y < sc.radius ? y - c->y : c->y + c->h - 1 - y < sc.radius
             ? c->y + c->h - 1 - y : -1;
    int inset = 0;
    if (sc.inset && y >= c->y && y < c->y + c->h)
        inset = sc.inset[y - c->y];
    else if (dy >= 0)
        inset = sc.radius - (int)pg_root((u32)(sc.radius * sc.radius -
                                               (sc.radius - dy) * (sc.radius - dy)));
    if (y < c->y || y >= c->y + c->h || y < 0 || y >= PH) {
        *from = *to = 0;
        return;
    }
    *from = c->x + inset < 0 ? 0 : c->x + inset;
    *to = c->x + c->w - inset > PW ? PW : c->x + c->w - inset;
}

static void sc_put(int x, int y, u32 tone, u32 alpha) {
    u32 *out = pg_back + (u32)y * PW + x;
    *out = alpha >= 256U ? tone : pg_mix(*out, tone, alpha);
}

/* ---- unpacking ---- */

/* A packed picture ("Quite OK Image" chunks) as 0xAARRGGBB. */
static int pg_unpack_from(const u8 *base, struct pg_stored from, u32 *out, u32 count) {
    const u8 *in = base + from.at, *end = in + from.size;
    u32 seen[64], r = 0U, g = 0U, b = 0U, a = 255U, n = 0U;
    for (u32 i = 0U; i < 64U; i++) seen[i] = 0U;
    while (n < count && in < end) {
        u32 first = *in++, run = 1U;
        if (first == 0xfeU || first == 0xffU) {
            if (end - in < (first == 0xffU ? 4 : 3)) return 0;
            r = *in++, g = *in++, b = *in++;
            if (first == 0xffU) a = *in++;
        } else if (first < 0x40U) {
            u32 p = seen[first];
            a = p >> 24, r = p >> 16 & 255U, g = p >> 8 & 255U, b = p & 255U;
        } else if (first < 0x80U) {
            r = (r + (first >> 4 & 3U) - 2U) & 255U;
            g = (g + (first >> 2 & 3U) - 2U) & 255U;
            b = (b + (first & 3U) - 2U) & 255U;
        } else if (first < 0xc0U) {
            if (in == end) return 0;
            u32 second = *in++, dg = (first & 63U) - 32U;
            r = (r + dg + (second >> 4) - 8U) & 255U;
            g = (g + dg) & 255U;
            b = (b + dg + (second & 15U) - 8U) & 255U;
        } else {
            run = (first & 63U) + 1U;
        }
        u32 pixel = a << 24 | r << 16 | g << 8 | b;
        if (first < 0xc0U || first >= 0xfeU) seen[(r * 3U + g * 5U + b * 7U + a * 11U) & 63U] = pixel;
        if (run > count - n) return 0;
        while (run--) out[n++] = pixel;
    }
    return n == count;
}

/* Built-in pictures have a palette in screen order and a byte per pixel. */
static void pg_unpack_rows(struct pg_indexed from, u32 *out, u32 width, u32 height, u32 stride) {
    const u32 *colors = pg_colors + from.colors;
    const u8 *in = pg_packed + from.pixels;
    for (u32 y = 0U; y < height; y++)
        for (u32 x = 0U; x < width; x++) out[y * stride + x] = colors[*in++];
}

static void pg_unpack(struct pg_indexed from, u32 *out, u32 count) {
    pg_unpack_rows(from, out, count, 1U, count);
}

static int sc_ready(u32 kind) { return kind < PG_HOME_ART || sc_loaded(); }

#define SC_ART (SC_W * SC_H)
#define SC_LARGE (4 * SC_ART)

static u32 sc_front[SC_COUNT][SC_ART], sc_back[SC_COUNT][SC_ART]; /* unpacked once, when wanted */
static u8 sc_kept[SC_COUNT];
static u32 sc_large[SC_LARGE];  /* the one that fills the screen, twice the size */
static u32 sc_large_kind = SC_COUNT;

static void sc_enlarge(u32 kind) {
    if (sc_large_kind == kind) return;
    if (!pg_unpack_from(pg_card_store + 8, pg_art[kind].front, sc_large, SC_LARGE))
        for (u32 i = 0U; i < SC_LARGE; i++) sc_large[i] = 0U;
    sc_large_kind = kind;
}

/* A compartment's picture: Home's as it is kept, another's from every second
 * pixel of the large one, averaged. */
static void sc_keep(u32 kind) {
    if (sc_kept[kind]) return;
    if (kind < PG_HOME_ART) {
        pg_unpack(pg_home[kind].image, sc_back[kind], SC_ART);
        sc_kept[kind] = 1U;
        return;
    }
    sc_enlarge(kind);
    for (u32 y = 0U; y < SC_H; y++)
        for (u32 x = 0U; x < SC_W; x++) {
            const u32 *in = sc_large + y * 4U * SC_W + x * 2U;
            u32 p[4] = {in[0], in[1], in[2 * SC_W], in[2 * SC_W + 1]};
            u32 a = 0U, r = 0U, g = 0U, b = 0U;
            for (u32 i = 0U; i < 4U; i++) {
                u32 share = p[i] >> 24;
                a += share;
                r += (p[i] >> 16 & 255U) * share;
                g += (p[i] >> 8 & 255U) * share;
                b += (p[i] & 255U) * share;
            }
            sc_front[kind][y * SC_W + x] =
                a ? a / 4U << 24 | r / a << 16 | g / a << 8 | b / a : 0U;
        }
    if (!pg_unpack_from(pg_card_store + 8, pg_art[kind].ground, sc_back[kind], SC_ART))
        for (u32 i = 0U; i < SC_ART; i++) sc_back[kind][i] = pg_art[kind].tone == 0xffffffU ? 0x166396U : 0xffffffU;
    sc_kept[kind] = 1U;
}

/* A clear-edged picture over a row, from the card's left edge. */
static void sc_over(const u32 *from, int wide, int left, int y) {
    int first, last;
    sc_span(y, &first, &last);
    if (first < left) first = left;
    if (last > left + wide) last = left + wide;
    for (int x = first; x < last; x++) {
        u32 p = from[x - left], a = p >> 24;
        if (a) sc_put(x, y, p & 0xffffffU, a + (a >> 7));
    }
}

/* Pictures that run off the bottom stay anchored there, even when raised. */
static int sc_cropped(u32 kind) {
    return kind < PG_HOME_ART || kind == SC_POCKET || kind == SC_COLOUR || kind == SC_HANDHELD ||
           kind == SC_EIGHT || kind == SC_SIXTEEN || kind == SC_SPEED || kind == SC_POLYGON;
}

/* For Home the second layer is free. Reuse it for a clean picture when
 * a translated menu name or a media title needs its own lettering. */
static const u32 *sc_paper(u32 kind) {
    if (kind >= PG_HOME_ART) return sc_back[kind];
    if (sc_kept[kind] == 1U) {
        const struct pg_home_art *home = &pg_home[kind];
        for (u32 i = 0U; i < SC_ART; i++) sc_front[kind][i] = sc_back[kind][i];
        pg_unpack_rows(home->paper, sc_front[kind] + home->y * SC_W + home->x,
                       home->w, home->h, SC_W);
        sc_kept[kind] = 2U;
    }
    return sc_front[kind];
}

static void sc_draw(u32 kind, u32 t, int signed_picture) {
    const struct pg_rect c = sc.card;
    int left = c.x + (c.w - SC_W) / 2;
    int still = c.y + (c.h - SC_H) / 2, bob = sc_bob(t, 1800U, 3);
    sc_keep(kind);
    const u32 *background = signed_picture ? sc_back[kind] : sc_paper(kind);
    for (int y = c.y; y < c.y + c.h; y++) {
        int from, to;
        sc_span(y, &from, &to);
        int down = y - still;
        down = down < 0 ? 0 : down >= SC_H ? SC_H - 1 : down;
        for (int x = from; x < to; x++) {
            int column = x - left;
            column = column < 0 ? 0 : column >= SC_W ? SC_W - 1 : column;
            sc_put(x, y, background[down * SC_W + column] & 0xffffffU, 256U);
        }
        if (kind < PG_HOME_ART) continue;
        int row = sc_cropped(kind) ? y - (c.y + c.h - SC_H) : y - still + bob;
        if (row >= 0 && row < SC_H) sc_over(sc_front[kind] + row * SC_W, SC_W, left, y);
    }
}

/* The same filling the stage: the ground all over it, the thing at twice the
 * size with its middle at (cx, cy). */
static void sc_stage(u32 kind, u32 t, int cx, int cy) {
    const struct pg_scene_art *art = &pg_art[kind];
    const struct pg_rect c = sc.card;
    int middle = art->above ? 57 : 36; /* where art.py put it */
    int left = cx - SC_W, top = cy - 2 * middle - 2 * sc_bob(t, 1800U, 3);
    sc_keep(kind);
    const u32 *background = sc_paper(kind);
    if (kind >= PG_HOME_ART) sc_enlarge(kind);
    if (sc_cropped(kind)) top = c.y + c.h - 2 * SC_H;
    for (int y = c.y; y < c.y + c.h; y++) {
        int from, to;
        sc_span(y, &from, &to);
        u32 v = (u32)(y - c.y) * (SC_H - 1) * 256U / (u32)c.h;
        for (int x = from; x < to; x++) {
            u32 u = (u32)(x - c.x) * (SC_W - 1) * 256U / (u32)c.w;
            const u32 *at = background + (v >> 8) * SC_W + (u >> 8);
            u32 below = v >> 8 < SC_H - 1 ? SC_W : 0U, right = u >> 8 < SC_W - 1 ? 1U : 0U;
            sc_put(x, y, pg_mix(pg_mix(at[0], at[right], u & 255U),
                                pg_mix(at[below], at[below + right], u & 255U), v & 255U) &
                         0xffffffU, 256U);
        }
        if (kind >= PG_HOME_ART && y >= top && y < top + 2 * SC_H)
            sc_over(sc_large + (y - top) * 2 * SC_W, 2 * SC_W, left, y);
    }
}

/* A light travels once after the pointer lands. Keep it on the part of
 * the drawing that catches it, in the coordinates used by art.py. */
#define SC_LIGHT_START 176U
#define SC_LIGHT_END 1120U

static void sc_gloss(u32 t, u32 scene) {
    if (t <= SC_LIGHT_START || t >= SC_LIGHT_END) return;
    const struct pg_rect c = sc.card;
    int left = c.x + (c.w - SC_W) / 2, top = c.y + (c.h - SC_H) / 2;
    u32 p = (t - SC_LIGHT_START) * 256U / (SC_LIGHT_END - SC_LIGHT_START);
    u32 strength = (u32)sc_sin(p / 2U);
    if (scene == SC_WATCH || scene == SC_PLAY) {
        /* Two little windows in the buttons, or broken light on the lake. */
        int water = scene == SC_WATCH;
        for (int i = 0; i < (water ? 11 : 2); i++) {
            int cy = top + (water ? 70 + i : (i ? 53 : 63));
            int cx = left + (water ? 99 - i / 2 + sc_sin(37U * (u32)i + p) / 53 : (i ? 135 : 118));
            int wide = water ? 5 + i / 3 : 6;
            u32 phase = water ? p * 2U + 93U * (u32)i : p - 64U*(u32)i;
            u32 alpha = strength * (u32)(sc_sin(phase) + 256) / 512U;
            for (int j = water ? 0 : -4; j <= (water ? 0 : 4); j++) {
                int a, b;
                sc_span(cy+j, &a, &b);
                for (int x = cx-wide; x <= cx+wide; x++) {
                    int dx = x-cx;
                    int weight = wide*wide - dx*dx - 2*j*j;
                    if (x >= a && x < b && weight > 0)
                        sc_put(x, cy+j, water ? 0xfff5ccU : 0xffffffU,
                               alpha * (u32)weight / (u32)(wide * wide * 2));
                }
            }
        }
        return;
    }
    if (scene == SC_RECENT || scene == SC_LISTEN) {
        /* A radial glint sweeps over the dial and across the silver disc. */
        int dial = scene == SC_RECENT;
        int cx = left + (dial ? 103 : 53), cy = top + (dial ? 82 : 6);
        u32 angle = dial ? 148U + p * 3U / 8U : 111U - p * 3U / 8U;
        int u = sc_sin(angle + 64U), v = sc_sin(angle);
        for (int y = c.y; y < c.y + c.h; y++) {
            int a, b, dy = y - cy;
            if (dy < -50 || dy > 50) continue;
            sc_span(y, &a, &b);
            if (a < cx - 60) a = cx - 60;
            if (b > cx + 61) b = cx + 61;
            int cross = (a - cx) * v - dy * u;
            for (int x = a; x < b; x++, cross += v) {
                int dx = x - cx, radius = dx*dx + dy*dy;
                if (dx * u + dy * v < 1720) continue;
                if (dial ? radius > 2500 : radius < 420 || radius + dy * dy * 5 / 8 > 3460) continue;
                int weight = (dial ? 12 : 20) - ((cross < 0 ? -cross : cross) >> 8);
                if (weight > 0) sc_put(x, y, dial ? 0x8cddffU : 0xffffffU,
                                       (u32)weight * strength / (dial ? 90U : 47U));
            }
        }
        return;
    }
    int where = (int)(p * (u32)(c.w + c.h + 48) / 256U) - 24;
    for (int y = c.y; y < c.y + c.h; y++) {
        int from, to;
        sc_span(y, &from, &to);
        int middle = c.x + where - (y - c.y) * 3 / 4;
        if (from < middle - 21) from = middle - 21;
        if (to > middle + 22) to = middle + 22;
        for (int x = from; x < to; x++) {
            int away = x < middle ? middle - x : x - middle;
            u32 light = (u32)(22 - away) * strength / (scene == SC_TOOLS ? 146U : 78U);
            sc_put(x, y, scene == SC_READ ? 0xffe2aaU : 0xffffffU, light);
        }
    }
}

static int sc_has(const char *name, const char *part) {
    for (; *name; name++)
        if (string_starts_with(name, part)) return 1;
    return 0;
}

/* The world of a system, from its name in the library. */
static u32 sc_of_system(const char *name) {
    static const struct { const char *part; u8 kind; } table[] = {
        {"SUPER GAME BOY", SC_POCKET}, {"BOY ADVANCE", SC_HANDHELD}, {"BOY COLOR", SC_COLOUR},
        {"GAME BOY", SC_POCKET}, {"GAME AND WATCH", SC_POCKET}, {"MEGA DUCK", SC_POCKET},
        {"SUPERVISION", SC_POCKET}, {"POKEMON", SC_POCKET}, {"GAME GEAR", SC_COLOUR},
        {"LYNX", SC_COLOUR}, {"NEO GEO POCKET", SC_COLOUR}, {"NINTENDO DS", SC_HANDHELD},
        {"PSP", SC_POLYGON}, {"SNES", SC_SIXTEEN}, {"PC ENGINE", SC_SIXTEEN},
        {"SUPERGRAFX", SC_SIXTEEN}, {"MEGA DRIVE", SC_SPEED}, {"32X", SC_SPEED},
        {"SEGA CD", SC_SPEED}, {"NES", SC_EIGHT}, {"MASTER SYSTEM", SC_EIGHT},
        {"SG-1000", SC_EIGHT}, {"PLAYSTATION", SC_POLYGON}, {"NINTENDO 64", SC_POLYGON},
        {"SATURN", SC_POLYGON}, {"DREAMCAST", SC_POLYGON}, {"DOOM", SC_POLYGON},
        {"QUAKE", SC_POLYGON}, {"VECTREX", SC_VECTOR}, {"VIRTUAL BOY", SC_VECTOR},
        {"MAME", SC_ARCADE}, {"FINALBURN", SC_ARCADE}, {"CAPCOM", SC_ARCADE},
        {"NEO GEO", SC_ARCADE}, {"NAOMI", SC_ARCADE}, {"OPENBOR", SC_ARCADE},
        {"DOS", SC_COMPUTER}, {"AMSTRAD", SC_COMPUTER}, {"ATARI ST", SC_COMPUTER},
        {"ATARI 800", SC_COMPUTER}, {"MSX", SC_COMPUTER}, {"SHARP", SC_COMPUTER},
        {"COMMODORE", SC_COMPUTER}, {"AMIGA", SC_COMPUTER}, {"SPECTRUM", SC_COMPUTER},
        {"WOLFENSTEIN 3D", SC_POLYGON}, {"OUT RUN", SC_SPEED}, {"ONSCRIPTER", SC_COMPUTER}, {"APPLE II", SC_COMPUTER}, {"LASERDISC", SC_SPEED}, {"PC-88", SC_COMPUTER}, {"PC-98", SC_COMPUTER}, {"VIC-20", SC_COMPUTER},
        {"PLUS 4", SC_COMPUTER}, {"C128", SC_COMPUTER}, {"3DO", SC_POLYGON}, {"JAVA PHONE", SC_HANDHELD},
    };
    for (u32 i = 0U; i < sizeof(table) / sizeof(table[0]); i++)
        if (sc_has(name, table[i].part)) return table[i].kind;
    return SC_FANTASY;
}
