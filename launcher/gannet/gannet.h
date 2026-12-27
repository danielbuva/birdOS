/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Gannet: a look for the menu (launcher/bird-look.h, apps/gannet/README.md).
 * A dive into the sea, named after the bird that dives. Home is the sunlit
 * surface and every level of the menu lies deeper: blue water, twilight, the
 * black midnight and at last the floor. A dives, B rises, and the water, the
 * animals and the depth gauge say where you are. A small glowing animal lights
 * the chosen row.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches, and every button does what it does there. This file only
 * draws. Part of bird-launcher.c, which includes it after bird-menu-extras.h.
 *
 * A press is answered by the first frame: the new words stand where they will
 * stay, and the water moves past behind them for a quarter of a second. Nothing
 * moves unless a button was pressed, and at rest nothing wakes.
 *
 * -DGANNET_MOTION=0            the water jumps
 * -DLOOK_ANIMATE_AFTER_APPS    jump until applications are ready, then move
 * Both exist to be measured against the plain build. */

#include "assets.generated.h"
#include "../xmbird/zones.generated.h" /* for the clock */

#ifndef GANNET_MOTION
#define GANNET_MOTION 1
#endif

#define GN_W 720
#define GN_H 480
#define GN_DEEPEST 4U
#define GN_WATERLINE 76        /* the surface, in the world */
#define GN_ROW_Y 112           /* the middle of the first row */
#define GN_ROW 36
#define GN_LEFT 66             /* where a row's words begin */
#define GN_END 424             /* and where they end */
#define GN_HINT_Y 461
#define GN_FRAME_MS 16U
#define GN_DIVE_MS 260U
#define GN_GLIDE_MS 130U

#define GN_PAPER 0xf6fcffU
#define GN_MUTED 0xa9c4d4U
#define GN_DIM 0x64849cU
#define GN_INK 0x04202fU
#define GN_AMBER 0xffcb66U

static u32 gn_back[GN_W * GN_H] __attribute__((aligned(4096)));
static int gn_x0, gn_x1 = GN_W, gn_y0, gn_y1 = GN_H; /* what may be written */

static struct {
    u64 dive_at, glide_at, next_ms;
    int camera, from, goal;     /* the world's row at the top of the screen */
    int lamp, lamp_from, lamp_goal;
    int diving, gliding, shown, has_art;
    u32 place, first, selection;
} gn = {.place = 0xffffffffU};

static struct {
    char zone[64];
    u8 known, twelve;
} gn_clock;

/* ---- pixels ---- */

static inline u32 gn_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static inline u32 gn_add(u32 under, u32 light, u32 share) {
    u32 r = (under >> 16 & 255U) + ((light >> 16 & 255U) * share >> 8);
    u32 g = (under >> 8 & 255U) + ((light >> 8 & 255U) * share >> 8);
    u32 b = (under & 255U) + ((light & 255U) * share >> 8);
    return (r > 255U ? 255U : r) << 16 | (g > 255U ? 255U : g) << 8 | (b > 255U ? 255U : b);
}

static void gn_span(int y, int x0, int x1, u32 tone) {
    u32 *out = gn_back + (u32)y * GN_W;
    if (x0 < gn_x0) x0 = gn_x0;
    if (x1 > gn_x1) x1 = gn_x1;
    if (x0 >= x1) return;
    if (x0 & 1) out[x0++] = tone;
    u64 pair = (u64)tone << 32 | tone;
    xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
    for (; x0 + 3 < x1; x0 += 4) *(xrgb_quad *)(out + x0) = quad;
    if (x0 + 1 < x1) { *(u64 *)(out + x0) = pair; x0 += 2; }
    if (x0 < x1) out[x0] = tone;
}

static void gn_blend(int x, int y, int width, int height, u32 tone, u32 share) {
    int first = x < gn_x0 ? gn_x0 : x, last = x + width < gn_x1 ? x + width : gn_x1;
    u32 keep = 256U - share, rb = (tone & 0xff00ffU) * share, g = (tone & 0x00ff00U) * share;
    for (int row = y < gn_y0 ? gn_y0 : y; row < y + height && row < gn_y1; row++) {
        if (share == 256U) {
            gn_span(row, first, last, tone & 0xffffffU);
            continue;
        }
        u32 *out = gn_back + (u32)row * GN_W;
        for (int at = first; at < last; at++) {
            u32 under = out[at];
            out[at] = (((under & 0xff00ffU) * keep + rb) >> 8 & 0xff00ffU) |
                      (((under & 0x00ff00U) * keep + g) >> 8 & 0x00ff00U);
        }
    }
}

static u32 gn_root(u64 value) {
    u64 root = 0U;
    for (u64 bit = 1ULL << 30; bit; bit >>= 2) {
        if (value >= root + bit) {
            value -= root + bit;
            root = (root >> 1) + bit;
        } else {
            root >>= 1;
        }
    }
    return (u32)root;
}

/* A bar with round ends, its edge smoothed. */
static void gn_bar(int x, int y, int width, int height, u32 tone, u32 share) {
    int r = height << 7; /* half the height, in 1/256 */
    for (int row = 0; row < height; row++) {
        int d = (row << 8) + 128 - r;
        int in = r - (int)gn_root((u64)((long)r * r - (long)d * d));
        int whole = (in + 255) >> 8;
        if (2 * whole > width) continue;
        gn_blend(x + whole, y + row, width - 2 * whole, 1, tone, share);
        if (whole) {
            u32 part = (u32)((whole << 8) - in) * share >> 8;
            gn_blend(x + whole - 1, y + row, 1, 1, tone, part);
            gn_blend(x + width - whole, y + row, 1, 1, tone, part);
        }
    }
}

