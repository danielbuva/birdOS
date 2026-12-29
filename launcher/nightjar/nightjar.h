/* SPDX-License-Identifier: GPL-2.0-or-later */
/* nightjar: a theme for the menu (apps/nightjar/README.md), in the manner of
 * the system menu and browser of a console of 2000: lights that circle each
 * other in the dark, pages of glass rods, and a grid of small turning things
 * for games, saves and music. The models carry their own painted textures.
 * Game labels come from the pictures on the card.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and how the pad
 * moves through a grid. Part of bird-launcher.c, which includes it after
 * bird-menu-extras.h. Every frame is composed out of sight and copied. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* time zones from the tz database */

#define NW 720
#define NH 480
#define NJ_FRAME_MS 16U
#ifndef NJ_ALIVE_FRAME_MS
#define NJ_ALIVE_FRAME_MS 33U
#endif
#ifndef NJ_ALIVE_MS
#define NJ_ALIVE_MS 60000U    /* things move this long after a press, then rest */
#endif
#ifndef NJ_OPENING_MS
#define NJ_OPENING_MS 1800U   /* the towers at the start; 0 leaves them out */
#endif
#define NJ_MOVE_MS 180U
#define FBIO_WAIT_VSYNC 0x40044620UL

#define NJ_CYAN 0x62ceffU
#define NJ_YELLOW 0xf3ed84U
#define NJ_WHITE 0xf4f6fbU
#define NJ_GREY 0xa2a8b6U

static u32 nj_back[NW * NH] __attribute__((aligned(4096)));
static int nj_still_ok;               /* the kept grid is up to date */
static int nj_shown;                 /* a frame is on the screen */
static u64 nj_input_ms, nj_next_ms, nj_last_ms;
static u32 nj_clock_ms;              /* the animation's own clock, which rests with it */
static int nj_files_ready;           /* saw the application marker, even on a slow start */
static u64 nj_opening_at;            /* when the towers began; 0: not now */
static int nj_opening_due;           /* a start: they rise once things may move */
static struct {
    u32 view, place, selection, first;
    u64 changed, moved;              /* when the screen changed, or the choice */
    int seen, direction;
} nj_at;

static struct {
    char zone[64];
    u8 twelve;
} nj_time;

/* ---- pixels ---- */

static inline u32 nj_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static inline void nj_dot(int x, int y, u32 tone, u32 share) {
    if ((u32)x < NW && (u32)y < NH)
        nj_back[y * NW + x] = nj_mix(nj_back[y * NW + x], tone, share);
}

static inline int nj_sin(u32 angle) { return nj_sine[angle & 1023U]; }
static inline int nj_cos(u32 angle) { return nj_sine[(angle + 256U) & 1023U]; }

static u32 nj_hash(const char *text) {
    u32 hash = 2166136261U;
    for (; text && *text; text++) hash = (hash ^ (u8)*text) * 16777619U;
    return hash;
}

/* A soft round light: core in full up to a third of the radius. */
static void nj_light(int cx, int cy, int radius, u32 tone, u32 strength) {
    int square = radius * radius;
    if (radius <= 0) return;
    u32 step = 65536U * 256U / (u32)square;
    int extent = 0;
    for (int y = cy - radius; y <= cy + radius; y++) {
        if ((u32)y >= NH) continue;
        int dy = y - cy, dy2 = dy * dy;
        if (dy2 >= square) continue;
        /* The strict circle is one exact row span; the edge moves
         * monotonically on either side of its middle. */
        while (extent * extent + dy2 >= square) extent--;
        while ((extent + 1) * (extent + 1) + dy2 < square) extent++;
        int x = cx - extent, end = cx + extent + 1;
        if (x < 0) x = 0;
        if (end > NW) end = NW;
        u32 *out = nj_back + y * NW;
        typedef u32 nj_four __attribute__((vector_size(16), aligned(4), may_alias));
        nj_four dx = {(u32)(x - cx), (u32)(x - cx + 1), (u32)(x - cx + 2), (u32)(x - cx + 3)};
        for (; x + 4 <= end; x += 4, dx += 4U) {
            nj_four fall = (((u32)square - (dx * dx + (u32)dy2)) * step) >> 16;
            fall = (fall * fall) >> 8;
            nj_four share = fall * strength >> 8, keep = 256U - share;
            nj_four under = *(const nj_four *)(out + x);
            nj_four rb = ((under & 0xff00ffU) * keep + (tone & 0xff00ffU) * share) >> 8 & 0xff00ffU;
            nj_four g = ((under & 0x00ff00U) * keep + (tone & 0x00ff00U) * share) >> 8 & 0x00ff00U;
            *(nj_four *)(out + x) = rb | g;
        }
        for (; x < end; x++) {
            int d = (x - cx) * (x - cx) + dy2;
            u32 fall = (u32)(square - d) * step >> 16;
            fall = fall * fall >> 8;
            out[x] = nj_mix(out[x], tone, fall * strength >> 8);
        }
    }
}

/* A filled convex shape, its edges smoothed: four lines a row, x in 1/16. */
struct nj_point { int x, y; };       /* 1/16 pixel */

static void nj_shape(const struct nj_point *point, u32 count, u32 tone, u32 share) {
    static u16 cover[NW + 2];
    int top = 0x7fffffff, bottom = -0x7fffffff, left = 0x7fffffff, right = -0x7fffffff;
    for (u32 i = 0U; i < count; i++) {
        if (point[i].y < top) top = point[i].y;
        if (point[i].y > bottom) bottom = point[i].y;
        if (point[i].x < left) left = point[i].x;
        if (point[i].x > right) right = point[i].x;
    }
    left >>= 4, right = (right >> 4) + 1;
    if (left < 0) left = 0;
    if (right > NW - 1) right = NW - 1;
    top >>= 4, bottom = (bottom >> 4) + 1;
    if (top < 0) top = 0;
    if (bottom > NH - 1) bottom = NH - 1;
    for (int y = top; y <= bottom && left <= right; y++) {
        int any = 0;
        for (u32 line = 0U; line < 4U; line++) {
            int at = y * 16 + 2 + (int)line * 4, from = 0x7fffffff, to = -0x7fffffff;
            for (u32 i = 0U; i < count; i++) {
                struct nj_point a = point[i], b = point[i + 1U < count ? i + 1U : 0U];
                if ((a.y <= at) == (b.y <= at)) continue;
                int x = a.x + (int)((long)(at - a.y) * (b.x - a.x) / (b.y - a.y));
                if (x < from) from = x;
                if (x > to) to = x;
            }
            if (from < 0) from = 0;
            if (to > NW * 16) to = NW * 16;
            if (from >= to) continue;
            int x0 = from >> 4, x1 = to >> 4;
            any = 1;
            if (x0 == x1) {
                cover[x0] = (u16)(cover[x0] + to - from);
                continue;
            }
            cover[x0] = (u16)(cover[x0] + 16 - (from & 15));
            for (int x = x0 + 1; x < x1; x++) cover[x] = (u16)(cover[x] + 16);
            cover[x1] = (u16)(cover[x1] + (to & 15));
        }
        if (!any) continue;
        u32 *out = nj_back + (u32)y * NW;
        for (int x = left; x <= right; x++) {
            u32 c = cover[x];
            if (!c) continue;
            cover[x] = 0;
            out[x] = c >= 64U && share >= 256U ? tone : nj_mix(out[x], tone, c * share >> 6);
        }
        cover[NW] = 0;
    }
}

static void nj_line(int x0, int y0, int x1, int y1, u32 tone, u32 share) {
    int dx = x1 - x0, dy = y1 - y0;
    int n = (dx < 0 ? -dx : dx) > (dy < 0 ? -dy : dy) ? (dx < 0 ? -dx : dx) : (dy < 0 ? -dy : dy);
    for (int i = 0; i <= n; i++)
        nj_dot(x0 + (n ? dx * i / n : 0), y0 + (n ? dy * i / n : 0), tone, share);
}

/* ---- solid things ---- */

/* A shape is a few prisms: an outline, seen from the front, pushed back. */
struct nj_prism {
    const signed char *outline;      /* pairs, -64 to 64, clockwise on screen */
    u8 count;
    signed char back, front;
    u8 tone;                         /* 0: the thing's own colour, else a fixed one */
};

#define NJ_FACE_MAX 96
struct nj_face {
    struct nj_point point[16];
    int depth;
    u32 tone;
    u8 count;
};

/* Turns by yaw around the upright, then leans by pitch, and looks from 5 sizes away. */
static void nj_turn(int x, int y, int z, u32 yaw, u32 pitch, int *out) {
    int sa = nj_sin(yaw), ca = nj_cos(yaw), sb = nj_sin(pitch), cb = nj_cos(pitch);
    int x1 = (x * ca + z * sa) >> 14, z1 = (z * ca - x * sa) >> 14;
    out[0] = x1;
    out[1] = (y * cb - z1 * sb) >> 14;
    out[2] = (z1 * cb + y * sb) >> 14;
}