/* Light that adds to what is there: strongest in the middle, gone at the rim. */
static void gn_glow(int cx, int cy, int rx, int ry, u32 light, u32 strength) {
    int top = cy - ry < gn_y0 ? gn_y0 : cy - ry, bottom = cy + ry < gn_y1 ? cy + ry : gn_y1;
    int first = cx - rx < gn_x0 ? gn_x0 : cx - rx, last = cx + rx < gn_x1 ? cx + rx : gn_x1;
    if (top >= bottom || first >= last) return;
    /* The horizontal distance is identical on every row. Each light level
     * also has the same colour contribution at every pixel. */
    u32 dx2[GN_W], added[257];
    for (int x = first; x < last; x++) {
        int dx = (x - cx) * 256 / rx;
        dx2[x - first] = (u32)(dx * dx);
    }
    for (u32 f = 0; f <= 256U; f++) {
        u32 share = (f * f >> 8) * strength >> 8;
        added[f] = ((light >> 16 & 255U) * share >> 8) << 16 |
                   ((light >> 8 & 255U) * share >> 8) << 8 |
                   ((light & 255U) * share >> 8);
    }
    int middle = cx < first ? first : cx >= last ? last - 1 : cx;
    int start = middle, end = middle + 1;
    for (int y = top; y < bottom; y++) {
        int dy = (y - cy) * 256 / ry;
        int space = 65536 - dy * dy;
        if ((int)dx2[middle - first] >= space) continue;
        /* The squared distances increase outward from the centre. Track the
         * same positive-coverage interval as the previous row. */
        while (start < middle && (int)dx2[start - first] >= space) start++;
        while (start > first && (int)dx2[start - first - 1] < space) start--;
        while (end > middle + 1 && (int)dx2[end - first - 1] >= space) end--;
        while (end < last && (int)dx2[end - first] < space) end++;
        u32 *out = gn_back + (u32)y * GN_W;
        for (int x = start; x < end; x++) {
            int left = space - (int)dx2[x - first];
            u32 a = added[(u32)left >> 8], under = out[x];
            u32 rb = (under & 0xff00ffU) + (a & 0xff00ffU);
            u32 g = (under & 0x00ff00U) + (a & 0x00ff00U);
            u32 carry = rb & 0x01000100U, gc = g & 0x010000U;
            out[x] = ((rb | (carry - (carry >> 8))) & 0xff00ffU) |
                     ((g | (gc - (gc >> 8))) & 0x00ff00U);
        }
    }
}

/* One of the animals, its top left corner at x, y. */
static void gn_draw(u32 which, int x, int y, u32 alpha) {
    const struct gn_sprite *s = &gn_sprite[which];
    if (y >= gn_y1 || y + s->height <= gn_y0 || x >= gn_x1 || x + s->width <= gn_x0) return;
    for (int row = 0; row < s->height; row++) {
        if (y + row < gn_y0 || y + row >= gn_y1) continue;
        u32 *out = gn_back + (u32)(y + row) * GN_W;
        const u8 *run = s->runs + s->row[row], *end = s->runs + s->row[row + 1];
        int at = x;
        for (; run < end; run += 2) {
            int stop = at + run[0];
            u32 level = run[1] & 7U;
            if (level) {
                u32 tone = s->tone[run[1] >> 3], share = level == 7U ? alpha : level * 37U * alpha >> 8;
                int from = at < gn_x0 ? gn_x0 : at, to = stop > gn_x1 ? gn_x1 : stop;
                if (share >= 256U)
                    for (; from < to; from++) out[from] = tone;
                else
                    for (; from < to; from++) out[from] = gn_mix(out[from], tone, share);
            }
            at = stop;
        }
    }
}

static void gn_mask(int x, int y, const u8 *mask, int width, int height, u32 tone, u32 alpha) {
    for (int row = 0; row < height; row++) {
        if (y + row < gn_y0 || y + row >= gn_y1) continue;
        u32 *out = gn_back + (u32)(y + row) * GN_W;
        const u8 *from = mask + row * width;
        for (int column = 0; column < width; column++) {
            u32 a = from[column];
            if (!a || x + column < gn_x0 || x + column >= gn_x1) continue;
            out[x + column] = gn_mix(out[x + column], tone, (a + (a >> 7)) * alpha >> 8);
        }
    }
}

/* ---- the sea ---- */

static u32 gn_noise(u32 a) {
    u32 h = a * 0x9e3779b1U;
    h ^= h >> 15;
    h *= 0x2c1b3c6dU;
    return h ^ h >> 13;
}

/* The water's colour at a row of the world, and how much the words' side of the
 * screen is shaded there. Every other row is rounded the other way, so that the
 * long gradient shows no steps. */
static u32 gn_water(int world, int *shade) {
    static const struct { short at; u8 shade; u32 tone; } stop[] = {
        {0, 0, 0xd4f1fb},      {75, 0, 0x93d3ee},     {76, 96, 0x5fd2de},
        {250, 122, 0x2aa0c6},  {480, 96, 0x1578ab},   {760, 56, 0x0e5890},
        {960, 20, 0x10386c},   {1200, 0, 0x191a52},   {1440, 0, 0x0d0b2c},
        {1700, 0, 0x04060f},   {2100, 0, 0x02040a},   {2400, 0, 0x070812},
    };
    u32 i = 0U, last = sizeof(stop) / sizeof(stop[0]) - 2U, tone = 0U;
    while (i < last && world >= stop[i + 1U].at) i++;
    int span = stop[i + 1U].at - stop[i].at, in = world - stop[i].at;
    if (in < 0) in = 0;
    if (in > span) in = span;
    u32 share = (u32)(in * 4096 / span);
    for (u32 shift = 0U; shift < 24U; shift += 8U) {
        u32 from = stop[i].tone >> shift & 255U, to = stop[i + 1U].tone >> shift & 255U;
        u32 value = (from * (4096U - share) + to * share + (world & 1 ? 3072U : 1024U)) >> 12;
        tone |= (value > 255U ? 255U : value) << shift;
    }
    *shade = (stop[i].shade * (4096 - (int)share) + stop[i + 1U].shade * (int)share) >> 12;
    return tone;
}

/* A gentle wave over 128 pixels: 0..6 pixels, in 1/256 of a pixel. */
static int gn_wave(int x) {
    int at = x & 127, half = at < 64 ? at : 128 - at; /* 0..64 and back */
    int t = half * 4;                                 /* 0..256 */
    return (int)((long)t * t * (768 - 2 * t) >> 16) * 6 / 1;
}

static void gn_sea(int camera) {
    for (int y = gn_y0; y < gn_y1; y++) {
        int world = camera + y, shade;
        u32 open = gn_water(world, &shade);
        if (!shade) {
            gn_span(y, 0, GN_W, open);
            continue;
        }
        u32 behind = gn_mix(open, 0x001a36U, (u32)shade);
        if (gn_x0 == 0 && gn_x1 == GN_W) {
            xrgb_quad *out = (xrgb_quad *)(gn_back + (u32)y * GN_W);
            u64 pair = (u64)behind << 32 | behind;
            xrgb_quad quad = (xrgb_quad)pair << 64 | pair;
            for (int i = 0; i < 99; i++) out[i] = quad;
            for (int step = 0; step < 32; step++) {
                u32 tone = gn_mix(behind, open, (u32)step * 8U + 4U);
                pair = (u64)tone << 32 | tone;
                out[99 + step] = (xrgb_quad)pair << 64 | pair;
            }
            pair = (u64)open << 32 | open;
            quad = (xrgb_quad)pair << 64 | pair;
            for (int i = 131; i < GN_W / 4; i++) out[i] = quad;
        } else {
            gn_span(y, 0, 396, behind);
            for (int step = 0; step < 32; step++)
                gn_span(y, 396 + step * 4, 400 + step * 4, gn_mix(behind, open, (u32)step * 8U + 4U));
            gn_span(y, 524, GN_W, open);
        }
    }
}

/* The surface seen from just above it: a bright wavering line. */
static void gn_surface(int camera) {
    int top = GN_WATERLINE - 8 - camera;
    if (top >= gn_y1 || top + 24 <= gn_y0) return;
    int shade;
    u32 sky = gn_water(GN_WATERLINE - 1, &shade), water = gn_water(GN_WATERLINE + 2, &shade);
    u32 deep = water;
    water = gn_mix(water, 0x001a36U, (u32)shade);
    for (int x = 0; x < GN_W; x++) {
        int at = ((GN_WATERLINE - camera - 3) << 8) + gn_wave(x);
        int line = at >> 8;
        u32 part = (u32)(at & 255);
        u32 under = x < 396 ? water : x >= 524 ? deep : gn_mix(water, deep, (u32)(x - 396) * 2U);
        for (int y = line - 6; y < line + 9; y++) {
            if (y < gn_y0 || y >= gn_y1) continue;
            gn_back[y * GN_W + x] = y < line ? sky : under;
        }
        gn_blend(x, line, 1, 1, 0xffffffU, 230U * (256U - part) >> 8);
        gn_blend(x, line + 1, 1, 1, 0xffffffU, 230U);
        gn_blend(x, line + 2, 1, 1, 0xffffffU, 230U * part >> 8);
        int second = GN_WATERLINE - camera + 4 + (gn_wave(x * 2 + 37) >> 8);
        gn_blend(x, second, 1, 2, 0xe8fbffU, 60U);
    }
}

/* Beams of light that reach down from the surface and give out. */
static void gn_rays(int camera) {
    static const struct { short x, width; u8 light; } ray[] = {
        {90, 34, 44}, {250, 20, 30}, {392, 58, 50}, {520, 24, 36}, {610, 44, 46},
    };
    for (int y = gn_y0; y < gn_y1; y++) {
        int world = camera + y, down = world - GN_WATERLINE - 8;
        if (down < 0 || down > 760) continue;
        u32 left = (u32)(760 - down) * 256U / 760U;
        u32 *out = gn_back + (u32)y * GN_W;
        for (u32 i = 0U; i < sizeof(ray) / sizeof(ray[0]); i++) {
            int width = ray[i].width + down / 16, from = ray[i].x - down * 5 / 16;
            u32 light = ray[i].light * left >> 8;
            for (int x = from < gn_x0 ? gn_x0 : from; x < from + width && x < gn_x1; x++) {
                int edge = x - from < from + width - x ? x - from : from + width - x;
                u32 share = edge >= 16 ? light : light * (u32)(edge + 1) >> 4;
                /* Fainter behind the words. */
                u32 room = x < 380 ? 128U : x >= 508 ? 256U : (u32)(128 + (x - 380));
                out[x] = gn_add(out[x], 0x9fe8ffU, share * room >> 8);
            }
        }
    }
}

/* Marine snow: the same flakes at the same places in the world. */
static void gn_snow(int camera) {
    for (u32 i = 0U; i < 190U; i++) {
        u32 n = gn_noise(i + 3U);
        int world = 620 + (int)(n % 1760U), x = (int)((n >> 11) % 716U), y = world - camera;
        if (y < gn_y0 - 3 || y >= gn_y1) continue;
        u32 share = 30U + (n >> 25);
        share = x < 390 ? share / 3U : x < 470 ? share * 2U / 3U : share;
        int size = n & 0x800000U ? 3 : 2;
        gn_blend(x, y, size, size, 0xbfe6ffU, share);
    }
}

static const struct { u8 which, hero; short x, world; } gn_life[] = {
    /* the sunlit surface */
    {GN_TURTLE, 1, 462, 150},    {GN_FISH, 0, 548, 350},     {GN_FISH, 0, 590, 334},
    {GN_FISH, 0, 596, 370},      {GN_FISH, 0, 632, 352},     {GN_FISH, 0, 640, 388},
    {GN_FISHSMALL, 0, 520, 392}, {GN_FISHSMALL, 0, 668, 330},
    /* blue water */
    {GN_MANTA, 1, 420, 594},     {GN_FISHSMALL, 0, 470, 826}, {GN_FISHSMALL, 0, 494, 842},
    {GN_FISHSMALL, 0, 500, 814}, {GN_FISHSMALL, 0, 526, 830}, {GN_FISHSMALL, 0, 548, 850},
    {GN_FISH, 0, 626, 884},
    /* twilight */
    {GN_JELLY, 1, 478, 1042},    {GN_JELLY2, 1, 586, 1180},  {GN_JELLY2, 0, 420, 1290},
    {GN_LANTERN, 0, 586, 1022},  {GN_LANTERN, 0, 540, 1330}, {GN_LANTERN, 0, 638, 1362},
    /* midnight */
    {GN_ANGLER, 1, 424, 1560},   {GN_SIPHON, 1, 626, 1500},
    /* the floor */
    {GN_DUMBO, 1, 476, 2058},    {GN_FLOOR, 0, 0, 2280},
};

/* Each of these gives a light of its own. */
static const struct { short x, world, r; u32 light; u8 strength; } gn_shine[] = {
    {526, 1100, 90, 0x6a50ffU, 80},  {617, 1220, 66, 0xff50b0U, 60},
    {454, 1612, 110, 0x2cffc0U, 100}, {646, 1700, 90, 0x5070ffU, 50},
    {570, 2142, 130, 0xff5868U, 56}, {676, 2350, 80, 0x40a0d0U, 50},
};

/* life: 2 all of it, 1 the small ones only (a picture stands there), 0 only the
 * water and what falls through it (the keys stand there). */
static void gn_world(int camera, int life) {
    gn_sea(camera);
    gn_rays(camera);
    gn_surface(camera);
    for (u32 i = 0U; i < sizeof(gn_shine) / sizeof(gn_shine[0]); i++)
        if (life > 1 || (life && (gn_shine[i].x > 660 || gn_shine[i].x < 420)))
            gn_glow(gn_shine[i].x, gn_shine[i].world - camera, gn_shine[i].r, gn_shine[i].r,
                    gn_shine[i].light, gn_shine[i].strength);
    gn_snow(camera);
    for (u32 i = 0U; i < sizeof(gn_life) / sizeof(gn_life[0]); i++)
        if (life > 1 || (life && !gn_life[i].hero))
            gn_draw(gn_life[i].which, gn_life[i].x, gn_life[i].world - camera, 256U);
}

/* ---- how deep ---- */