/* size: pixels across. glass: see-through, with bright edges. */
static void nj_solid(const struct nj_prism *prism, u32 prisms, int cx, int cy, int size,
                     u32 yaw, u32 pitch, u32 own, u32 share, int glass) {
    static const u32 fixed[] = {0, 0xeef1f6U, 0x2b2f3aU, 0xf5cf4aU, 0x9aa4b8U, 0xd9434eU};
    static struct nj_face face[NJ_FACE_MAX];
    static u8 order[NJ_FACE_MAX];
    u32 faces = 0U;
    for (u32 p = 0U; p < prisms; p++) {
        const struct nj_prism *at = &prism[p];
        struct nj_point side[2][16];
        int deep[2][16], turned[2][16][3];
        for (u32 end = 0U; end < 2U; end++)
            for (u32 i = 0U; i < at->count; i++) {
                int *to = turned[end][i];
                nj_turn(at->outline[i * 2], at->outline[i * 2 + 1], end ? at->front : at->back,
                        yaw, pitch, to);
                /* 320 units away: nearer points stand further from the middle. */
                int scale = size * 16 * 320 / (320 - to[2]);
                side[end][i].x = cx * 16 + to[0] * scale / 128;
                side[end][i].y = cy * 16 + to[1] * scale / 128;
                deep[end][i] = to[2];
            }
        /* The front, the back, then one side for each edge. */
        for (u32 f = 0U; f < 2U + at->count && faces < NJ_FACE_MAX; f++) {
            struct nj_face *out = &face[faces];
            int normal[3];
            if (f < 2U) {
                for (u32 i = 0U; i < at->count; i++) {
                    out->point[i] = side[f][f ? i : at->count - 1U - i];
                }
                out->count = at->count;
                out->depth = 0;
                for (u32 i = 0U; i < at->count; i++) out->depth += deep[f][i];
                out->depth /= at->count;
                nj_turn(0, 0, f ? 64 : -64, yaw, pitch, normal);
            } else {
                u32 i = f - 2U, j = i + 1U < at->count ? i + 1U : 0U;
                int ex = at->outline[j * 2] - at->outline[i * 2];
                int ey = at->outline[j * 2 + 1] - at->outline[i * 2 + 1];
                int long_ = (ex < 0 ? -ex : ex) > (ey < 0 ? -ey : ey)
                                ? (ex < 0 ? -ex : ex) + (ey < 0 ? -ey : ey) / 2
                                : (ey < 0 ? -ey : ey) + (ex < 0 ? -ex : ex) / 2;
                if (!long_) continue;
                out->point[0] = side[0][i], out->point[1] = side[0][j];
                out->point[2] = side[1][j], out->point[3] = side[1][i];
                out->count = 4;
                out->depth = (deep[0][i] + deep[0][j] + deep[1][i] + deep[1][j]) / 4;
                nj_turn(ey * 64 / long_, -ex * 64 / long_, 0, yaw, pitch, normal);
            }
            /* Seen from the front? (area of the projected face) */
            long area = 0;
            for (u32 i = 0U; i < out->count; i++) {
                struct nj_point a = out->point[i], b = out->point[i + 1U < out->count ? i + 1U : 0U];
                area += (long)a.x * b.y - (long)b.x * a.y;
            }
            if (!glass && area <= 0) continue;
            /* One light, up and to the left. */
            int lit = 118 + (-normal[0] - 2 * normal[1] + 2 * normal[2]) * 2 / 3;
            if (lit < 60) lit = 60;
            if (lit > 256) lit = 256;
            u32 tone = at->tone ? fixed[at->tone] : own;
            out->tone = lit > 200 ? nj_mix(tone, 0xffffffU, (u32)(lit - 200))
                                  : nj_mix(0x05060aU, tone, (u32)lit + 40U > 256U ? 256U : (u32)lit + 40U);
            order[faces] = (u8)faces;
            faces++;
        }
    }
    /* Far to near. */
    for (u32 i = 1U; i < faces; i++) {
        u8 one = order[i];
        u32 j = i;
        while (j && face[order[j - 1U]].depth > face[one].depth) order[j] = order[j - 1U], j--;
        order[j] = one;
    }
    for (u32 i = 0U; i < faces; i++) {
        struct nj_face *at = &face[order[i]];
        nj_shape(at->point, at->count, at->tone, glass ? share * 46U >> 8 : share);
        if (!glass) continue;
        for (u32 j = 0U; j < at->count; j++) {
            struct nj_point a = at->point[j], b = at->point[j + 1U < at->count ? j + 1U : 0U];
            nj_line(a.x >> 4, a.y >> 4, b.x >> 4, b.y >> 4, nj_mix(at->tone, 0xffffffU, 128U),
                    share * 70U >> 8);
        }
    }
}

/* A colour of its own for each name, so a shelf of games can be told apart. */
static u32 nj_tint(u32 hash) {
    static const u32 tones[] = {0x4f8fe8U, 0xd8575fU, 0x46b98aU, 0xd7a13cU, 0x9a72d6U,
                                0x3fb3c9U, 0xd57abaU, 0x93ad4aU, 0xc97a4bU, 0x6f7fd4U};
    return tones[hash % (sizeof(tones) / sizeof(tones[0]))];
}

/* ---- the dark, and what drifts in it ---- */

#define NJ_FOG 32                    /* cells each way, a tile that repeats */
static u8 nj_fog[NJ_FOG * NJ_FOG];
static int nj_fog_made;

static void nj_make_fog(void) {
    u32 seed = 0x2545f491U;
    static u8 raw[NJ_FOG * NJ_FOG];
    for (u32 i = 0U; i < NJ_FOG * NJ_FOG; i++) {
        seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5;
        raw[i] = (u8)seed;
    }
    for (u32 y = 0U; y < NJ_FOG; y++)
        for (u32 x = 0U; x < NJ_FOG; x++) {
            u32 sum = 0U;
            for (u32 dy = 0U; dy < 3U; dy++)
                for (u32 dx = 0U; dx < 3U; dx++)
                    sum += raw[((y + dy) % NJ_FOG) * NJ_FOG + (x + dx) % NJ_FOG];
            /* Sharpen what the average flattened. */
            int v = ((int)(sum / 9U) - 128) * 2 + 128;
            nj_fog[y * NJ_FOG + x] = (u8)(v < 0 ? 0 : v > 255 ? 255 : v);
        }
    nj_fog_made = 1;
}

/* The ground: a gradient with slow clouds in it. Each cloud cell is 32 pixels. */
static void nj_ground(u32 top, u32 bottom, u32 cloud, u32 t) {
    u32 tone[65], previous = ~0U;
    if (!nj_fog_made) nj_make_fog();
    u32 across = t / 90U, down = t / 210U;
    for (u32 y = 0U; y < NH; y++) {
        u32 base = nj_mix(top, bottom, y * 256U / NH);
        /* Several adjacent rows have the same quantized gradient color. */
        if (base != previous) {
            for (u32 i = 0U; i <= 64U; i++) tone[i] = nj_mix(base, cloud, i);
            previous = base;
        }
        u32 v = y + down, row = v >> 5 & (NJ_FOG - 1U), fy = v & 31U;
        const u8 *upper = nj_fog + row * NJ_FOG;
        const u8 *lower = nj_fog + ((row + 1U) & (NJ_FOG - 1U)) * NJ_FOG;
        u32 *out = nj_back + y * NW;
        u32 u = across & 31U, column = across >> 5;
        u32 x = 0U, a = column & (NJ_FOG - 1U);
        u32 left = upper[a] * (32U - fy) + lower[a] * fy;
        while (x < NW) {
            u32 b = (column + 1U) & (NJ_FOG - 1U);
            /* In 1/1024 of a cell's value, stepped along the row. */
            u32 right = upper[b] * (32U - fy) + lower[b] * fy;
            u32 value = left * (32U - u) + right * u;
            int step = (int)right - (int)left;
            u32 n = 32U - u;
            if (n > NW - x) n = NW - x;
            u32 end = x + n, advance = (u32)step;
            for (; x + 3U < end; x += 4U, value += 4U * advance) {
                out[x] = tone[value >> 12];
                out[x + 1U] = tone[(value + advance) >> 12];
                out[x + 2U] = tone[(value + 2U * advance) >> 12];
                out[x + 3U] = tone[(value + 3U * advance) >> 12];
            }
            for (; x < end; x++, value += advance) out[x] = tone[value >> 12];
            u = 0U;
            left = right; /* The next cell starts on this same edge. */
            column++;
        }
    }
}

/* Cubes of glass that turn and rise, far behind everything. */
static void nj_blocks(u32 t, u32 share) {
    static const signed char square[] = {-40, -40, 40, -40, 40, 40, -40, 40};
    static const struct nj_prism cube[] = {{square, 4, -40, 40, 0}};
    static const struct { u16 x, y; u8 size, speed; } at[] = {
        {90, 80, 54, 7}, {610, 390, 84, 5}, {420, 130, 30, 9}, {180, 420, 40, 8}, {660, 90, 26, 11},
    };
    for (u32 i = 0U; i < sizeof(at) / sizeof(at[0]); i++) {
        u32 rise = (at[i].y + NH + 160U - (t / (200U - at[i].speed * 12U)) % (NH + 160U)) % (NH + 160U);
        nj_solid(cube, 1, at[i].x + (nj_sin(t / 40U + i * 300U) * 18 >> 14), (int)rise - 80,
                 at[i].size, t * at[i].speed / 320U + i * 100U, 90U + i * 40U, 0x8fa8d8U, share, 1);
    }
}

/* ---- letters ---- */

struct nj_font {
    const struct nj_glyph *glyphs;
    const u8 *bits;
    int middle, old_scale;
};

static const struct nj_font nj_big = {nj_big_glyphs, nj_big_bits, NJ_BIG_MIDDLE, 3};
static const struct nj_font nj_mid = {nj_mid_glyphs, nj_mid_bits, NJ_MID_MIDDLE, 2};
static const struct nj_font nj_small = {nj_small_glyphs, nj_small_bits, NJ_SMALL_MIDDLE, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int nj_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static u32 nj_utf8(const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 c = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    for (int i = 1; i <= more; i++) {
        if ((s[i] & 0xc0) != 0x80) {
            *text += 1;
            return '?';
        }
        c = c << 6 | (u32)(s[i] & 0x3f);
    }
    *text += more + 1;
    return c;
}

static const struct nj_glyph *nj_next_glyph(const struct nj_font *font, const char **text) {
    u32 code = nj_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int nj_width(const struct nj_font *font, const char *text) {
    int width = 0;
    if (nj_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += nj_next_glyph(font, &text)->advance;
    return width;
}

/* Draws from x, the middle of the letters at y. Returns where it ended; cuts
 * with three dots what would pass limit. */
static int nj_text(const struct nj_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int top = y - font->middle;
    int end = x + limit, pen = x, cut;
    if (!alpha || limit <= 0) return x;
    if (nj_coded(text)) {
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y < 8 || y > NH - 12) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale,
                          nj_mix(0x101420U, tone, alpha), fits);
        return x + nj_width(font, text);
    }
    text = look_said(text);
    cut = nj_width(font, text) > limit;
    if (cut) {
        end -= 3 * font->glyphs['.' - 32].advance;
        if (end < x) return x;
    }
    u32 color[16], opacity[16];
    int black = (view == VIEW_MENU && !menu_page) || view == VIEW_ADD || view == VIEW_CHOICES;
    u32 edge = black && tone == NJ_CYAN ? 0x09334cU : 0x050911U;
    for (u32 i = 1; i < 16U; i++) {
        color[i] = i <= 5U ? edge : nj_mix(edge, tone, (i - 5U) * 256U / 10U);
        opacity[i] = i <= 4U ? alpha * i * (black ? 12U : 54U) >> 8 : alpha;
        if (black && i > 5U && i < 15U) color[i] = nj_mix(edge, tone, (i - 5U) * (i - 3U) * 256U / 120U);
    }
    while (*text) {
        const struct nj_glyph *g = nj_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        const u8 *bits = font->bits + g->at;
        int at = 0;
        for (int row = 0; row < g->height; row++)
            for (int column = 0; column < g->width; column++, at++) {
                u32 level = bits[at >> 1] >> (at % 2 * 4) & 15U;
                if (level) nj_dot(pen + g->left + column, top + g->top + row,
                                  color[level], opacity[level]);
            }
        pen += g->advance;
    }
    if (cut) pen = nj_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note or a hint. */
static const char *nj_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (nj_coded(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = !sentence && (c == ' ' || c == '&' || c == '/');
        out[length++] = c;
    }
    out[length] = 0;
    for (u32 i = 0U; i < sizeof(kept) / sizeof(kept[0]); i++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[i][0][n] && out[at + n] == kept[i][0][n]) n++;
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') ||
                (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *nj_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (nj_coded(name)) return name;
    for (const char *at = name; *at; at++)
        if (*at >= 'a' && *at <= 'z') return name;
    for (; name[length] && length + 1U < size; length++) out[length] = name[length];
    out[length] = 0;
    while (word < length) {
        u32 end = word;
        int roman = 1;
        while (end < length && out[end] != ' ') {
            char c = out[end];
            if (c != 'I' && c != 'V' && c != 'X') roman = 0;
            end++;
        }
        int lower = word > 1U && end < length && out[word - 2U] != '-' &&
                    (string_starts_with(out + word, "OF ") || string_starts_with(out + word, "THE ") ||
                     string_starts_with(out + word, "AND ") || string_starts_with(out + word, "IN ") ||
                     string_starts_with(out + word, "TO ") || string_starts_with(out + word, "A "));
        if (!roman)
            for (u32 i = word + (lower ? 0U : 1U); i < end; i++)
                if (out[i] >= 'A' && out[i] <= 'Z' && out[i - 1U] != '-' && out[i - 1U] != '(')
                    out[i] = (char)(out[i] + 32);
        word = end + 1U;
    }
    return out;
}

static const char *nj_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return nj_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        return look_system_name(name, out, size);
    }
    return nj_name(name, out, size);
}

static const char *nj_word(u32 word, char *out, u32 size) {
    return nj_case(menu_word[word], out, size, 1);
}

/* ---- the time ---- */

struct nj_date { u32 year, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days), and back. */
static struct nj_date nj_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct nj_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long nj_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long nj_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = nj_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? nj_days((long)year + 1, 1, 1) : nj_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long nj_offset(long utc) {
    u32 hash = nj_hash(nj_time.zone), low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    u32 year = nj_date_of(utc + rule->std * 60L).year;
    long start = nj_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    long end = nj_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* Read the Clock settings once, after applications are ready. */
static void nj_read_clock(void) {
    char text[1024];
    long count;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(nj_time.zone) && line[5 + n] > ' ') {
                nj_time.zone[n] = line[5 + n];
                n++;
            }
            nj_time.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) nj_time.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

static void nj_qfill(int x, int y, int w, int h, u32 tone);
static __attribute__((noinline)) void nj_slab(int x0, int y0, int x1, int y1, int r, u32 tone);

/* The hour and the battery, top right. */
BAR_PUT(nightjar_mark_put, nj_dot(x, y, colour, share))

static void nj_status(void) {
    struct timespec clock = {0, 0};
    char text[16];
    u32 length = 0U;
    int x = 692;
    u32 color = nj_grid_view() ? 0xd4d9dfU : 0xb6bbc9U;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 tone = charging_state == 1 ? 0x8ee08eU : color;
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        x -= nj_width(&nj_small, text);
        (void)nj_text(&nj_small, x, 28, text, tone, 256U, 60);
        x -= 34;
        nj_slab(x - 1, 20, x + 26, 36, 4, 0x101423U);
        nj_slab(x, 21, x + 23, 35, 3, tone);
        nj_qfill(x + 23, 25, 2, 6, tone);
        nj_slab(x + 2, 23, x + 21, 33, 1, 0x101423U);
        nj_qfill(x + 3, 24, (battery_percent * 17 + 50) / 100, 8, tone);
        x -= 13;
    }
    x = draw_bar_smooth(nightjar_mark_put, x + 6, 19, color, BAR_REGULAR) - 16;
    if (!nj_files_ready || !bar_clock()) return;
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&clock, 0, 0, 0, 0);
    struct nj_date now = nj_date_of((long)clock.sec + nj_offset((long)clock.sec));
    u32 hour = nj_time.twelve ? (now.hour % 12U ? now.hour % 12U : 12U) : now.hour;
    length = append_number(text, 0U, hour);
    text[length++] = ':';
    if (now.minute < 10U) text[length++] = '0';
    length = append_number(text, length, now.minute);
    if (nj_time.twelve) {
        text[length++] = ' ';
        text[length++] = now.hour < 12U ? 'A' : 'P';
        text[length++] = 'M';
    }
    text[length] = 0;
    x -= nj_width(&nj_small, text);
    (void)nj_text(&nj_small, x, 28, text, color, 256U, 120);
}

static void nj_key_dot(int x, int y, int w, int h, u32 tone) { for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) nj_dot(column, row, tone, 256U); }
/* A dark cap, with the letter or mark of the chosen button layout. */
static void nj_key(int cx, int cy, const char *button) {
    u32 fill = bird_key_fill(button, 0x0b1020U);
    u32 hue = *button == 'A' ? 0x98baffU : *button == 'B' ? 0xff8d85U :
              *button == 'Y' ? 0x76eaceU : 0xf4b9e6U;
    u32 ink = bird_key_ink(button, hue);
    for (int y = -13; y <= 13; y++)
        for (int x = -13; x <= 13; x++) {
            int d = x * x + y * y;
            if (d >= 182) continue;
            u32 c = d < 138 ? fill : nj_mix(fill, y < 0 ? 0xf2faffU : 0U, y < 0 ? 66U : 154U);
            nj_dot(cx + x, cy + y, c, d <= 156 ? 256U : (u32)(182 - d) * 9U);
        }
    const char *mark = bird_key_mark(button);
    int width = nj_width(&nj_mid, mark);
    if (width) (void)nj_text(&nj_mid, cx - width / 2, cy + 1, mark, ink, 256U, 26);
    else bird_key_over(button, cx, cy, 24, ink, nj_key_dot);
}