/* The menu's level: 0 at Home, one more for every page or list below it. */
static u32 gn_under; /* the level of the list "Add to" or Start opened on */
static u32 gn_depth(void) {
    u32 deep = 0U;
    if (view == VIEW_ADD || view == VIEW_CHOICES)
        return gn_under >= GN_DEEPEST ? GN_DEEPEST : gn_under + 1U;
    if (view == VIEW_MENU && !menu_page) return gn_under = 0U;
    for (u32 node = view_node(); node && deep < 8U; node = menu_parent(node)) deep++;
    if (view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION ||
        (view == VIEW_GAMES && active_system != ports_system(&catalog)))
        deep++;
    if (!deep) deep = 1U;
    return gn_under = deep > GN_DEEPEST ? GN_DEEPEST : deep;
}

/* ---- letters ---- */

struct gn_font {
    const struct gn_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct gn_font gn_big = {gn_big_glyphs, gn_big_bits, GN_BIG_ASCENT, 4};
static const struct gn_font gn_mid = {gn_mid_glyphs, gn_mid_bits, GN_MID_ASCENT, 2};
static const struct gn_font gn_small = {gn_small_glyphs, gn_small_bits, GN_SMALL_ASCENT, 1};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int gn_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct gn_glyph *gn_next_glyph(const struct gn_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    int more = s[0] >= 0xf0 && s[0] < 0xf8 ? 3 : s[0] >= 0xe0 && s[0] < 0xf0 ? 2 :
               s[0] >= 0xc2 && s[0] < 0xe0 ? 1 : 0;
    u32 code = more ? (u32)s[0] & (0x3fU >> more) : s[0];
    int took = 1;
    for (; took <= more; took++) {
        if ((s[took] & 0xc0) != 0x80) {
            code = '?', took = 1;
            break;
        }
        code = code << 6 | (u32)(s[took] & 0x3f);
    }
    *text += took;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U
                         : code >= 160U && code < 256U ? code - 160U + 95U
                         : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32)];
}

static int gn_width(const struct gn_font *font, const char *text) {
    int width = 0;
    if (gn_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += gn_next_glyph(font, &text)->advance;
    return width;
}

/* From x, the middle of the letters at y. Cuts with three dots what would pass
 * limit. Returns where it ended. */
static int gn_text(const struct gn_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int middle = font->ascent * 62 / 100;
    int end = x + limit, pen = x;
    if (!alpha || limit <= 0) return x;
    if (gn_coded(text)) {
        int half = 4 * font->old_scale;
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - half < gn_y0 || y + half >= gn_y1) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale,
                          gn_mix(GN_INK, tone, alpha), fits);
        return x + gn_width(font, text);
    }
    text = look_said(text);
    int cut = gn_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct gn_glyph *g = gn_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        gn_mask(pen + g->left, y + g->top - middle, font->bits + g->at, g->width, g->height,
                tone, alpha);
        pen += g->advance;
    }
    if (cut) pen = gn_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

static void gn_centred(const struct gn_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = gn_width(font, text);
    if (width > limit) width = limit;
    (void)gn_text(font, x - width / 2, y, text, tone, alpha, width);
}

static void gn_right(const struct gn_font *font, int x, int y, const char *text,
                     u32 tone, u32 alpha) {
    (void)gn_text(font, x - gn_width(font, text), y, text, tone, alpha, gn_width(font, text));
}

/* The menu's words are capitals. Here they are written as a title is. */
static const char *gn_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (gn_coded(label)) return label;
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
static const char *gn_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (gn_coded(name)) return name;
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
        if (!roman)
            for (u32 i = word + 1U; i < end; i++)
                if (out[i] >= 'A' && out[i] <= 'Z' && out[i - 1U] != '-' && out[i - 1U] != '(')
                    out[i] = (char)(out[i] + 32);
        word = end + 1U;
    }
    return out;
}

static const char *gn_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return gn_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        /* "GAME BOY" is words and "SNES" is not. */
        for (const char *at = name; *at; at++)
            if (*at == ' ') return gn_name(name, out, size);
        return name;
    }
    return gn_name(name, out, size);
}

/* A row's name, and its value if it is a setting or a figure. */
static const char *gn_row(u32 item, char *out, u32 size, const char **value, int *changes) {
    const char *name = item_name(item);
    char plain[96];
    *value = 0;
    *changes = 0;
    if (!name) return 0;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) {
            const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                               : info_text[node->target];
            u64 length = string_length(node->label);
            if (text[0] && length < string_length(text) && length < sizeof(plain)) {
                for (u64 i = 0U; i < length; i++) plain[i] = node->label[i];
                plain[length] = 0;
                *value = text + length;
                while (**value == ':' || **value == ' ') (*value)++;
                *changes = node->kind == MENU_KIND_SETTING;
                const char *shown = gn_case(plain, out, size, 0);
                if (shown != out) (void)append_text(out, 0U, shown);
                return out;
            }
        }
    }
    return gn_title(item, name, out, size);
}

/* ---- the time and the battery ---- */

struct gn_date { u32 year, hour, minute; };

/* Days since 1970 to a year (H. Hinnant's civil_from_days), and the time. */
static struct gn_date gn_date_of(long seconds) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct gn_date date;
    date.year = (u32)(yoe + era * 400 + (mp < 10 ? 0 : 1));
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    return date;
}

static long gn_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long gn_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = gn_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? gn_days((long)year + 1, 1, 1) : gn_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long gn_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = gn_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = gn_date_of(utc + rule->std * 60L).year;
    start = gn_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = gn_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void gn_read_clock(void) {
    char text[1024];
    long count;
    if (gn_clock.known || !look_may_animate()) return;
    gn_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(gn_clock.zone) && line[5 + n] > ' ') {
                gn_clock.zone[n] = line[5 + n];
                n++;
            }
            gn_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) gn_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}


BAR_PUT(gannet_mark_put, gn_blend(x, y, 1, 1, colour, share))

/* The clock and the battery, ending at x. Not redrawn by themselves: nothing
 * wakes for them. */