struct nj_hint { const char *button, *label; char text[48]; int width; };

static int nj_start_hint(void) {
    return view == VIEW_SYSTEMS && selected_note() == menu_word[WORD_OPTIONS_HINT] &&
           string_starts_with(menu_word[WORD_OPTIONS_HINT], "START: ") &&
           pending_launch.kind == PENDING_LAUNCH_NONE;
}

static int nj_unresolved(u32 item);

static void nj_footer(void) {
    struct nj_hint hint[4];
    const char *action = selected_action();
    int home = view == VIEW_MENU && !menu_page;
    int pending = pending_launch.kind != PENDING_LAUNCH_NONE;
    int n = 0;
    if (home && nj_files_ready && nj_unresolved(item_on_row(selection)) && !tile_waits(selection)) action = 0;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        hint[n++] = (struct nj_hint){.button = "A", .label = menu_word[WORD_REPLACE]};
        hint[n++] = (struct nj_hint){.button = "B", .label = menu_word[WORD_KEEP]};
    } else {
        int random = random_scope() != RANDOM_NONE;
        if (action) hint[n++] = (struct nj_hint){.button = "A", .label = action};
        if (!home) hint[n++] = (struct nj_hint){.button = "B", .label = menu_word[view == VIEW_SEARCH && search_length &&
                                                   selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]};
        if (selected_can_be_favorite() || selected_can_go_home())
            hint[n++] = (struct nj_hint){.button = "Y", .label = menu_word[home || on_collection_row() ? WORD_EDIT : WORD_ADD_TO]};
        if (random) hint[n++] = (struct nj_hint){.button = "X", .label = menu_word[WORD_RANDOM]};
    }
    for (int i = 0; i < n; i++)
        hint[i].label = nj_case(hint[i].label, hint[i].text, sizeof(hint[i].text), 1);
    const struct nj_font *font = &nj_mid;
    int gap = n > 3 ? 36 : 52, span = 0;
    int start = nj_start_hint();
    char detail[64];
    const char *options = start ? nj_case(menu_word[WORD_OPTIONS_HINT] + 7, detail, sizeof(detail), 1) : "";
    int extra = start ? 64 + nj_width(&nj_small, options) : 0;
    if (start) gap = 20;
    for (;;) {
        span = 0;
        for (int i = 0; i < n; i++) {
            hint[i].width = nj_width(font, hint[i].label);
            span += 33 + hint[i].width + (i ? gap : 0);
        }
        if (span + extra + (start ? gap : 0) <= (pending ? 488 : 666) || font == &nj_small) break;
        font = &nj_small;
        gap = 18;
    }
    if (span > 654) {
        int room = (654 + gap) / n - gap - 33;
        span = 0;
        for (int i = 0; i < n; i++) {
            if (hint[i].width > room) hint[i].width = room;
            span += 33 + hint[i].width + (i ? gap : 0);
        }
    }
    int include = start && span + extra + gap <= 672;
    int x = pending ? 690 - span : (NW - span - (include ? extra + gap : 0)) / 2;
    if (pending && x > 150) {
        char title[48];
        const char *head = nj_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                 ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title), 0);
        int end = nj_text(&nj_small, 28, 449, head, NJ_YELLOW, 240U, 120);
        if (x - end >= 62)
            (void)nj_text(&nj_small, end + 10, 449, pending_launch_name(&pending_launch),
                          NJ_WHITE, 220U, x - end - 26);
    }
    /* Leave each button in place as actions come and go on Home.
     * Longer translations keep the measured spacing above. */
    int fixed = home && !pending && pending_replacement != PENDING_REPLACEMENT_CONFIRM;
    for (int i = 0; i < n; i++)
        if (hint[i].width > (*hint[i].button == 'Y' ? 78 : 107)) fixed = 0;
    for (int i = 0; i < n; i++) {
        if (fixed) x = *hint[i].button == 'A' ? 241 : *hint[i].button == 'Y' ? 398 : 529;
        nj_key(x + 13, 449, hint[i].button);
        (void)nj_text(font, x + 33, 449, hint[i].label, NJ_WHITE, 256U, hint[i].width);
        x += hint[i].width + 33 + gap;
    }
    if (start) {
        int y = include ? 449 : 420;
        if (!include) x = (NW - extra) / 2;
        nj_slab(x, y - 11, x + 57, y + 12, 11, 0x0b1020U);
        (void)nj_text(&nj_small, x + 8, y, "Start", 0xd2d7e8U, 256U, 52);
        (void)nj_text(&nj_small, x + 64, y, options, NJ_WHITE, 256U, 360);
    }
}

/* ---- pages of the tree: a list beside twelve rods of glass ---- */


#include "solid.h"
#include "models.h"
#include "icons.h"
#include "home.h"
#include "glass.h"

/* The page's own name, and the pages above it, top left. */
static void nj_trail(u32 node, int extra, const char *last) {
    u32 chain[6], deep = 0U;
    for (u32 at = node; at && deep < 6U; at = menu_parent(at)) chain[deep++] = at;
    int x = 28;
    while (deep) {
        char words[64];
        u32 at = chain[--deep];
        const char *name = nj_case(menu_node_label(at), words, sizeof(words), 0);
        int final = !deep && !extra;
        x = nj_text(&nj_small, x, 28, name, final ? NJ_YELLOW : NJ_GREY, 256U, 200);
        if (!final) x = nj_text(&nj_small, x + 8, 28, "/", NJ_GREY, 160U, 20) + 8;
    }
    if (extra) (void)nj_text(&nj_small, x, 28, last, NJ_YELLOW, 256U, 260);
}

static const char *nj_row_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    label = node->label;
    text += string_length(label) < string_length(text) ? string_length(label) : 0U;
    while (*text == ' ') text++;
    *name = label;
    return text;
}

static void nj_page(u32 t) {
    u32 count = menu_row_count;
    u32 first = count <= 9U || selection < 5U ? 0U : selection - 4U;
    if (first && first + 9U > count) first = count - 9U;
    u32 shown = count - first > 9U ? 9U : count - first;
    int gap = shown > 7U ? 34 : 39;
    int middle = 492;
    int adjustable = selected_kind() == MENU_KIND_SETTING;
    int top = 249 - ((int)shown - 1) * gap / 2 - (adjustable ? 14 : 0);
    nj_rods(t, selection);
    char caption[96];
    const char *page = nj_case(menu_node_label(menu_page), caption, sizeof(caption), 0);
    nj_center(nj_width(&nj_big, page) <= 395 ? &nj_big : &nj_mid, middle,
              top - 49, page, NJ_YELLOW, 256U, 402);
    if (menu_parent(menu_page)) nj_trail(menu_parent(menu_page), 0, "");
    if (first) nj_wedge(middle + 191, top - 22, 0, -1, NJ_GREY);
    if (first + shown < count)
        nj_wedge(middle + 191, top + ((int)shown - 1) * gap + (adjustable ? 44 : 21), 0, 1, NJ_GREY);
    for (u32 i = first; i < first + shown; i++) {
        char words[96], shown_value[64];
        u32 item = item_on_row(i);
        const char *name = item_name(item);
        if (!name) continue;
        const char *value = nj_row_value(item, &name);
        int y = top + (int)(i - first) * gap + (adjustable && i > selection ? 29 : 0);
        int chosen = i == selection;
        u32 tone = chosen ? NJ_CYAN : 0xbfc0ccU, alpha = row_is_muted(i) ? 136U : 256U;
        const char *title = nj_case(name, words, sizeof(words), 0);
        if (chosen) {
            nj_light(middle, y, 43, 0x1251a0U, 84U);
            if (adjustable) {
                nj_wedge(303, y + 25, -1, 0, NJ_WHITE);
                nj_wedge(681, y + 25, 1, 0, NJ_WHITE);
            }
        }
        if (value && menu_node[item & ITEM_INDEX].kind == MENU_KIND_INFO) {
            const char *v = nj_case(value, shown_value, sizeof(shown_value), 0);
            int width = nj_width(&nj_small, v);
            if (width > 176) width = 176;
            (void)nj_text(&nj_mid, 301, y, title, tone, alpha, 365 - width);
            (void)nj_text(&nj_small, 683 - width, y, v, chosen ? NJ_WHITE : NJ_GREY, alpha, width);
        } else {
            nj_center(&nj_mid, middle, y, title, tone, alpha, 392);
            if (value && chosen) {
                const char *v = nj_case(value, shown_value, sizeof(shown_value), 0);
                nj_center(&nj_mid, middle, y + 26, v, NJ_WHITE, alpha, 336);
            }
        }
    }
    const char *note = selected_note();
    if (note) {
        char words[128];
        nj_center(&nj_small, 360, 411, nj_case(note, words, sizeof(words), 1), NJ_WHITE, 235U, 646);
    }
}

/* ---- the browser: a grid of things, as on a memory card ---- */

#define NJ_ROWS 3U
#define NJ_COLUMNS 5U
#define NJ_GRID_TOP 87               /* the rows of the screen the things move in */
#define NJ_GRID_END 411

static u32 ni_turn_t, ni_turn_item = ~0U; /* when the chosen one began to turn */
static u32 ni_left_item = ~0U, ni_left_at; /* the one just left */
#define NJ_FAN_MS 280U               /* a new grid spreads out from its middle */
#define NJ_BACK_MS 240U

static int nj_grid_view(void) {
    return view != VIEW_MENU && view != VIEW_ADD && view != VIEW_CHOICES && view != VIEW_SEARCH;
}

static u32 nj_columns(void) { return NJ_COLUMNS; }

/* The wall behind: four corners' colours run into each other, with a grain of
 * one step so that the slow change shows no bands. */
static void ni_wall(int y0, int y1, u32 tl, u32 tr, u32 bl, u32 br) {
    static const u8 grain[2][2] = {{1, 3}, {4, 2}};
    for (int y = y0; y < y1; y++) {
        u32 down = (u32)y * 256U / NH;
        u32 a = nj_mix(tl, bl, down), b = nj_mix(tr, br, down);
        int r = (int)(a >> 16 & 255U) << 16, g = (int)(a >> 8 & 255U) << 16, bb = (int)(a & 255U) << 16;
        int dr = (((int)(b >> 16 & 255U) << 16) - r) / NW, dg = (((int)(b >> 8 & 255U) << 16) - g) / NW;
        int db = (((int)(b & 255U) << 16) - bb) / NW;
        u32 *out = nj_back + (u32)y * NW;
        const u8 *row = grain[y & 1];
        for (int x = 0; x < NW; x++, r += dr, g += dg, bb += db) {
            int n = row[x & 1] << 13;
            out[x] = (u32)((r + n) >> 16) << 16 | (u32)((g + n) >> 16) << 8 | (u32)((bb + n) >> 16);
        }
    }
}

static void ni_browser_wall(int y0, int y1) {
    ni_wall(y0, y1, 0xb2c8d8U, 0x485048U, 0x8098b4U, 0x151417U);
}

/* A small memory card, drawn flat beside the page's name. */
static void ni_card_mark(int x, int y) {
    nj_slab(x + 2, y + 3, x + 26, y + 35, 4, 0x2a2c30U);
    nj_slab(x, y, x + 24, y + 32, 4, 0x16181dU);
    nj_qfill(x + 5, y + 4, 14, 8, 0x50545eU);
    for (int i = 0; i < 4; i++) nj_qfill(x + 4 + i * 5, y + 27, 3, 5, 0xc8a850U);
}

static void ni_arrow(int cx, int y, int up) {
    struct nj_point at[3] = {{(cx - 12) * 16, y * 16}, {(cx + 12) * 16, y * 16},
                             {cx * 16, (up ? y - 11 : y + 11) * 16}};
    nj_shape(at, 3U, 0x2f5be0U, 256U);
}

/* A line of text ending at x. nj_text already draws its shadow. */
static void ni_text_right(const struct nj_font *font, int x, int y, const char *text, u32 tone,
                          int limit) {
    int width = nj_width(font, text);
    if (width > limit) width = limit;
    (void)nj_text(font, x - width, y, text, tone, 256U, width + 4);
}

static void ni_text(const struct nj_font *font, int x, int y, const char *text, u32 tone, int limit) {
    (void)nj_text(font, x, y, text, tone, 256U, limit);
}

/* A name in two lines at most, broken between words, ending at x. */
static void ni_name(int x, int y, const char *name, u32 tone) {
    char first[96];
    u32 cut = 0U, n = 0U;
    while (name[n] && n < sizeof(first) - 1U) first[n] = name[n], n++;
    first[n] = 0;
    if (nj_width(&nj_mid, first) > 330) {
        for (u32 i = n; i; i--) {
            if (first[i] != ' ') continue;
            first[i] = 0;
            if (nj_width(&nj_mid, first) <= 330) {
                cut = i;
                break;
            }
            first[i] = ' ';
        }
    }
    ni_text_right(&nj_mid, x, cut ? y - 7 : y, first, tone, 340);
    if (cut) ni_text_right(&nj_mid, x, y + 17, name + cut + 1U, tone, 340);
}

/* The things themselves: what moves. */
/* what: NI_ALL, or the others alone, or the chosen one alone. */
enum { NI_ALL, NI_OTHERS, NI_ONE };
static void ni_grid(u32 t, u64 now, int what) {
    u32 count = current_count();
    u32 row_of = count ? selection / NJ_COLUMNS : 0U;
    u32 rows = (count + NJ_COLUMNS - 1U) / NJ_COLUMNS;
    if (row_of < nj_at.first) nj_at.first = row_of;
    if (row_of >= nj_at.first + NJ_ROWS) nj_at.first = row_of - NJ_ROWS + 1U;
    if (rows <= NJ_ROWS) nj_at.first = 0U;
    else if (nj_at.first > rows - NJ_ROWS) nj_at.first = rows - NJ_ROWS;
    u32 since = (u32)(now - nj_at.moved), grown = since >= NJ_MOVE_MS ? 256U : since * 256U / NJ_MOVE_MS;
    u32 came = (u32)(now - nj_at.changed), fan = came >= NJ_FAN_MS ? 256U : came * 256U / NJ_FAN_MS;
    fan = 256U - ((256U - fan) * (256U - fan) >> 8); /* fast, then settling */
    grown = 256U - ((256U - grown) * (256U - grown) >> 8);
    if (!count) {
        (void)nj_text(&nj_mid, 40, 240, menu_word[WORD_LOADING], NJ_WHITE, 200U, 400);
        return;
    }
    ni_stamp++;
    for (u32 pass = what == NI_ONE; pass < (what == NI_OTHERS ? 1U : 2U); pass++) /* the chosen one last */
        for (u32 row = nj_at.first; row < nj_at.first + NJ_ROWS; row++)
            for (u32 column = 0U; column < NJ_COLUMNS; column++) {
                u32 i = row * NJ_COLUMNS + column;
                if (i >= count) break;
                int chosen = i == selection;
                if ((u32)chosen != pass) continue;
                u32 item = item_on_row(i);
                struct ni_slot *s = ni_for(item);
                int cx = 128 + (int)column * 116, cy = 147 + (int)(row - nj_at.first) * 104;
                cx = 360 + ((cx - 360) * (int)(128U + fan / 2U) >> 8);
                cy = 251 + ((cy - 251) * (int)(128U + fan / 2U) >> 8);
                u32 share = (row_is_muted(i) ? 110U : 256U) * (64U + fan * 3U / 4U) >> 8;
                int fresh = 0;
                if (chosen && ni_turn_item != item) {
                    ni_left_item = ni_turn_item, ni_left_at = t;
                    ni_turn_item = item, ni_turn_t = t;
                    fresh = 1; /* the press shows at once, with the kept picture */
                }
                if (chosen) {
                    u32 age = t - ni_turn_t;
                    int bob = nj_sin(age * 2U / 3U) * 3 >> 14;
                    if (!s->fine && s->model_due) fresh = 1;
                    if (!fresh) {
                        ni_screen(s, t * 2U);
                        ni_turn(s, NI_CHOSEN, 98.0f + (float)(grown * 15U >> 8) +
                                (float)(nj_sin(grown * 2U) * 5 >> 14), age);
                    }
                    /* Keep the glow behind the shell, including on the brightest frames. */
                    nj_light(cx, cy + 4, 82, 0xfffaf0U, (u32)(204 + (nj_sin(t / 2U) * 28 >> 14)) * grown >> 8);
                    nj_light(cx, cy + 4, 52, 0xffffffU, 174U * grown >> 8);
                    if (!fresh) ni_shade(ni_front, NI_CHOSEN, cx - NI_CHOSEN / 2 + 3,
                                         cy - NI_CHOSEN / 2 + bob + 5, 126U * share >> 8);
                    if (fresh) ni_put(s->sprite, NI_CELL, cx - NI_CELL / 2, cy - NI_CELL / 2, share);
                    else ni_put(ni_front, NI_CHOSEN, cx - NI_CHOSEN / 2, cy - NI_CHOSEN / 2 + bob, share);
                } else {
                    if (item == ni_left_item && t - ni_left_at < NJ_BACK_MS) /* its light goes out */
                        nj_light(cx, cy + 4, 70, 0xfff8e8U,
                                 190U * (NJ_BACK_MS - (t - ni_left_at)) / NJ_BACK_MS);
                    ni_put(s->sprite, NI_CELL, cx - NI_CELL / 2, cy - NI_CELL / 2, share);
                }
                if (view != VIEW_FAVORITES && is_item_favorite(item)) {
                    nj_light(cx + 38, cy - 34, 11, NJ_YELLOW, 200U);
                    nj_light(cx + 38, cy - 34, 4, 0xffffffU, 256U);
                }
            }
    if (what == NI_ONE) return;
    if (nj_at.first) ni_arrow(360, 108, 1);
    if (nj_at.first + NJ_ROWS < rows) ni_arrow(360, 408, 0);
}