static void gn_status(int end, int y, u32 ink, u32 charging) {
    struct timespec now = {0, 0};
    char text[16];
    u32 length;
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    struct gn_date date = gn_date_of((long)now.sec + gn_offset((long)now.sec));
    if (gn_clock.twelve) date.hour = date.hour % 12U ? date.hour % 12U : 12U;
    if (battery_percent >= 0 && battery_percent <= 100) {
        u32 tone = charging_state == 1 ? charging : battery_percent <= 15 ? 0xff8a5cU : ink;
        if (bar_battery_icon()) {
        int x = end - 24;
        gn_blend(x, y - 6, 22, 1, tone, 256U);
        gn_blend(x, y + 5, 22, 1, tone, 256U);
        gn_blend(x, y - 5, 1, 10, tone, 256U);
        gn_blend(x + 21, y - 5, 1, 10, tone, 256U);
        gn_blend(x + 22, y - 3, 2, 6, tone, 256U);
        gn_blend(x + 2, y - 4, (battery_percent * 18 + 99) / 100, 8, tone, 256U);
        end = x - 6;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            gn_right(&gn_small, end, y, text, tone, 256U);
            end -= gn_width(&gn_small, text) + 8;
        }
        end -= 6;
    }
    end = draw_bar_smooth(gannet_mark_put, end, y - 9, ink, BAR_BOLD);
    if (menu_marks & (MARK_SHOWN)) end -= 6;
    if (!bar_clock()) return;
    length = append_number(text, 0U, date.hour);
    text[length++] = ':';
    if (date.minute < 10U) text[length++] = '0';
    length = append_number(text, length, date.minute);
    text[length] = 0;
    gn_right(&gn_small, end, y, text, ink, 256U);
}
static void gn_dot(int x, int y, int w, int h, u32 tone) { gn_blend(x, y, w, h, tone, 256U); }
/* A hint: the button in orange, its word after it. Draws if alpha. Returns how
 * wide it is. */
static int gn_hint(int x, int y, const char *button, const char *word, u32 alpha) {
    char title[48];
    const char *name = gn_case(word, title, sizeof(title), 1);
    int first = gn_width(&gn_small, button) + 6, width = first + gn_width(&gn_small, name);
    if (alpha) {
        (void)gn_text(&gn_small, x, y, bird_key_mark(button), GN_AMBER, alpha, first);
        bird_key_over(button, x + (first - 6) / 2, y, 14, GN_AMBER, gn_dot);
        (void)gn_text(&gn_small, x + first, y, name, GN_PAPER, alpha, width - first + 4);
    }
    return width;
}

/* What is queued, or what the menu has to say about the row. 0: nothing. */
static const char *gn_note(char *out, u32 size) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char head[48], name[96];
        const char *first = gn_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                  ? WORD_REPLACE : WORD_QUEUED],
                                    head, sizeof(head), 0);
        const char *second = gn_name(pending_launch_name(&pending_launch), name, sizeof(name));
        u32 length = 0U;
        for (; *first && length + 3U < size; first++) out[length++] = *first;
        out[length++] = ' ';
        out[length++] = ' ';
        for (; *second && length + 1U < size; second++) out[length++] = *second;
        out[length] = 0;
        return out;
    }
    const char *note = selected_note();
    return note ? gn_case(note, out, size, 1) : 0;
}


/* ---- what stands in front of the water ---- */

/* Words over the water: a dark copy a pixel down and right, then the words. */
static int gn_over(const struct gn_font *font, int x, int y, const char *text, u32 tone,
                   int limit) {
    if (!gn_coded(text)) (void)gn_text(font, x + 1, y + 2, text, 0x000c1cU, 170U, limit);
    return gn_text(font, x, y, text, tone, 256U, limit);
}

static void gn_over_right(const struct gn_font *font, int x, int y, const char *text, u32 tone) {
    int width = gn_width(font, text);
    (void)gn_over(font, x - width, y, text, tone, width);
}

static void gn_hints(void) {
    const char *button[4], *word[4];
    u32 count = 0U;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        button[count] = "B", word[count++] = menu_word[WORD_KEEP];
        button[count] = "A", word[count++] = menu_word[WORD_REPLACE];
    } else {
        const char *action = selected_action();
        if (view != VIEW_MENU || menu_page)
            button[count] = "B",
            word[count++] = menu_word[view == VIEW_SEARCH && search_length &&
                                      selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK];
        if (action) button[count] = "A", word[count++] = action;
        if (selected_can_be_favorite())
            button[count] = "Y",
            word[count++] = menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO];
        if (random_scope() != RANDOM_NONE) button[count] = "X", word[count++] = menu_word[WORD_RANDOM];
    }
    int x = 24;
    for (u32 i = 0U; i < count; i++) {
        int wide = gn_hint(0, 0, button[i], word[i], 0U);
        gn_bar(x - 9, GN_HINT_Y - 13, wide + 20, 26, 0x001424U, 150U);
        x += gn_hint(x, GN_HINT_Y, button[i], word[i], 256U) + 30;
    }
}

/* The gauge at the right edge: a mark for every level, the bead where the water
 * on the screen is, and the depth in metres beside it. */
static void gn_gauge(int camera) {
    static const u16 metres[GN_DEEPEST + 1U] = {0, 40, 200, 1000, 4000};
    char text[12];
    int top = 112, each = 66;
    if (camera < 0) camera = 0;
    if (camera > (int)GN_DEEPEST * GN_H) camera = (int)GN_DEEPEST * GN_H;
    u32 level = (u32)camera / GN_H, part = (u32)camera % GN_H;
    u32 deep = metres[level];
    if (part) deep += (metres[level + 1U] - deep) * part / GN_H;
    int y = top + camera * each / GN_H;
    gn_blend(705, top, 2, each * (int)GN_DEEPEST, 0xffffffU, 70U);
    for (u32 i = 0U; i <= GN_DEEPEST; i++)
        gn_bar(702, top + (int)i * each - 4, 8, 8, 0xffffffU, i * each <= (u32)(y - top) ? 210U : 90U);
    gn_glow(706, y, 18, 18, GN_AMBER, 200U);
    gn_bar(700, y - 6, 12, 12, GN_AMBER, 256U);
    u32 length = append_number(text, 0U, deep);
    text[length++] = ' ';
    text[length++] = 'm';
    text[length] = 0;
    gn_over_right(&gn_small, 694, y, text, GN_PAPER);
}

/* The colour of the chosen row's light at this level: its pill and its glow. */
static const u32 gn_pill[GN_DEEPEST + 1U] = {0xfff3c8U, 0xd6f6ffU, 0xe2d9ffU, 0xc2ffe6U, 0xffd8c8U};
static const u32 gn_light[GN_DEEPEST + 1U] = {0xffb43cU, 0x38c8ffU, 0x8a68ffU, 0x20ffb8U, 0xff6a58U};

/* The chosen row, lit. */
static void gn_lit(int x, int y, int width, int height) {
    u32 deep = gn_depth();
    gn_glow(x + width / 2, y, width / 2 + 44, height + 18, gn_light[deep], 130U);
    gn_bar(x, y - height / 2, width, height, gn_pill[deep], 256U);
}

/* The little animal that carries the light: a fish up where there is sun, a
 * small jelly where there is none. */
static void gn_lamp(int y) {
    u32 deep = gn_depth(), which = deep < 2U ? GN_HELPFISH : GN_HELPJELLY;
    const struct gn_sprite *s = &gn_sprite[which];
    gn_glow(34, y, 44, 40, gn_light[deep], 170U);
    gn_draw(which, 34 - s->width / 2, y - s->height / 2 + (deep < 2U ? 0 : 3), 256U);
}