/* The words round them. */
static void nj_browser(u32 t, u64 now) {
    u32 count = current_count();
    char words[96], title[128], place[16];
    const char *in;
    if (view == VIEW_GAMES)
        in = nj_title(ITEM_SYSTEM | active_system, words, sizeof(words));
    else if (view == VIEW_MEDIA_ENTRIES)
        in = nj_title(ITEM_CATEGORY | active_media_category, words, sizeof(words));
    else if (view == VIEW_COLLECTION)
        in = nj_name(open_name, words, sizeof(words));
    else
        in = nj_case(menu_node_label(view_node()), words, sizeof(words), 0);
    ni_card_mark(36, 26);
    ni_text(&nj_mid, 74, 32, in, 0xf2f2eeU, 300);
    ni_grid(t, now, NI_ALL);
    if (!count) return;
    u32 length = append_number(place, 0U, selection + 1U);
    place[length++] = ' ', place[length++] = '/', place[length++] = ' ';
    length = append_number(place, length, count);
    place[length] = 0;
    ni_text(&nj_small, 74, 56, place, 0xf4f5f6U, 200);

    u32 item = item_on_row(selection);
    ni_name(689, 57, nj_title(item, title, sizeof(title)), 0xe9ef7bU);

    const char *under = selected_note();
    struct look_lines told;
    if (nj_start_hint()) return;
    if (under) {
        const char *note = nj_case(under, words, sizeof(words), 1);
        int w = nj_width(&nj_small, note);
        ni_text(&nj_small, w > 640 ? 40 : 360 - w / 2, 420, note, NJ_WHITE, 640);
    }
    else if (view != VIEW_ADD && look_lines(&told, in_small)) {
        u32 n = 0U;
        for (const char *p = told.who; *p && n < sizeof(title) - 1U; p++) title[n++] = *p;
        if (told.who[0] && told.what[0] && n < sizeof(title) - 4U) title[n++] = ' ', title[n++] = '-', title[n++] = ' ';
        for (const char *p = told.what; *p && n < sizeof(title) - 1U; p++) title[n++] = *p;
        title[n] = 0;
        int width = nj_width(&nj_small, title);
        if (width > 640) width = 640;
        ni_text(&nj_small, 360 - width / 2, 420, title, 0xe6e8e2U, width + 4);
    } else if (item < ITEM_MEDIA && view != VIEW_GAMES) {
        const char *system = nj_title(ITEM_SYSTEM | catalog_entry_system(item), words, sizeof(words));
        ni_text(&nj_small, 360 - nj_width(&nj_small, system) / 2, 420, system, 0xe6e8e2U, 640);
    }
}

/* ---- the screens with a shape of their own ---- */

static void nj_bar(int x, int y, int width, int height, u32 share) {
    for (int row = y; row < y + height; row++)
        for (int column = x; column < x + width; column++) nj_dot(column, row, NJ_CYAN, share);
}

/* A check stays beside each collection this item belongs to. */
static void nj_check(int x, int y) {
    struct nj_point tick[] = {{-104, -4}, {-76, -32}, {-32, 12}, {-32, 72},
                              {-32, 12}, {82, -102}, {110, -74}, {-32, 72}};
    nj_light(x, y, 18, 0xb8942aU, 86U);
    for (u32 i = 0; i < 8U; i++) tick[i].x += x * 16, tick[i].y += y * 16;
    nj_shape(tick, 4, NJ_YELLOW, 256U);
    nj_shape(tick + 4, 4, NJ_YELLOW, 256U);
}

/* "Add to", Home's Edit and a game's emulator and power. */
static void nj_options(u32 t) {
    char title[128], words[96], head[64];
    u32 item = view == VIEW_ADD ? add_item : choices.item;
    ni_stamp++;
    struct ni_slot *one = nj_single = ni_for(item);
    u32 since = (u32)(boot_ms() - nj_at.changed);
    int x = 178, y = 204;
    nj_light(x, y, 119, 0x274780U, 150U);
    nj_orbit(x, y, t, 1);
    if (one->fine) {
        if (since <= NJ_FRAME_MS) ni_put(one->sprite, NI_CELL, x - NI_CELL / 2, y - NI_CELL / 2, 256U);
        else {
            ni_screen(one, t);
            int side = nj_home_side(one);
            ni_turn(one, side, nj_home_size(one), since);
            int lift = nj_rim(ni_front, side, one);
            ni_put(ni_front, side, x - side / 2, y - side / 2 + lift, 256U);
        }
    }
    nj_title_center(x, 376, nj_title(item, title, sizeof(title)), 306, NJ_WHITE, 256U);
    if (view == VIEW_ADD) {
        u32 count = add_rows(), visible = count < 7U ? count : 7U;
        u32 first = selection > 3U ? selection - 3U : 0U;
        if (first > count - visible) first = count - visible;
        int top = 248 - ((int)visible - 1) * 21;
        nj_center(&nj_mid, 510, top - 55, nj_word(add_tile < HOME_MAX ? WORD_EDIT : WORD_ADD_TO,
                                                  head, sizeof(head)), NJ_YELLOW, 256U, 300);
        for (u32 i = first; i < first + visible; i++) {
            int row = top + (int)(i - first) * 42, chosen = i == selection;
            const char *name = nj_title(item_on_row(i), words, sizeof(words));
            const struct nj_font *font = chosen && nj_width(&nj_big, name) <= 300 ? &nj_big : &nj_mid;
            int width = nj_width(font, name);
            if (width > 300) width = 300;
            if (chosen) {
                nj_light(488, row, 38, 0x08548cU, 68U);
                nj_light(532, row, 38, 0x08548cU, 68U);
            }
            nj_center(font, 510, row, name, chosen ? NJ_CYAN : NJ_GREY, 256U, 300);
            if (add_row_is_member(i)) nj_check(530 + width / 2, row);
        }
        if (count > visible) {
            char index[20];
            u32 n = append_number(index, 0, selection + 1U);
            n = append_text(index, n, " / ");
            n = append_number(index, n, count);
            index[n] = 0;
            nj_center(&nj_small, 510, 410, index, NJ_GREY, 236U, 150);
        }
        return;
    }
    for (u32 row = 0U; row < current_count(); row++) {
        const char *value = nj_case(row ? choices_power_text() : choices_core_text(),
                                    words, sizeof(words), 0);
        int mid = 183 + (int)row * 108;
        int fixed = !row && !choices.emulators, chosen = row == selection;
        nj_center(&nj_mid, 510, mid - 36, nj_word(row ? WORD_POWER : WORD_EMULATOR, head, sizeof(head)),
                  NJ_YELLOW, 256U, 268);
        nj_center(&nj_mid, 510, mid, value, chosen ? NJ_CYAN : NJ_WHITE, fixed ? 150U : 256U, 280);
        if (chosen && !fixed) {
            nj_center(&nj_mid, 349, mid, "<", NJ_CYAN, 256U, 20);
            nj_center(&nj_mid, 671, mid, ">", NJ_CYAN, 256U, 20);
        }
    }
    const char *note = choices_note();
    if (note) nj_center(&nj_small, 510, 373, nj_case(note, words, sizeof(words), 1), NJ_GREY, 256U, 350);
}

/* Search: what was typed, four finds and the keys. */
static void nj_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    nj_trail(view_node(), 0, "");
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = nj_text(&nj_big, 40, 66, text, NJ_WHITE, 256U, 540);
        nj_bar(end + 3, 55, 2, 24, 220U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)nj_text(&nj_small, 680 - nj_width(&nj_small, text), 70, text, NJ_GREY, 256U, 80);
    } else {
        char hint[48];
        (void)nj_text(&nj_mid, 40, 66, nj_word(WORD_SEARCH_HINT, hint, sizeof(hint)), NJ_GREY,
                      256U, 440);
    }
    nj_bar(40, 92, 640, 1, 90U);
    if (length && !search_count) {
        char words[48];
        (void)nj_text(&nj_mid, 92, 122, nj_word(WORD_NO_MATCH, words, sizeof(words)), NJ_GREY,
                      256U, 400);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 118 + (int)i * 34;
        u32 row = first + i;
        if (row == selection) nj_light(66, y, 7, 0xffffffU, 256U);
        (void)nj_text(&nj_mid, 92, y, nj_title(item_on_row(row), title, sizeof(title)),
                      row == selection ? NJ_CYAN : NJ_GREY, 256U, 576);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 278 + (int)search_key_row(key) * 40;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : nj_word(key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE,
                                      word, sizeof(word));
        const struct nj_font *font = wide ? &nj_small : &nj_mid;
        if (lit) nj_light(x + width / 2, y, 30, NJ_CYAN, 160U);
        (void)nj_text(font, x + (width - nj_width(font, label)) / 2, y, label,
                      lit ? NJ_WHITE : NJ_GREY, 256U, width);
    }
}