/* One row: its name, and its value if it has one. */
static void gn_entry(u32 row, int y, int end) {
    char title[96], value_case[64];
    const char *value = 0;
    int changes = 0, lit = row == selection;
    u32 item = item_on_row(row);
    const char *name = gn_row(item, title, sizeof(title), &value, &changes);
    if (!name) return;
    int muted = view == VIEW_MENU && row_is_muted(row);
    int mark = view == VIEW_ADD ? add_row_is_member(row)
                                : view != VIEW_FAVORITES && is_item_favorite(item);
    u32 ink = lit ? GN_INK : muted ? GN_DIM : GN_PAPER;
    if (lit) gn_lit(GN_LEFT - 16, y, end - GN_LEFT + 30, 34);
    if (value) {
        value = gn_case(value, value_case, sizeof(value_case), 0);
        u32 tone = lit ? GN_INK : GN_AMBER, arrow = lit ? GN_INK : GN_PAPER;
        if (changes) {
            gn_right(&gn_mid, end, y, ">", arrow, 256U);
            end -= gn_width(&gn_mid, ">") + 8;
        }
        int size = gn_width(&gn_mid, value);
        if (size > (end - GN_LEFT) * 6 / 10) size = (end - GN_LEFT) * 6 / 10;
        if (lit) (void)gn_text(&gn_mid, end - size, y, value, tone, 256U, size);
        else (void)gn_over(&gn_mid, end - size, y, value, tone, size);
        end -= size + 8;
        if (changes) {
            gn_right(&gn_mid, end, y, "<", arrow, 256U);
            end -= gn_width(&gn_mid, "<") + 8;
        }
        end -= 10;
    }
    if (mark) {
        gn_bar(end - 9, y - 4, 9, 9, lit ? 0xd06a10U : GN_AMBER, 256U);
        end -= 18;
    }
    if (lit) (void)gn_text(&gn_mid, GN_LEFT, y, name, ink, 256U, end - GN_LEFT);
    else (void)gn_over(&gn_mid, GN_LEFT, y, name, ink, end - GN_LEFT);
}

static int gn_at_home(void) { return view == VIEW_MENU && !menu_page; }

/* The page's name, the way to it, which part of a long list, the time. */
static void gn_head(void) {
    char title[64], way[64], path[64], pages[16];
    const char *name;
    u32 count = current_count(), length;
    if (gn_at_home() && gn.camera < GN_WATERLINE) {
        /* In the sky above the water: the bird, about to dive. */
        gn_draw(GN_GANNET, 186, 6 - gn.camera, 256U);
        (void)gn_text(&gn_big, 28, 34 - gn.camera, gn_case(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24, 0), GN_INK, 256U, 200);
        gn_status(690, 32 - gn.camera, GN_INK, 0x0a7a4aU);
        return;
    }
    gn_status(690, 32, GN_PAPER, 0x7dffb0U);
    if (view == VIEW_ADD) name = menu_word[WORD_ADD_TO];
    else if (view == VIEW_CHOICES) name = item_name(choices.item);
    else if (view == VIEW_MENU) name = menu_node[menu_page].label;
    else name = current_sidebar_label();
    if (!name) return;
    name = view == VIEW_CHOICES ? gn_title(choices.item, name, title, sizeof(title))
                                : gn_title(ITEM_NODE, name, title, sizeof(title));
    path[0] = 0;
    if (view == VIEW_ADD) {
        const char *added = item_name(add_item);
        if (added) (void)append_text(path, 0U, added);
    } else if (view != VIEW_CHOICES) {
        length = current_breadcrumb(path, sizeof(path));
        u32 deeper = 0U;
        for (u32 i = 0U; i < length; i++) deeper |= path[i] == '/';
        if (!deeper) path[0] = 0;
    }
    (void)gn_over(&gn_big, GN_LEFT - 16, 34, name, GN_PAPER, 460);
    if (path[0])
        (void)gn_over(&gn_small, GN_LEFT - 16, 69, gn_name(path, way, sizeof(way)), GN_MUTED, 330);
    if (view != VIEW_SEARCH && view != VIEW_CHOICES && count > MENU_PAGE_ROWS) {
        length = append_number(pages, 0U, viewport_first(view, selection) / MENU_PAGE_ROWS + 1U);
        pages[length++] = '/';
        length = append_number(pages, length, (count + MENU_PAGE_ROWS - 1U) / MENU_PAGE_ROWS);
        pages[length] = 0;
        gn_over_right(&gn_small, GN_END + 14, 69, pages, GN_MUTED);
    }
}

/* The picture the list shows now, if it shows one. */
static int gn_has_picture(void) {
    return view_takes_pictures() && view != VIEW_ADD && picture_width &&
           picture_item == selected_game();
}

/* The row's picture, in a lit window on the right. */
static void gn_picture(void) {
    u32 deep = gn_depth();
    int x = 640 - (int)picture_width, y = GN_ROW_Y - 6;
    int width = (int)picture_width, height = (int)picture_height;
    if (x < GN_END + 20 || y + height > GN_H - 4) return;
    gn_glow(x + width / 2, y + height / 2, width * 3 / 4 + 40, height * 3 / 4 + 40, gn_light[deep],
            110U);
    gn_blend(x - 4, y - 4, width + 8, height + 8, gn_pill[deep], 256U);
    if (gn_y0 == 0 && gn_y1 == GN_H)
        art_draw(gn_back + (u32)y * GN_W + (u32)x, GN_W, picture_blocks, picture_width,
                 picture_height);
}

/* What is known of the game, under its picture or in the open water. */
static void gn_told(void) {
    struct look_lines told;
    if (view == VIEW_ADD || !look_lines(&told, in_small)) return;
    int picture = gn_has_picture() && 640 - (int)picture_width >= GN_END + 20 &&
                  GN_ROW_Y - 6 + (int)picture_height <= GN_H - 4;
    int cx = picture ? 640 - (int)picture_width / 2 : 556;
    int y = picture ? GN_ROW_Y - 6 + (int)picture_height + 28 : 372; /* under the fish */
    int w = gn_width(&gn_mid, told.who);
    if (w > 270) w = 270;
    (void)gn_over(&gn_mid, cx - w / 2, y, told.who, GN_PAPER, w);
    w = gn_width(&gn_mid, told.what);
    if (w > 250) w = 250;
    (void)gn_over(&gn_mid, cx - w / 2, y + 26, told.what, GN_MUTED, w);
}

/* A page, a list or "Add to": the rows one under another. */
static void gn_list(void) {
    u32 count = current_count(), first = viewport_first(view, selection);
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        gn_entry(first + i, GN_ROW_Y + (int)i * GN_ROW, GN_END);
    if (!count && view != VIEW_MENU)
        (void)gn_over(&gn_mid, GN_LEFT, GN_ROW_Y, "...", GN_MUTED, 200);
    if (gn_has_picture()) gn_picture();
    gn_told();
}