/* ---- the opening: towers of light ---- */

static void nj_towers(u32 since) {
    static const signed char square[] = {-10, -64, 10, -64, 10, 64, -10, 64};
    static const struct nj_prism tower[] = {{square, 4, -10, 10, 0}};
    u32 rise = since >= 900U ? 256U : since * 256U / 900U;
    u32 gone = NJ_OPENING_MS > since ? (NJ_OPENING_MS - since) * 256U / 700U : 0U;
    if (gone > 256U) gone = 256U;
    /* Back rows first. */
    for (u32 row = 0U; row < 4U; row++)
        for (u32 column = 0U; column < 9U; column++) {
            u32 seed = (row * 31U + column * 17U) * 2654435761U;
            int height = 30 + (int)(seed >> 24) / 2 + (int)row * 14;
            height = height * (int)rise >> 8;
            int spread = 66 + (int)row * 22;
            int x = 360 + ((int)column - 4) * spread;
            int foot = 270 + (int)row * 60 + (int)since / 24;
            if (height < 4) continue;
            nj_solid(tower, 1, x, foot - height / 2, height, 100U + since / 12U, 1024U - 70U,
                     0x6f8fd8U, (x > 420 ? gone / 3U : gone) * (110U + row * 40U) >> 8, 0);
            nj_light(x, foot - height, 10 + (int)row * 3, 0xbfd8ffU, (x > 420 ? gone / 3U : gone) * 150U >> 8);
        }
}

/* ---- the frame ---- */

/* How far the screen has faded in after a change, 0 to 256. */
static u32 nj_fade(u64 now) {
    u32 since = (u32)(now - nj_at.changed);
    return since >= NJ_MOVE_MS ? 256U : 96U + since * 160U / NJ_MOVE_MS;
}

static void nj_present(int y0, int y1) {
    u32 show = 0U;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &show);
    {
        const u64 *from = (const u64 *)(nj_back + (u32)y0 * NW);
        volatile u64 *to = (volatile u64 *)fb + (u32)y0 * NW / 2U;
        BIRD_PROFILE_RECTANGLE(0, y0, NW, y1 - y0);
        for (u32 n = NW * (u32)(y1 - y0) / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
}

static void nj_compose(void) {
    u64 now = boot_ms();
    nj_still_ok = 0;
    u32 t = nj_clock_ms + 4000U;
    volatile u8 *display = fb;
    u32 place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    int home = view == VIEW_MENU && !menu_page;
    u32 opening = 0U;
    if (!nj_at.seen) {
        nj_at.seen = 1;
        nj_at.view = view, nj_at.place = place, nj_at.selection = selection;
        nj_at.changed = nj_at.moved = 0U;
    }
    if (view != nj_at.view || place != nj_at.place) {
        nj_at.changed = nj_at.moved = now - NJ_FRAME_MS;
        nj_at.first = 0U;
        nj_at.direction = 0;
    } else if (selection != nj_at.selection) {
        nj_at.moved = now - NJ_FRAME_MS;
        nj_at.direction = selection == nj_at.selection + 1U || (!selection && nj_at.selection + 1U == menu_row_count)
                              ? 1 : selection + 1U == nj_at.selection || (!nj_at.selection && selection + 1U == menu_row_count)
                              ? -1 : 0;
    }
    nj_at.view = view, nj_at.place = place, nj_at.selection = selection;
    if (nj_opening_at) {
        opening = (u32)(now - nj_opening_at);
        if (opening >= NJ_OPENING_MS || !home) nj_opening_at = 0U, opening = 0U;
    }
    nj_single = 0;
    if (nj_grid_view())
        ni_browser_wall(0, NH);
    else if (home || view == VIEW_ADD || view == VIEW_CHOICES)
        nj_qfill(0, 0, NW, NH, 0x030408U);
    else
        nj_ground(0x29223eU, 0x1d1e3bU, 0x9982c5U, t);
    if (view == VIEW_SEARCH) nj_blocks(t, 72U);
    if (nj_opening_at) nj_towers(opening);
    fb = (volatile u8 *)nj_back;
    if (view == VIEW_SEARCH) nj_search();
    else if (view == VIEW_ADD || view == VIEW_CHOICES) nj_options(t);
    else if (home) nj_home(t, now);
    else if (view == VIEW_MENU) nj_page(t);
    else nj_browser(t, now);
    nj_footer();
    nj_status();
    fb = display;
    u32 show = nj_fade(now);
    if (show < 256U)
        for (u32 i = 0U; i < NW * NH; i++) nj_back[i] = nj_mix(0U, nj_back[i], show);
    nj_present(0, NH);
}

/* The grid without its chosen thing, kept while only that one moves. */
static u32 nj_still[NW * NH] __attribute__((aligned(4096)));
#define NJ_REACH 83                  /* how far the chosen one and its light go */

/* A frame of the chosen thing alone: its patch from the kept grid, then it. */
static void nj_compose_chosen(void) {
    u64 now = boot_ms();
    u32 t = nj_clock_ms + 4000U;
    volatile u8 *display = fb;
    if (!nj_still_ok) { /* one whole grid, and its still part put aside */
        ni_browser_wall(NJ_GRID_TOP, NJ_GRID_END);
        fb = (volatile u8 *)nj_back;
        ni_grid(t, now, NI_OTHERS);
        for (u32 i = NW * NJ_GRID_TOP; i < NW * NJ_GRID_END; i++) nj_still[i] = nj_back[i];
        ni_grid(t, now, NI_ONE);
        fb = display;
        nj_present(NJ_GRID_TOP, NJ_GRID_END);
        nj_still_ok = 1;
        return;
    }
    int cx = 128 + (int)(selection % NJ_COLUMNS) * 116;
    int cy = 147 + (int)(selection / NJ_COLUMNS - nj_at.first) * 104;
    int x0 = (cx - NJ_REACH) & ~1, x1 = (cx + NJ_REACH + 2) & ~1;
    int y0 = cy + 4 - NJ_REACH, y1 = cy + 4 + NJ_REACH;
    if (y0 < NJ_GRID_TOP) y0 = NJ_GRID_TOP;
    if (y1 > NJ_GRID_END) y1 = NJ_GRID_END;
    for (int y = y0; y < y1; y++)
        for (int x = x0; x < x1; x++) nj_back[y * NW + x] = nj_still[y * NW + x];
    fb = (volatile u8 *)nj_back;
    ni_grid(t, now, NI_ONE);
    fb = display;
    u32 show = 0U;
    (void)sys_ioctl(fb_fd, FBIO_WAIT_VSYNC, &show);
    BIRD_PROFILE_RECTANGLE(x0, y0, x1 - x0, y1 - y0);
    for (int y = y0; y < y1; y++) {
        volatile u64 *to = (volatile u64 *)fb + (u32)(y * NW + x0) / 2U;
        const u64 *from = (const u64 *)(nj_back + y * NW + x0);
        for (int n = (x1 - x0) / 2; n > 0; n--) *to++ = *from++;
    }
    framebuffer_barrier();
}

/* Only the things moved: the wall behind them and they again. */
static void nj_compose_grid(void) {
    u64 now = boot_ms();
    u32 t = nj_clock_ms + 4000U;
    volatile u8 *display = fb;
    ni_browser_wall(NJ_GRID_TOP, NJ_GRID_END);
    fb = (volatile u8 *)nj_back;
    ni_grid(t, now, NI_ALL);
    fb = display;
    nj_present(NJ_GRID_TOP, NJ_GRID_END);
    nj_still_ok = 0;
}

/* A thing in view whose picture is still to be drawn, or its cover to be read. */
static struct ni_slot *ni_wanting(int art) {
    u32 count = current_count(), from = nj_at.first * NJ_COLUMNS;
    if (!nj_grid_view()) return nj_single && (art ? nj_single->art_due : !nj_single->fine) ? nj_single : 0;
    for (u32 i = from; i < count && i < from + NJ_ROWS * NJ_COLUMNS; i++) {
        u32 item = item_on_row(i);
        for (u32 k = 0U; k < NI_SLOTS; k++) {
            struct ni_slot *s = &ni_slot[k];
            if (!s->used || s->item != item) continue;
            if (art ? s->art_due : !s->fine) return s;
        }
    }
    return 0;
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    if (!nj_shown) nj_input_ms = boot_ms();
    nj_compose();
    nj_shown = 1;
    nj_next_ms = boot_ms() + NJ_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the dark, and the first of the towers. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* Keep the waiting screen (and goodbye art), but if input is already
     * ready the first interactive draw will replace the whole ground. */
#ifdef BIRD_GOODBYE
    int waiting = 1;
#else
    int waiting = input_fd < 0;
#endif
    if (waiting) {
        nj_ground(0x02030aU, 0x070a18U, 0x2a2f63U, 4000U);
        for (u32 i = 0U; i < NW * NH; i += 2U)
            *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(nj_back + i);
    }
    if (NJ_OPENING_MS) { /* not on the way back from a game or an app */
        long saved = fixed_open(UI_RESUME_PATH, O_RDONLY);
        if (saved >= 0) sys_close((int)saved);
        else nj_opening_due = 1;
    }
    pending_render_invalid = 0U;
    if (waiting) framebuffer_barrier();
    return 1;
}

/* Any press ends the towers at once and wakes the lights. */
static void look_input(void) {
    ni_have = 0U;
    nj_input_ms = boot_ms();
    nj_opening_at = 0U;
    nj_opening_due = 0;
}

/* In the grid the pad moves in two directions. */
static void move_selection(int direction, u32 steps);

static int look_press(u32 code, int *redraw) {
    u32 columns;
    *redraw = 0;
    if (!look_screen() || !nj_grid_view()) return 0;
    columns = nj_columns();
    if (code == BTN_DPAD_LEFT) move_selection(-1, 1U);
    else if (code == BTN_DPAD_RIGHT) move_selection(1, 1U);
    else if (code == BTN_DPAD_UP) move_selection(-1, columns);
    else if (code == BTN_DPAD_DOWN) move_selection(1, columns);
    else return 0;
    return 1;
}

/* Things move while someone is here: not dimmed, not behind a screensaver, and
 * not while the card is still being opened. */
static int nj_alive(u64 now) {
    return nj_shown && look_may_animate() && !menu_dim_level && !saver &&
           now - nj_input_ms < NJ_ALIVE_MS;
}

static int nj_moving(void) {
    u64 now = boot_ms();
    return nj_shown && !saver && !menu_dim_level &&
           (nj_opening_at || (nj_at.moved && now < nj_at.moved + NJ_FAN_MS + NJ_FRAME_MS));
}

/* Work waiting: a picture to read or draw, the chosen game's words. */
static int nj_waiting(void) {
    if (!nj_shown || saver || menu_dim_level) return 0;
    if (!nj_grid_view())
        return nj_single && (!nj_single->fine || (nj_files_ready &&
               ((!ni_models_tried && nj_single->model_due) || nj_single->art_due)));
    return ni_wanting(0) || (nj_files_ready && (!ni_models_tried || ni_wanting(1) || look_about_due()));
}

static int nj_detail_due(u64 now) {
    return nj_single && nj_single->detail_due && nj_single->fine && nj_files_ready &&
           pictures_installed && pictures_mode < PICTURES_OFF && now - nj_input_ms >= 320U && nj_alive(now);
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    if (nj_waiting() || nj_detail_due(now)) return 0U;
    if (!nj_moving() && !nj_alive(now)) {
        nj_last_ms = 0U;
        return look_hold_timeout(now, timeout_ms);
    }
    wait = nj_next_ms > now ? nj_next_ms - now : 0U;
    return look_hold_timeout(now, wait < timeout_ms ? wait : timeout_ms);
}

/* One frame, when it is due; before that, one piece of what waits. */
static void look_service(void) {
    u64 now = boot_ms();
    /* A stalled start can release the animation hold without the marker.
     * In that case check again only on a press, without a recurring timer. */
    int released = look_hold_over(now);
    if (!nj_files_ready && look_may_animate() && (released || nj_input_ms >= look_check_ms)) {
        if (now < look_hold_end_ms) nj_files_ready = 1;
        else {
            long fd = fixed_open(LOOK_APPS_READY, O_RDONLY);
            look_check_ms = now + 1U;
            if (fd >= 0) sys_close((int)fd), nj_files_ready = 1;
        }
        if (nj_files_ready) nj_read_clock();
    }
    if (nj_opening_due && look_may_animate()) {
        nj_opening_due = 0;
        nj_opening_at = now;
        nj_next_ms = now;
    }
    int moving = nj_moving(), alive = nj_alive(now);
    if (nj_waiting() && (!(moving || alive) || now < nj_next_ms)) {
        if (nj_files_ready && !ni_models_tried && (!nj_single || nj_single->model_due)) {
            if (ni_load_models()) /* Keep the old pictures until their replacements are drawn. */
                for (u32 i = 0U; i < NI_SLOTS; i++)
                    if (ni_slot[i].model_due) ni_slot[i].fine = 0U;
            return;
        }
        /* Finish the selected object before fetching the other covers. */
        struct ni_slot *s = nj_single;
        if (!s && selection < current_count()) s = ni_for(item_on_row(selection));
        if (s) {
            if ((alive || moving) && !s->fine && !(nj_files_ready && s->art_due)) {
                ni_draw(s);
                nj_still_ok = 0;
                return;
            }
            if (!nj_files_ready || !s->art_due) s = 0;
        }
        if (!s && nj_files_ready) s = ni_wanting(1);
        if (s) { /* one read, then its cover */
            (void)ni_read_art(s);
        } else if (nj_files_ready && nj_grid_view() && look_about_due()) {
            look_read_about();
            nj_compose();
            return;
        } else if ((s = ni_wanting(0))) {
            ni_draw(s);
            nj_still_ok = 0;
        }
        /* Show it once nothing more waits, or the frame after will. */
        if (!moving && !alive && !ni_wanting(0) && !(nj_files_ready && ni_wanting(1))) {
            if (nj_grid_view()) nj_compose_grid();
            else nj_compose();
        }
        return;
    }
    if (now < nj_next_ms && nj_detail_due(now)) {
        ni_detail(nj_single);
        return;
    }
    if ((!moving && !alive) || now < nj_next_ms) return;
    if (alive && nj_last_ms)
        nj_clock_ms += (u32)(now - nj_last_ms < 100U ? now - nj_last_ms : 100U);
    nj_last_ms = alive ? now : 0U;
    nj_next_ms = now + (moving ? NJ_FRAME_MS : NJ_ALIVE_FRAME_MS);
    if (nj_grid_view() && !nj_opening_at && now >= nj_at.changed + NJ_FAN_MS) {
        if (now >= nj_at.moved + NJ_BACK_MS) nj_compose_chosen();
        else if (now >= nj_at.moved + NJ_MOVE_MS) nj_compose_grid();
        else nj_compose();
    } else {
        nj_compose();
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void nj_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) nj_back[row * 720 + column] = tone;
}

static __attribute__((noinline)) void nj_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        nj_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* Deep blue with drifting squares; the chosen line glows. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 4;

    nj_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x35508fU);
    nj_slab(x0, top, x1, bottom, r, 0x070b1cU);
    for (int y = top + 4; y < bottom - 4; y++) {
        u32 part = (u32)((y - top) * 256 / h);
        u32 rb = (((0x04060fU) & 0xff00ffU) * (256U - part) + ((0x162a5cU) & 0xff00ffU) * part) >> 8 & 0xff00ffU;
        u32 g = (((0x04060fU) & 0x00ff00U) * (256U - part) + ((0x162a5cU) & 0x00ff00U) * part) >> 8 & 0x00ff00U;
        nj_qfill(x0, y, x1 - x0, 1, rb | g);
    }
    static const short cube[5][3] = {{330, 8, 26}, {292, 60, 14}, {360, 120, 18}, {318, 190, 10}, {350, 240, 22}};
    for (u32 i = 0U; i < 5U; i++)
        if (cube[i][1] + cube[i][2] < h) nj_qfill(x0 + cube[i][0], top + cube[i][1], cube[i][2], cube[i][2], 0x243d7cU);
    (void)nj_text(&nj_big, x0 + 26, top + 30, v->title, NJ_WHITE, 256U, 220);
    if (v->battery[0])
        (void)nj_text(&nj_small, x1 - 26 - nj_width(&nj_small, v->battery), top + 30, v->battery, 0x8fa0c8U, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? NJ_WHITE : 0xaebbe0U;
        if (lit) {
            nj_qfill(x0 + 18, mid - 20, x1 - x0 - 36, 40, 0x2a4a9aU);
            nj_qfill(x0 + 18, mid + 19, x1 - x0 - 36, 2, 0x9fc4ffU);
        }
        if (row == v->light) {
            (void)nj_text(&nj_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= nj_width(&nj_mid, v->value);
            (void)nj_text(&nj_mid, end, mid, v->value, tone, 256U, 90);
            (void)nj_text(&nj_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)nj_text(&nj_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = nj_text(&nj_small, x, y, "A ", 0x7fa8ffU, 256U, 40) + 8;
    x = nj_text(&nj_small, x, y, v->open, 0x8fa0c8U, 256U, 130) + 24;
    x = nj_text(&nj_small, x, y, "B ", 0x7fa8ffU, 256U, 40) + 8;
    (void)nj_text(&nj_small, x, y, v->back, 0x8fa0c8U, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(nj_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(nj_back);
    (void)nj_text(&nj_big, 96, 240, goodbye_title(), 0xffffffU, 256U, 560);
    goodbye_give(nj_back);
}
#endif