/* A game's or a system's emulator and power. */
static void gn_choice(void) {
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = gn_case(row ? choices_power_text() : choices_core_text(), words,
                                    sizeof(words), 0);
        int y = 150 + (int)row * 80, lit = row == selection;
        int fixed = !row && !choices.emulators, right = GN_END;
        u32 ink = lit ? GN_INK : fixed ? GN_DIM : GN_PAPER;
        if (lit) gn_lit(GN_LEFT - 16, y + 14, GN_END - GN_LEFT + 30, 62);
        (void)gn_text(&gn_small, GN_LEFT, y,
                      gn_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                      lit ? GN_INK : GN_MUTED, 256U, 200);
        if (!fixed) {
            gn_right(&gn_mid, right, y + 28, ">", lit ? GN_INK : GN_AMBER, 256U);
            gn_right(&gn_mid, GN_LEFT + 12, y + 28, "<", lit ? GN_INK : GN_AMBER, 256U);
            right -= 24;
        }
        (void)gn_text(&gn_mid, GN_LEFT + (fixed ? 0 : 26), y + 28, value, ink, 256U,
                      right - GN_LEFT - 26);
    }
}

/* What was typed, four finds and the keys. */
static void gn_find(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = gn_over(&gn_mid, GN_LEFT, 104, text, GN_PAPER, 300);
        gn_blend(end + 3, 93, 2, 22, GN_AMBER, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        gn_over_right(&gn_small, GN_END + 14, 104, text, GN_MUTED);
        if (!search_count) {
            char none[64];
            (void)gn_over(&gn_mid, GN_LEFT, 140,
                          gn_case(menu_word[WORD_NO_MATCH], none, sizeof(none), 1), GN_MUTED, 360);
        }
    } else {
        char hint[64];
        (void)gn_over(&gn_mid, GN_LEFT, 104,
                      gn_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1), GN_MUTED, 400);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        gn_entry(first + i, 140 + (int)i * GN_ROW, GN_END);
    int top = 296;
    gn_blend(84, top - 22, 552, (int)SEARCH_KEY_ROWS * 34 + 10, 0x001020U, 130U);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = 90 + (int)search_key_column(key) * 54;
        int y = top + (int)search_key_row(key) * 34;
        int width = wide ? 108 : 54;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : gn_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        if (lit) gn_lit(x + 4, y, width - 8, 32);
        gn_centred(wide ? &gn_small : &gn_mid, x + width / 2, y, label, lit ? GN_INK : GN_PAPER,
                   256U, width);
    }
}

static void gn_content(void) {
    char note[128];
    const char *said = gn_note(note, sizeof(note));
    gn_head();
    if (view == VIEW_SEARCH) gn_find();
    else if (view == VIEW_CHOICES) gn_choice();
    else gn_list();
    if (said) {
        int width = gn_width(&gn_small, said);
        if (width > 620) width = 620;
        gn_bar(14, 424, width + 20, 24, 0x001424U, 190U);
        (void)gn_text(&gn_small, 24, 436, said, GN_AMBER, 256U, width);
    }
    gn_hints();
}

/* ---- movement ---- */

/* A movement answers a press, so it starts at once, card or no card. The other
 * variant waits for applications, to be measured against this one. */
static int gn_motion_allowed(void) {
#if !GANNET_MOTION
    return 0;
#elif defined(LOOK_ANIMATE_AFTER_APPS)
    return look_may_animate();
#else
    return 1;
#endif
}

/* Fast at first, then settling: 0..256 of the way after age ms. */
static int gn_eased(u64 age, u32 all) {
    if (age >= all) return 256;
    int left = (int)((all - age) * 256U / all);
    return 256 - (int)((long)left * left * left >> 16);
}

/* Where the camera and the lamp are now. The first frame is one frame into the
 * movement, so that it already shows the press. */
static void gn_step(u64 now) {
    if (gn.diving) {
        u64 age = now - gn.dive_at + GN_FRAME_MS;
        gn.camera = gn.from + (gn.goal - gn.from) * gn_eased(age, GN_DIVE_MS) / 256;
        if (age >= GN_DIVE_MS) gn.diving = 0, gn.camera = gn.goal;
    }
    if (gn.gliding) {
        u64 age = now - gn.glide_at + GN_FRAME_MS;
        gn.lamp = gn.lamp_from + (gn.lamp_goal - gn.lamp_from) * gn_eased(age, GN_GLIDE_MS) / 256;
        if (age >= GN_GLIDE_MS) gn.gliding = 0, gn.lamp = gn.lamp_goal;
    }
}

/* Bubbles that rise past while the water moves. */
static void gn_bubbles(u64 now) {
    u32 age = (u32)(now - gn.dive_at);
    u32 gone = age * 256U / GN_DIVE_MS;
    if (gone > 256U) return;
    for (u32 i = 0U; i < 22U; i++) {
        u32 n = gn_noise(i + 71U);
        int x = 8 + (int)(n % 690U), size = 3 + (int)((n >> 10) % 8U);
        int y = (int)((n >> 14) % 520U) + 60 - (int)(age * (300U + (n >> 24)) / 256U);
        u32 alpha = (256U - gone) * 200U >> 8;
        gn_bar(x, y, size, size, 0xdff6ffU, alpha / 3U);
        gn_blend(x + size / 4, y + size / 4, size / 3 + 1, size / 3 + 1, 0xffffffU, alpha);
    }
}

/* ---- a frame ---- */

static void gn_vsync(void) {
    u32 wait = 0U;
    (void)sys_ioctl(fb_fd, 0x40044620UL /* FBIO_WAIT_VSYNC */, &wait);
}

static void gn_blit(int y0, int y1) {
    for (int y = y0; y < y1; y++) {
        const xrgb_quad *from = (const xrgb_quad *)(gn_back + (u32)y * GN_W);
        volatile xrgb_quad *to = (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        for (int n = GN_W / 4; n > 0; n--) *to++ = *from++;
    }
    BIRD_PROFILE_RECTANGLE(0, y0, GN_W, y1 - y0);
    framebuffer_barrier();
}

/* Composes the rows y0..y1 as they are this moment, out of sight. */
static void gn_render(int y0, int y1) {
    u64 now = boot_ms();
    gn_x0 = 0, gn_x1 = GN_W;
    gn_y0 = y0 < 0 ? 0 : y0;
    gn_y1 = y1 > GN_H ? GN_H : y1;
    if (gn_y0 >= gn_y1) return;
    gn_world(gn.camera, view == VIEW_SEARCH ? 0 : gn.has_art ? 1 : 2);
    u8 *screen = (u8 *)fb;
    fb = (volatile u8 *)gn_back; /* for the letters of the other languages */
    gn_gauge(gn.camera);
    if (view != VIEW_SEARCH && view != VIEW_CHOICES) gn_lamp(gn.lamp);
    gn_content();
    fb = (volatile u8 *)screen;
    if (gn.diving) gn_bubbles(now);
    gn_y0 = 0, gn_y1 = GN_H;
}

/* Composes those rows and puts them on the screen. */
static void gn_compose(int y0, int y1) {
    y0 = y0 < 0 ? 0 : y0;
    y1 = y1 > GN_H ? GN_H : y1;
    gn_render(y0, y1);
    gn_vsync();
    gn_blit(y0, y1);
}

/* After anything changed. 0: this framebuffer is not the handheld's, and the
 * plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    gn_read_clock();
    u64 now = boot_ms();
    u32 place = view_code(), first = view == VIEW_SEARCH || view == VIEW_CHOICES
                                         ? 0U : viewport_first(view, selection);
    int camera = (int)gn_depth() * GN_H, has_art = gn_has_picture();
    int lamp = view == VIEW_SEARCH || view == VIEW_CHOICES
                   ? GN_ROW_Y : GN_ROW_Y + (int)(selection - first) * GN_ROW;
    int move = gn_motion_allowed();
    /* Only the light moved down the same list: draw those rows and the foot. */
    int light_only = gn.shown && !gn.diving && place == gn.place && first == gn.first &&
                     selection != gn.selection && !has_art && !gn.has_art &&
                     view != VIEW_SEARCH && view != VIEW_CHOICES && camera == gn.goal;
    int was = gn.lamp;
    gn.has_art = has_art;
    if (!gn.shown || !move) {
        gn.camera = gn.goal = camera;
        gn.lamp = gn.lamp_goal = lamp;
        gn.diving = gn.gliding = 0;
    } else {
        if (camera != gn.goal) {
            gn.from = gn.camera, gn.goal = camera, gn.dive_at = now, gn.diving = 1;
        }
        if (place != gn.place || first != gn.first) {
            gn.lamp = gn.lamp_goal = lamp, gn.gliding = 0;
        } else if (lamp != gn.lamp_goal) {
            gn.lamp_from = gn.lamp, gn.lamp_goal = lamp, gn.glide_at = now, gn.gliding = 1;
        }
        gn_step(now);
    }
    gn.place = place, gn.first = first, gn.selection = selection;
    if (light_only) {
        int high = was < lamp ? was : lamp, low = was < lamp ? lamp : was;
        /* Both composed first, so that one wait for the panel serves both. */
        int top = high - 56 < 0 ? 0 : high - 56, end = low + 56 > GN_H ? GN_H : low + 56;
        gn_render(top, end);
        gn_render(420, GN_H);
        gn_vsync();
        gn_blit(top, end);
        gn_blit(420, GN_H);
    } else {
        gn_compose(0, GN_H);
    }
    gn.shown = 1;
    gn.next_ms = boot_ms() + GN_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the surface and the bird. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* The pad is there: the whole first frame follows at once. */
    if (input_fd >= 0) return 1;
    gn_x0 = 0, gn_x1 = GN_W, gn_y0 = 0, gn_y1 = GN_H;
    gn_world(0, 2);
    gn_draw(GN_GANNET, 186, 6, 256U);
    for (u32 i = 0U; i < GN_W * GN_H; i += 2U)
        *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(gn_back + i);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* Every button keeps the plain menu's meaning. */
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static int gn_moving(void) {
    return gn.shown && !saver && !menu_dim_level && (gn.diving || gn.gliding);
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!gn_moving()) return timeout_ms;
    wait = gn.next_ms > now ? gn.next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now)) gn_read_clock(); /* the next frame has the zone */
    if (!gn_moving() || now < gn.next_ms) return;
    gn.next_ms = now + GN_FRAME_MS;
    int was = gn.lamp, diving = gn.diving;
    gn_step(now);
    if (diving) {
        gn_compose(0, GN_H);
    } else {
        int high = was < gn.lamp ? was : gn.lamp, low = was < gn.lamp ? gn.lamp : was;
        gn_compose(high - 56, low + 56);
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void gn_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) gn_back[row * GN_W + column] = tone;
}

static u32 scene_dark(int at, int of) { /* the water, row by row */
    u32 part = (u32)(at * 256 / of);
    u32 g = 0x3aU - (0x3aU - 0x12U) * part / 256U, b = 0x5aU - (0x5aU - 0x24U) * part / 256U;
    return 0x040000U | g << 8 | b;
}

static void gn_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        gn_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* Under water: darker the deeper the row, bubbles rising at the side. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 16;
    gn_x0 = 0, gn_x1 = GN_W, gn_y0 = 0, gn_y1 = GN_H;
    gn_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x5f9fc0U);
    gn_slab(x0, top, x1, bottom, r, 0x0b3a5aU);
    for (int y = top + 54; y < bottom - 4; y++)
        gn_qfill(x0 + 3, y, x1 - x0 - 6, 1, scene_dark(y - top, h));
    static const int bubble[5][3] = {{14, 40, 5}, {22, 70, 3}, {11, 120, 4}, {20, 170, 6}, {13, 210, 3}};
    for (u32 i = 0U; i < 5U; i++)
        if (bubble[i][1] + 20 < h)
            gn_slab(x1 - bubble[i][0] - bubble[i][2], bottom - bubble[i][1], x1 - bubble[i][0] + bubble[i][2],
                    bottom - bubble[i][1] + 2 * bubble[i][2], bubble[i][2], 0x7fc4e0U);
    (void)gn_text(&gn_big, x0 + 26, top + 30, v->title, GN_PAPER, 256U, 220);
    if (v->battery[0])
        (void)gn_text(&gn_small, x1 - 26 - gn_width(&gn_small, v->battery), top + 30, v->battery, GN_MUTED, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? GN_INK : GN_PAPER;
        if (lit) gn_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 20, GN_AMBER);
        if (row == v->light) {
            (void)gn_text(&gn_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= gn_width(&gn_mid, v->value);
            (void)gn_text(&gn_mid, end, mid, v->value, tone, 256U, 90);
            (void)gn_text(&gn_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)gn_text(&gn_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = gn_text(&gn_small, x, y, "A ", GN_AMBER, 256U, 40) + 8;
    x = gn_text(&gn_small, x, y, v->open, GN_MUTED, 256U, 130) + 24;
    x = gn_text(&gn_small, x, y, "B ", GN_AMBER, 256U, 40) + 8;
    (void)gn_text(&gn_small, x, y, v->back, GN_MUTED, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(gn_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(gn_back);
    gn_centred(&gn_big, 360, 270, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(gn_back);
}
#endif
