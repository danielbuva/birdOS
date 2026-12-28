/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Dipper: a theme for the menu (apps/dipper/README.md). The screen's border is
 * one body of liquid. The nine home tiles are swellings of it, three down the
 * left, three along the foot and three up the right; the chosen one swells
 * further, and A stretches it into the panel that holds the list. B lets it
 * sink back. The idea of panels that grow out of the border is Caelestia's
 * (github.com/caelestia-dots/shell); the code and the drawing here are ours.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what the d-pad
 * means at the top. Every shape is a rounded box; a smooth union of their
 * distances makes them one liquid. A frame draws only the rectangle that
 * changed, and nothing runs while nothing moves. Part of bird-launcher.c. */

#include "../xmbird/assets.generated.h" /* our own icons and the M PLUS 1p letters */

#define DW 720
#define DH 480
#ifndef DIPPER_MS
#define DIPPER_MS 210U        /* a morph; 0 builds one that doesn't move */
#endif
#define DP_FRAME_MS 16U
#define DP_VSYNC 0x40044620UL
#define DP_TILES 9U
#define DP_BLOCK 8            /* the field is read once for each block of 8x8 */
#define DP_JOIN 26.0f         /* how far two shapes reach for each other */
#define DP_SHADOW 12.0f
#define DP_ROW_STEP 40
#define DP_EV_SYN 0U
#define DP_EV_ABS 3U
#define DP_ABS_Y 1U           /* the left stick: X is 0, Y is 1, up is negative */
#define DP_STICK 900          /* of the 1800 the driver reports: half way out */

#define DP_WATER 0x1d2b3aU    /* the liquid */
#define DP_RIM 0x6fa6b8U      /* light on its edge */
#define DP_CREAM 0xf3eee2U
#define DP_DIM 0x93a6b4U

enum { DP_DROP, DP_TAB, DP_STATUS = DP_TAB + 9, DP_SIDE, DP_SHAPES };

struct dp_rect { float x0, y0, x1, y1; };
struct dp_box { int x0, y0, x1, y1; };

static const struct dp_box dp_full = {0, 0, DW, DH};
/* The rectangle of a step from one tile on the left to the next, for the cost
 * count (LOOK_FILM_COST). */
static const struct dp_box dp_move __attribute__((unused)) = {0, 24, 530, 432};
static u32 dp_back[DW * DH] __attribute__((aligned(4096)));
/* dp_to: where the shapes belong; dp_end: where this morph takes them, which is
 * the same picture drawn with a panel on its way home. */
static struct dp_rect dp_now[DP_SHAPES], dp_from[DP_SHAPES], dp_to[DP_SHAPES], dp_end[DP_SHAPES];
static u64 dp_started, dp_next_ms;
static int dp_moving, dp_shown;
static struct { u32 view, page, place, level, tiles; } dp_was;

/* ---- pixels ---- */

static inline u32 dp_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static struct dp_box dp_clip; /* nothing is drawn outside it */

static void dp_fill(int x, int y, int w, int h, u32 tone, u32 share) {
    int left = x < dp_clip.x0 ? dp_clip.x0 : x, top = y < dp_clip.y0 ? dp_clip.y0 : y;
    int right = x + w > dp_clip.x1 ? dp_clip.x1 : x + w;
    int bottom = y + h > dp_clip.y1 ? dp_clip.y1 : y + h;
    for (int row = top; row < bottom; row++)
        for (int column = left; column < right; column++)
            dp_back[row * DW + column] =
                share >= 256U ? tone : dp_mix(dp_back[row * DW + column], tone, share);
}

static void dp_disc(int cx, int cy, int rx, int ry, u32 tone) {
    for (int dy = -ry; dy <= ry; dy++)
        for (int dx = -rx; dx <= rx; dx++)
            if (dx * dx * ry * ry + dy * dy * rx * rx <= rx * rx * ry * ry)
                dp_fill(cx + dx, cy + dy, 1, 1, tone, 256U);
}

/* The bird: round and dark with a white bib, perched by the battery. */
static void dp_bird(int x, int y) {
    dp_fill(x + 9, y - 9, 8, 3, 0x6b4f43U, 256U);      /* cocked tail */
    dp_disc(x + 1, y, 11, 9, 0x6b4f43U);
    dp_disc(x - 7, y - 7, 6, 6, 0x6b4f43U);
    dp_disc(x - 6, y + 1, 6, 6, DP_CREAM);
    dp_disc(x - 8, y - 8, 1, 1, DP_CREAM);
    dp_fill(x - 18, y - 7, 6, 2, 0xd9b25fU, 256U);
    dp_fill(x - 3, y + 9, 2, 5, 0xd9b25fU, 256U);
    dp_fill(x + 4, y + 9, 2, 5, 0xd9b25fU, 256U);
}

/* ---- the liquid ---- */

static inline float dp_sqrt(float v) { return __builtin_elementwise_sqrt(v); }
static inline float dp_abs(float v) { return v < 0.0f ? -v : v; }

struct dp_shape {
    struct dp_rect rect;
    float cx, cy, hx, hy, radius;
};

static struct dp_shape dp_shape_of(const struct dp_rect *r, float radius) {
    float hx = (r->x1 - r->x0) * 0.5f, hy = (r->y1 - r->y0) * 0.5f;
    float small = hx < hy ? hx : hy;
    if (radius > small) radius = small;
    return (struct dp_shape){*r, r->x0 + hx, r->y0 + hy, hx, hy, radius};
}

static float dp_round_box(float px, float py, const struct dp_shape *r) {
    float qx = dp_abs(px - r->cx) - r->hx + r->radius;
    float qy = dp_abs(py - r->cy) - r->hy + r->radius;
    float ax = qx > 0.0f ? qx : 0.0f, ay = qy > 0.0f ? qy : 0.0f;
    float in = qx > qy ? qx : qy;
    if (in <= 0.0f) return in - r->radius;
    return dp_sqrt(ax * ax + ay * ay) - r->radius;
}

static inline float dp_join(float a, float b) {
    float low = a < b ? a : b, h = DP_JOIN - dp_abs(a - b);
    if (h <= 0.0f) return low;
    return low - h * h * (0.25f / DP_JOIN);
}

/* Which shapes are there at all. */
static u32 dp_find_live(struct dp_shape *live) {
    u32 count = 0U;
    for (u32 i = 0U; i < DP_SHAPES; i++) {
        const struct dp_rect *r = &dp_now[i];
        if (r->x1 - r->x0 > 2.0f && r->y1 - r->y0 > 2.0f && r->x1 > 0.0f && r->y1 > 0.0f &&
            r->x0 < (float)DW && r->y0 < (float)DH)
            live[count++] = dp_shape_of(r, 26.0f);
    }
    return count;
}

/* Distance to the liquid's surface: below nought inside it. */
static float dp_field(float x, float y, const struct dp_shape *live, u32 count) {
    static const struct dp_shape pool = {{9.0f, 9.0f, 711.0f, 471.0f}, 360.0f, 240.0f, 351.0f, 231.0f, 24.0f};
    float d = -dp_round_box(x, y, &pool); /* the border is what is outside */
    for (u32 n = 0U; n < count; n++) {
        const struct dp_rect *r = &live[n].rect;
        float dx = r->x0 - x > x - r->x1 ? r->x0 - x : x - r->x1;
        float dy = r->y0 - y > y - r->y1 ? r->y0 - y : y - r->y1;
        if (dx > d + DP_JOIN || dy > d + DP_JOIN) continue; /* too far to matter */
        d = dp_join(d, dp_round_box(x, y, &live[n]));
    }
    return d;
}

/* The pool under it all: dusk, darker lower down, with a few still ripples. */
static u32 dp_sky(int y) { return dp_mix(0x1b1630U, 0x07151cU, (u32)y * 256U / DH); }

/* The ripple on this row, if there is one: at most one a row. */
static void dp_ripple(int y, int *from, int *to) {
    static const struct { short x, y, w; } ripple[] = {
        {150, 70, 90}, {470, 96, 60}, {250, 158, 44}, {420, 214, 120}, {180, 262, 70},
        {500, 300, 52}, {300, 344, 96}, {140, 392, 40}, {452, 414, 84}};
    *from = 0, *to = 0;
    for (u32 i = 0U; i < sizeof(ripple) / sizeof(ripple[0]); i++)
        if (y == ripple[i].y || y == ripple[i].y + 1)
            *from = ripple[i].x, *to = ripple[i].x + ripple[i].w;
}

static void dp_liquid(struct dp_box box) {
    struct dp_shape live[DP_SHAPES];
    u32 count = dp_find_live(live);
    box.x0 &= ~(DP_BLOCK - 1), box.y0 &= ~(DP_BLOCK - 1);
    for (int by = box.y0; by < box.y1; by += DP_BLOCK) {
        /* The sky, water and ripple depend on the row, not the block. */
        struct { int from, to; u32 sky, water, ripple; } row[DP_BLOCK];
        for (int j = 0; j < DP_BLOCK; j++) {
            int y = by + j;
            row[j].sky = dp_sky(y);
            row[j].water = dp_mix(DP_WATER, 0x14202cU, (u32)y * 256U / DH);
            dp_ripple(y, &row[j].from, &row[j].to);
            row[j].ripple = row[j].from < row[j].to ? dp_mix(row[j].sky, 0x8fb8c8U, 30U) : row[j].sky;
        }
        float right[3];
        int have_right = 0;
        for (int bx = box.x0; bx < box.x1; bx += DP_BLOCK) {
            float centre = dp_field((float)bx + 4.0f, (float)by + 4.0f, live, count);
            int inside = centre < -10.0f, outside = centre > DP_SHADOW + 6.0f;
            /* By the surface the field is read every fourth pixel and drawn
             * straight in between: it is smooth, and a read costs more than
             * the whole pixel. */
            float at[3][3];
            if (!inside && !outside) {
                /* The middle sample is the classification read above. Two
                 * adjacent surface blocks also share their boundary samples. */
                for (int j = 0; j < 3; j++) {
                    float y = (float)(by + j * 4);
                    at[j][0] = have_right ? right[j] : dp_field((float)bx, y, live, count);
                    at[j][1] = j == 1 ? centre : dp_field((float)bx + 4.0f, y, live, count);
                    at[j][2] = right[j] = dp_field((float)bx + 8.0f, y, live, count);
                }
                have_right = 1;
            } else {
                have_right = 0;
            }
            for (int y = by; y < by + DP_BLOCK; y++) {
                u32 *out = dp_back + y * DW + bx, sky = row[y - by].sky;
                u32 water = row[y - by].water;
                int from = row[y - by].from, to = row[y - by].to;
                if (inside) {
                    for (int n = 0; n < DP_BLOCK; n++) out[n] = water;
                    continue;
                }
                u32 ripple = row[y - by].ripple;
                if (outside && (bx + DP_BLOCK <= from || bx >= to)) {
                    for (int n = 0; n < DP_BLOCK; n++) out[n] = sky;
                    continue;
                }
                float line[3], d = 0.0f, step = 0.0f;
                if (!outside) {
                    int half = (y - by) >> 2;
                    float down = ((float)((y - by) & 3) + 0.5f) * 0.25f;
                    for (int i = 0; i < 3; i++)
                        line[i] = at[half][i] + (at[half + 1][i] - at[half][i]) * down;
                }
                for (int n = 0; n < DP_BLOCK; n++, d += step) {
                    if (!outside && !(n & 3)) {
                        step = (line[(n >> 2) + 1] - line[n >> 2]) * 0.25f;
                        d = line[n >> 2] + step * 0.5f;
                    }
                    u32 under = bx + n >= from && bx + n < to ? ripple : sky;
                    if (outside) { out[n] = under; continue; }
                    if (d >= 0.5f) {
                        float near = (DP_SHADOW - d) / DP_SHADOW;
                        out[n] = near > 0.0f ? dp_mix(under, 0x000000U, (u32)(near * near * 150.0f))
                                             : under;
                        continue;
                    }
                    u32 tone = water;
                    if (d > -3.5f) tone = dp_mix(water, DP_RIM, (u32)((d + 3.5f) * 40.0f));
                    if (d > -0.5f) tone = dp_mix(tone, under, (u32)((d + 0.5f) * 256.0f));
                    out[n] = tone;
                }
            }
        }
    }
}

/* ---- words and pictures ---- */

struct dp_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent;
};

static const struct dp_font dp_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT};
static const struct dp_font dp_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT};
static const struct dp_font dp_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT};

static const struct xmb_glyph *dp_glyph(const struct dp_font *font, char c) {
    u32 code = (u8)c;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U : (u32)('?' - 32)];
}

static int dp_coded(const char *text) {
    if (look_marked(text)) return 1;
    for (; *text; text++)
        if (language_byte(*text) || (u8)*text >= 0x7fU) return 1;
    return 0;
}

static int dp_width(const struct dp_font *font, const char *text) {
    int width = 0;
    if (dp_coded(text)) return (int)string_length(text) * 12;
    while (*text) width += dp_glyph(font, *text++)->advance;
    return width;
}

/* Words with their middle at y, cut with dots at limit. Returns where they end. */
static int dp_text(const struct dp_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int top = y - font->ascent * 55 / 100 - 2, end = x + limit, cut;
    if (dp_coded(text)) {
        /* A language's own letters, which only the menu's font knows. */
        if (x >= dp_clip.x0 && x < dp_clip.x1 && y >= dp_clip.y0 && y < dp_clip.y1)
            draw_text_limited(x, y - 7, text, 2, dp_mix(DP_WATER, tone, alpha), (u32)(limit / 12));
        return x + dp_width(font, text);
    }
    cut = dp_width(font, text) > limit;
    if (cut) end -= 3 * dp_glyph(font, '.')->advance;
    while (*text) {
        const struct xmb_glyph *g = dp_glyph(font, *text++);
        const u8 *mask = font->bits + g->at;
        if (x + g->advance > end) break;
        int left = x + g->left, y0 = top + g->top;
        int from = left < dp_clip.x0 ? dp_clip.x0 - left : 0;
        int to = left + g->width > dp_clip.x1 ? dp_clip.x1 - left : g->width;
        int first = y0 < dp_clip.y0 ? dp_clip.y0 - y0 : 0;
        int last = y0 + g->height > dp_clip.y1 ? dp_clip.y1 - y0 : g->height;
        for (int row = first; row < last; row++) {
            u32 *out = dp_back + (y0 + row) * DW;
            const u8 *in = mask + row * g->width;
            for (int column = from; column < to; column++) {
                u32 a = in[column];
                int px = left + column;
                if (a) out[px] = dp_mix(out[px], tone, a * alpha >> 8);
            }
        }
        x += g->advance;
    }
    if (cut) x = dp_text(font, x, y, "...", tone, alpha, limit);
    return x;
}

static void dp_centred(const struct dp_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = dp_width(font, text);
    if (width > limit) width = limit;
    (void)dp_text(font, x - width / 2, y, text, tone, alpha, limit);
}

/* The menu's words are capitals; here they are written as titles. */
static const char *dp_title(const char *label, char *out, u32 size) {
    u32 length = 0U;
    int first = 1;
    if (dp_coded(label)) return label;
    for (; label[length] && length + 1U < size; length++) {
        char c = label[length];
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = c == ' ' || c == '&' || c == '/' || c == '-';
        out[length] = c;
    }
    out[length] = 0;
    return out;
}

static void dp_told(const struct look_lines *told, int cx, int y) {
    if (told->who[0]) dp_centred(&dp_small, cx, y, told->who, DP_CREAM, 256U, 204);
    if (told->what[0]) dp_centred(&dp_small, cx, y + 20, told->what, DP_DIM, 256U, 204);
}

/* A node's name is a title, as is a system's: "Game Boy" is words and "SNES"
 * is not. A game's or a file's is its own. */
static const char *dp_item_title(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        const char *at = name;
        while (*at && *at != ' ') at++;
        return *at ? dp_title(name, out, size) : name;
    }
    return item >= ITEM_NODE && item < ITEM_SYSTEM ? dp_title(name, out, size) : name;
}

/* An icon, its middle at (cx, cy), 32 or 64 pixels. */
static void dp_icon(int cx, int cy, u32 icon, int size, u32 tone, u32 alpha) {
    const u8 *mask = size == 64 ? xmb_icons + icon * 4096U : xmb_icons_half + icon * 1024U;
    int left = cx - size / 2, top = cy - size / 2;
    for (int y = 0; y < size; y++) {
        if (top + y < dp_clip.y0 || top + y >= dp_clip.y1) continue;
        for (int x = 0; x < size; x++) {
            u32 a = mask[y * size + x];
            if (a && left + x >= dp_clip.x0 && left + x < dp_clip.x1) {
                u32 *out = &dp_back[(top + y) * DW + left + x];
                *out = dp_mix(*out, tone, a * alpha >> 8);
            }
        }
    }
}

static const struct dp_root {
    const char *key;
    u32 tone;
    u8 icon;
} dp_roots[] = {
    {"menu-play", 0xff7d86U, XI_PLAY},        {"menu-listen", 0xffb656U, XI_LISTEN},
    {"menu-read", 0xd6dd5aU, XI_READ},        {"menu-watch", 0x55dcb0U, XI_WATCH},
    {"menu-create", 0x58c6f4U, XI_CREATE},    {"menu-tools", 0x94a4ffU, XI_TOOLS},
    {"menu-recent", 0xc98cf5U, XI_CLOCK},     {"menu-manage", 0x80d878U, XI_SLIDERS},
    {"menu-quit", 0xff9060U, XI_POWER},       {"menu-favorites", 0xffd860U, XI_STAR},
    {"menu-collections", 0x78bcffU, XI_STACK},
};

static struct dp_root dp_root_of(u32 node) {
    struct dp_root look = {"", 0xa9a0ffU, XI_APP};
    const char *key = menu_node[node].key;
    for (u32 i = 0U; key && i < sizeof(dp_roots) / sizeof(dp_roots[0]); i++)
        if (string_starts_with(key, dp_roots[i].key)) return dp_roots[i];
    return look;
}

/* ---- where everything belongs ---- */

/* Down the left, along the foot, up the right: one walk round the border. */
static const struct dp_rect dp_small_tab[DP_TILES] = {
    {-40, 74, 92, 158},   {-40, 186, 92, 270},  {-40, 298, 92, 382},
    {150, 408, 274, 520}, {298, 408, 422, 520}, {446, 408, 570, 520},
    {628, 298, 760, 382}, {628, 186, 760, 270}, {628, 74, 760, 158}};
static const struct dp_rect dp_big_tab[DP_TILES] = {
    {-40, 66, 150, 166},  {-40, 178, 150, 278}, {-40, 290, 150, 390},
    {140, 366, 284, 520}, {288, 366, 432, 520}, {436, 366, 580, 520},
    {570, 290, 760, 390}, {570, 178, 760, 278}, {570, 66, 760, 166}};
/* Where Up and Down go from each tile: they follow the border the eye sees. */
static const u8 dp_walk[DP_TILES][2] = {
    {8, 1}, {0, 2}, {1, 3}, {2, 0}, {1, 1}, {6, 8}, {7, 5}, {8, 6}, {0, 7}};

static u32 dp_tiles(u8 *row, u32 *muted) { return home_page_rows(row, muted); }

/* Which root this is, how far down, and which tile the root has (DP_TILES for
 * one without a tile, which comes up from the foot). */
static u32 dp_where(u32 *root, u32 *level) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = dp_tiles(row, &muted);
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 depth = 0U;
    if (view == VIEW_MENU && !menu_page) {
        u32 at = selection < count ? selection : 0U;
        *root = count ? row[at] : 0U;
        *level = 0U;
        return at < DP_TILES ? at : DP_TILES - 1U;
    }
    while (node && menu_parent(node)) node = menu_parent(node), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    *root = node;
    *level = depth + 1U;
    for (u32 i = 0U; i < count && i < DP_TILES; i++)
        if (row[i] == node) return i;
    return DP_TILES;
}

/* The panel of a root grows from the edge its tile is on: 0 left, 1 foot,
 * 2 right. */
static u32 dp_edge(u32 tile) { return view == VIEW_SEARCH ? 1U : tile < 3U ? 0U : tile < 6U || tile >= DP_TILES ? 1U : 2U; }

static void dp_targets(struct dp_rect *to) {
    static const struct dp_rect panel[3] = {
        {-40, 26, 486, 454}, {26, 56, 694, 520}, {234, 26, 760, 454}};
    static const struct dp_rect side[3] = {{522, 120, 760, 376}, {0, 0, 0, 0}, {-40, 120, 198, 376}};
    u32 root, level, tile = dp_where(&root, &level);
    int home = !level;
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = dp_tiles(row, &muted);
    for (u32 i = 0U; i < DP_SHAPES; i++) to[i] = (struct dp_rect){0, 0, 0, 0};
    if (!home) to[DP_DROP] = panel[dp_edge(tile)];
    for (u32 i = 0U; i < DP_TILES; i++) {
        /* The others sink into the border while a panel is out. */
        struct dp_rect r = home && i == tile ? dp_big_tab[i] : dp_small_tab[i];
        if (!home) {
            /* Far enough out that the border shows no bump. */
            if (i < 3U) r.x1 = -30.0f;
            else if (i < 6U) r.y0 = 510.0f;
            else r.x0 = 750.0f;
        }
        if (i < count) to[DP_TAB + i] = r;
    }
    to[DP_STATUS] = home ? (struct dp_rect){278, -40, 442, 40} : (struct dp_rect){322, -80, 398, -30};
    if (!home) to[DP_SIDE] = side[dp_edge(tile)];
}

/* ---- what is written on it ---- */

static const char *dp_row_value(u32 item, const char **name) {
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

static const char *dp_place(u32 root) {
    if (view == VIEW_MENU) return menu_node[menu_page].label;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) return catalog_media_category_name(active_media_category);
    if (view == VIEW_COLLECTION) return open_name;
    if (view == VIEW_SEARCH) return menu_node[menu_list_node[MENU_LIST_SEARCH]].label;
    return menu_node[view_node() ? view_node() : root].label;
}

static void dp_dot(int x, int y, int w, int h, u32 tone) { dp_fill(x, y, w, h, tone, 256U); }
/* A button and what it does; returns where the next one starts. */
static int dp_hint(int x, int y, const char *button, u32 tone, const char *word) {
    char title[48];
    tone = bird_key_fill(button, tone);
    const char *name = dp_title(word, title, sizeof(title));
    dp_disc(x + 9, y, 9, 9, tone);
    dp_centred(&dp_small, x + 9, y, bird_key_mark(button), bird_key_ink(button, 0x0a1016U), 256U, 24);
    bird_key_over(button, x + 9, y, 18, bird_key_ink(button, 0x0a1016U), dp_dot);
    return dp_text(&dp_small, x + 24, y, name, DP_DIM, 256U, 130) + 18;
}

/* The hints in a row from x, and no further than end. */
static void dp_hints(int x, int y, int end, int level) {
    const char *action = selected_action();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = dp_hint(x, y, "A", 0x6fd8a8U, menu_word[WORD_REPLACE]);
        (void)dp_hint(x, y, "B", 0xf0808eU, menu_word[WORD_KEEP]);
        return;
    }
    if (action) x = dp_hint(x, y, "A", 0x6fd8a8U, action);
    if (level) x = dp_hint(x, y, "B", 0xf0808eU, menu_word[WORD_BACK]);
    if (selected_can_be_favorite() && x + 100 <= end)
        x = dp_hint(x, y, "Y", 0xe6d870U,
                    menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
    if (random_scope() != RANDOM_NONE && x + 100 <= end)
        (void)dp_hint(x, y, "X", 0x88a4f4U, menu_word[WORD_RANDOM]);
}

/* A launch that waits for the card, or asks to replace one. */
static void dp_waiting(int x, int y, int limit) {
    char title[48];
    const char *head;
    int end;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) return;
    head = dp_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                : WORD_QUEUED],
                    title, sizeof(title));
    end = dp_text(&dp_small, x, y, head, 0xffd870U, 256U, 110);
    (void)dp_text(&dp_small, end + 8, y, pending_launch_name(&pending_launch), DP_CREAM, 256U,
                  x + limit - end - 8);
}

/* The top: the tiles on their swellings, and in the middle what is inside the
 * chosen one. */
static void dp_home(void) {
    u8 row[MENU_ROWS_MAX], inner[MENU_ROWS_MAX];
    u32 muted, count = dp_tiles(row, &muted), root, level, tile = dp_where(&root, &level);
    char title[64];
    for (u32 i = 0U; i < count && i < DP_TILES; i++) {
        /* The words ride on the liquid as it is now. */
        struct dp_root look = dp_root_of(row[i]);
        const char *name = dp_title(menu_node[row[i]].label, title, sizeof(title));
        int chosen = i == tile;
        /* The chosen one stands where the swelling is going, so it reads at once. */
        const struct dp_rect *r = chosen ? &dp_big_tab[i] : &dp_now[DP_TAB + i];
        int cx = i < 3U ? (int)r->x1 - (chosen ? 70 : 46)
                 : i < 6U ? (int)(r->x0 + r->x1) / 2 : (int)r->x0 + (chosen ? 70 : 46);
        int cy = i < 3U || i >= 6U ? (int)(r->y0 + r->y1) / 2 - 10
                                   : (int)r->y0 + (chosen ? 42 : 26);
        u32 faint = muted >> i & 1U ? 110U : 256U;
        dp_icon(cx, cy - (chosen ? 8 : 0), look.icon, chosen ? 64 : 32,
                chosen ? look.tone : DP_CREAM, faint);
        dp_centred(chosen ? &dp_mid : &dp_small, cx, cy + (chosen ? 36 : 26), name,
                   chosen ? look.tone : DP_DIM, faint, chosen ? 136 : 88);
    }
    if (!count) return;
    {
        struct dp_root look = dp_root_of(root);
        const char *name = dp_title(menu_node[root].label, title, sizeof(title));
        u32 inside = menu_node[root].kind == MENU_KIND_PAGE ? menu_page_rows(root, inner, &muted) : 0U;
        dp_centred(&dp_big, 360, 104, name, look.tone, 256U, 340);
        dp_fill(330, 128, 60, 3, look.tone, 200U);
        /* The first rows of a page, so that a root says what it holds. */
        for (u32 i = 0U; i < inside && i < 5U; i++)
            dp_centred(&dp_mid, 360, 164 + (int)i * 34,
                       dp_title(menu_node[inner[i]].label, title, sizeof(title)), DP_CREAM,
                       i == 4U && inside > 5U ? 90U : 200U, 300);
        if (!inside) dp_icon(360, 224, look.icon, 64, look.tone, 90U);
    }
    dp_waiting(200, 344, 320);
}

static void dp_search_keys(int left, u32 tone) {
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = left + (int)search_key_column(key) * 56;
        int y = 296 + (int)search_key_row(key) * 34;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0}, title[24];
        const char *label = !wide ? letter
            : dp_title(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE], title, sizeof(title));
        if (lit) dp_fill(x + 4, y - 15, width - 8, 30, tone, 120U);
        dp_centred(&dp_mid, x + width / 2, y, label, lit ? DP_CREAM : DP_DIM, 256U, width);
    }
}

/* A root's screen: the list on its panel. The words stand where the panel will
 * be from the first frame, so they can be read while it is still on its way. */
static void dp_list(u32 root, u32 tile, int level) {
    static const short text_left[3] = {30, 58, 260};
    struct dp_root look = dp_root_of(root);
    u32 tone = look.tone, edge = dp_edge(tile), count = current_count(), chosen = selection, first;
    u32 shown = view == VIEW_SEARCH ? 4U : edge == 1U ? 6U : 7U;
    int x = text_left[edge], width = edge == 1U ? 600 : 434, top = edge == 1U ? 130 : 102;
    char words[96], title[96];
    const char *place = view == VIEW_CHOICES ? item_name(choices.item)
                        : view == VIEW_ADD ? item_name(add_item) : dp_place(root);
    const char *note;
    if (view == VIEW_CHOICES) count = current_count();
    if (view == VIEW_ADD) count = add_rows();
    if (view == VIEW_SEARCH) {
        count = search_count;
        if (chosen == SEARCH_KEYS) chosen = 99999U;
        u32 length = 0U;
        while (length < search_length) words[length] = search_query[length], length++;
        words[length] = 0;
        place = length ? words : menu_word[WORD_SEARCH_HINT];
        top = 130;
    }
    {
        int head = edge == 1U ? 88 : 60;
        dp_icon(x + 16, head, look.icon, 32, tone, 256U);
        if (view == VIEW_MENU || (view != VIEW_SEARCH && view != VIEW_CHOICES &&
                                  view != VIEW_ADD && view != VIEW_GAMES))
            place = dp_title(place, title, sizeof(title));
        else if (view == VIEW_GAMES)
            place = dp_item_title(ITEM_SYSTEM | active_system, place, title, sizeof(title));
        (void)dp_text(&dp_big, x + 44, head, place, tone, 256U, width - 48);
        dp_fill(x, head + 22, width, 2, tone, 90U);
    }
    if (!count && view != VIEW_SEARCH) {
        (void)dp_text(&dp_mid, x + 12, top + 40, menu_word[WORD_LOADING], DP_DIM, 256U, 300);
    }
    first = chosen < count && chosen >= shown ? chosen - shown / 2U : 0U;
    if (first + shown > count) first = count > shown ? count - shown : 0U;
    for (u32 i = first; i < count && i < first + shown; i++) {
        int y = top + (int)(i - first) * (view == VIEW_SEARCH ? 34 : DP_ROW_STEP);
        u32 item = ITEM_NONE, lit = i == chosen, alpha = 256U;
        const char *name, *value;
        char row_title[96], value_title[64];
        if (view == VIEW_CHOICES) {
            name = menu_word[i ? WORD_POWER : WORD_EMULATOR];
            name = dp_title(name, row_title, sizeof(row_title));
            value = i ? choices_power_text() : choices_core_text();
        } else {
            item = item_on_row(i);
            name = item_name(item);
            if (!name) continue;
            value = dp_row_value(item, &name);
            if (!value && view == VIEW_ADD && add_row_is_member(i)) value = "*";
            name = dp_item_title(item, name, row_title, sizeof(row_title));
        }
        if (view == VIEW_MENU && row_is_muted(i)) alpha = 100U;
        if (lit) {
            look_chosen(y - 18, y + 18);
            dp_fill(x, y - 18, width, 36, tone, 56U);
            dp_fill(x, y - 18, 4, 36, tone, 256U);
        }
        int room = width - 28;
        if (value) {
            const char *shown_value = dp_title(value, value_title, sizeof(value_title));
            int w = dp_width(&dp_mid, shown_value);
            if (w > 170) w = 170;
            (void)dp_text(&dp_mid, x + width - 24 - w, y, shown_value, lit ? tone : DP_DIM, alpha, 170);
            if (lit && (view == VIEW_CHOICES ||
                        (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING))) {
                (void)dp_text(&dp_mid, x + width - 24 - w - 18, y, "<", tone, 256U, 20);
                (void)dp_text(&dp_mid, x + width - 14, y, ">", tone, 256U, 20);
            }
            room -= w + 44;
        }
        (void)dp_text(&dp_mid, x + 16, y, name, DP_CREAM, lit ? alpha : alpha * 200U >> 8, room);
    }
    if (view == VIEW_SEARCH) {
        if (search_length && !search_count)
            (void)dp_text(&dp_mid, x + 16, top, menu_word[WORD_NO_MATCH], DP_DIM, 256U, 500);
        dp_search_keys(80, tone);
    } else if (count > shown) {
        int room = (int)shown * DP_ROW_STEP - 8, size = room * (int)shown / (int)count;
        if (size < 8) size = 8;
        dp_fill(x + width + 8, top - 16, 3, room, DP_DIM, 60U);
        dp_fill(x + width + 8, top - 16 + (room - size) * (int)first / (int)(count - shown), 3, size,
                tone, 256U);
    }
    note = view == VIEW_CHOICES ? choices_note() : view == VIEW_SEARCH ? 0 : selected_note();
    {
        u32 item = view == VIEW_CHOICES || view == VIEW_ADD || chosen >= count ? ITEM_NONE
                                                                               : item_on_row(chosen);
        if (!note && item < ITEM_MEDIA && view != VIEW_GAMES && view != VIEW_SEARCH)
            note = catalog_system_name(catalog_entry_system(item));
    }
    if (view != VIEW_SEARCH) {
        if (pending_launch.kind != PENDING_LAUNCH_NONE) dp_waiting(x + 4, 394, width - 80);
        else if (note) (void)dp_text(&dp_small, x + 4, 394, note, DP_DIM, 256U, width - 80);
        if (chosen < count) {
            u32 length = append_number(words, 0U, chosen + 1U);
            words[length++] = '/';
            length = append_number(words, length, count);
            words[length] = 0;
            (void)dp_text(&dp_small, x + width - dp_width(&dp_small, words), 394, words, DP_DIM, 256U, 90);
        }
    }
    dp_hints(x + 4, view == VIEW_SEARCH ? 446 : 428, x + width, level);
    struct look_lines told;
    if (!look_lines(&told, in_small)) told.who[0] = told.what[0] = 0;
    /* The other side: a game's picture, or the root's sign, and its details. */
    if (edge != 1U) {
        int cx = edge == 0U ? 620 : 100;
        if (view_takes_pictures() && picture_width && picture_item == selected_game() &&
            picture_width <= 196U && picture_height <= 240U) {
            u32 px = (u32)cx - picture_width / 2U, py = 248U - picture_height / 2U;
            art_draw(dp_back + py * DW + px, DW, picture_blocks, picture_width, picture_height);
            dp_told(&told, cx, (int)(py + picture_height) + 24);
        } else {
            char name[48];
            dp_icon(cx, 224, look.icon, 64, tone, 220U);
            dp_centred(&dp_mid, cx, 292, dp_title(menu_node[root].label, name, sizeof(name)), tone,
                       256U, 180);
            dp_told(&told, cx, 324);
        }
    } else if (view_takes_pictures() && picture_width && picture_item == selected_game() &&
               picture_width <= 196U && picture_height <= 240U) {
        u32 px = 672U - picture_width, py = 372U - picture_height;
        art_draw(dp_back + py * DW + px, DW, picture_blocks, picture_width, picture_height);
        dp_told(&told, 574, (int)py - 34);
    } else
        dp_told(&told, 574, 338);
}

BAR_PUT(dipper_mark_put, dp_fill(x, y, 1, 1, colour, share))

static void dp_status(int home) {
    char text[8];
    u32 length, tone = charging_state == 1 ? 0x8ee08eU : DP_CREAM;
    if (!home) return;
    dp_bird(320, 17);
    int x = 418;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        x -= dp_width(&dp_small, text);
        (void)dp_text(&dp_small, x, 19, text, tone, 256U, 60);
        x -= 6;
    }
    (void)draw_bar_smooth(dipper_mark_put, x, 10, DP_CREAM, BAR_REGULAR);
}

/* ---- the frame ---- */

static void dp_show(struct dp_box box) {
    u32 none = 0U;
    box.x0 &= ~3, box.x1 = (box.x1 + 3) & ~3;
    (void)sys_ioctl(fb_fd, DP_VSYNC, &none);
    BIRD_PROFILE_RECTANGLE(box.x0, box.y0, box.x1 - box.x0, box.y1 - box.y0);
    for (int y = box.y0; y < box.y1; y++) {
        const xrgb_quad *from = (const xrgb_quad *)(const void *)(dp_back + y * DW + box.x0);
        volatile xrgb_quad *to =
            (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE + (u64)(u32)box.x0 * 4U);
        for (int n = (box.x1 - box.x0) / 8; n; n--) {
            to[0] = from[0]; to[1] = from[1];
            to += 2; from += 2;
        }
        if ((box.x1 - box.x0) & 4) *to = *from;
    }
    framebuffer_barrier();
}

/* The whole scene, as far as it is inside box. */
static void dp_compose(struct dp_box box) {
    volatile u8 *display = fb;
    u32 root, level, tile = dp_where(&root, &level);
#ifdef DIPPER_WHOLE
    box = dp_full; /* the check of the rectangles: the same film (test-dipper.sh) */
#endif
    /* The liquid is drawn in whole blocks, so the words over it are too. */
    box.x0 &= ~(DP_BLOCK - 1), box.y0 &= ~(DP_BLOCK - 1);
    box.x1 = (box.x1 + DP_BLOCK - 1) & ~(DP_BLOCK - 1);
    box.y1 = (box.y1 + DP_BLOCK - 1) & ~(DP_BLOCK - 1);
    dp_clip = box;
    dp_liquid(box);
    fb = (volatile u8 *)dp_back;
    if (!level) dp_home();
    else dp_list(root, tile, (int)level);
    dp_status(!level);
    if (!level) {
        /* Along the foot the swellings are; the hints stand above them. */
        dp_hints(286, 352, 440, 0);
    }
    fb = display;
    dp_show(box);
}

/* ---- movement ---- */

static void dp_grow(struct dp_box *box, const struct dp_rect *r) {
    const int reach = (int)(DP_JOIN + DP_SHADOW) + 14; /* measured by the check */
    if (r->x1 <= r->x0 || r->y1 <= r->y0) return;
    int x0 = (int)r->x0 - reach, y0 = (int)r->y0 - reach;
    int x1 = (int)r->x1 + reach, y1 = (int)r->y1 + reach;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > DW) x1 = DW;
    if (y1 > DH) y1 = DH;
    if (x0 < box->x0) box->x0 = x0;
    if (y0 < box->y0) box->y0 = y0;
    if (x1 > box->x1) box->x1 = x1;
    if (y1 > box->y1) box->y1 = y1;
}

/* A side that reaches outward leads; the one that follows is slower, so a shape
 * stretches on its way and draws itself together at the end. It goes a little
 * past and settles, as water does. */
static float dp_side(float from, float to, float outward, float t) {
    float u = t * (outward > 0.0f ? 1.3f : 1.0f);
    if (u > 1.0f) u = 1.0f;
    float left = u - 1.0f;
    float eased = 1.0f + 2.1f * left * left * left + 1.1f * left * left;
    return from + (to - from) * eased;
}

/* Puts every shape where it is at this moment and says what changed. */
static struct dp_box dp_step(u64 now) {
    struct dp_box box = {DW, DH, 0, 0};
    float t = DIPPER_MS ? (float)(u32)(now - dp_started) / (float)(DIPPER_MS + !DIPPER_MS) : 1.0f;
    if (t >= 1.0f) t = 1.0f, dp_moving = 0;
    for (u32 i = 0U; i < DP_SHAPES; i++) {
        struct dp_rect r, *from = &dp_from[i], *to = &dp_end[i];
        if (t >= 1.0f) r = dp_to[i];
        else {
            r.x0 = dp_side(from->x0, to->x0, from->x0 - to->x0, t);
            r.y0 = dp_side(from->y0, to->y0, from->y0 - to->y0, t);
            r.x1 = dp_side(from->x1, to->x1, to->x1 - from->x1, t);
            r.y1 = dp_side(from->y1, to->y1, to->y1 - from->y1, t);
        }
        if (r.x0 != dp_now[i].x0 || r.y0 != dp_now[i].y0 || r.x1 != dp_now[i].x1 ||
            r.y1 != dp_now[i].y1) {
            dp_grow(&box, &dp_now[i]);
            dp_grow(&box, &r);
            dp_now[i] = r;
        }
    }
    return box;
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    struct dp_rect to[DP_SHAPES];
    struct dp_box box, moved;
    u32 root, level, changed = 0U, muted, tiles = 1U;
    u8 row[MENU_ROWS_MAX];
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    /* A tile that came or went moves the words on the others. */
    for (u32 i = dp_tiles(row, &muted); i--;) tiles = tiles * 31U + row[i];
    (void)dp_where(&root, &level);
    u32 place = view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    dp_targets(to);
    for (u32 i = 0U; i < DP_SHAPES; i++)
        if (to[i].x0 != dp_to[i].x0 || to[i].y0 != dp_to[i].y0 || to[i].x1 != dp_to[i].x1 ||
            to[i].y1 != dp_to[i].y1)
            changed = 1U;
    int same = dp_shown && !changed && view == dp_was.view && menu_page == dp_was.page &&
               place == dp_was.place && level == dp_was.level;
    int deeper = dp_shown && !changed && level && dp_was.level &&
                 (view != dp_was.view || menu_page != dp_was.page || place != dp_was.place) &&
                 view != VIEW_ADD && dp_was.view != VIEW_ADD;
    if (changed || deeper) {
        for (u32 i = 0U; i < DP_SHAPES; i++) dp_from[i] = dp_now[i], dp_to[i] = dp_end[i] = to[i];
        u32 tile = dp_where(&root, &level);
        struct dp_rect *tab = &dp_from[DP_TAB + (tile < DP_TILES ? tile : 4U)];
        if (level && !dp_was.level && tile < DP_TILES) {
            /* The swelling itself stretches into the panel. */
            dp_from[DP_DROP] = *tab;
            *tab = to[DP_TAB + tile];
            dp_now[DP_TAB + tile] = *tab;
        } else if (!level && dp_was.level && tile < DP_TILES) {
            /* And the panel draws back into it; the swelling is it, at the end. */
            dp_end[DP_DROP] = to[DP_TAB + tile];
            dp_end[DP_TAB + tile] = *tab;
        } else if (deeper) {
            /* Further in: the panel draws a little breath and fills out again. */
            u32 edge = dp_edge(tile);
            if (edge == 0U) dp_from[DP_DROP].x1 -= 34.0f;
            else if (edge == 1U) dp_from[DP_DROP].y0 += 34.0f;
            else dp_from[DP_DROP].x0 += 34.0f;
        }
        /* Nothing moves before the card, or when the screen is at rest. */
        dp_moving = dp_shown && DIPPER_MS != 0U && look_may_animate() && !saver && !menu_dim_level;
        /* One step already, so the first frame shows the press. */
        dp_started = dp_moving ? now - DP_FRAME_MS : now - DIPPER_MS;
    }
    moved = dp_step(now);
    if (same && level) {
        /* Another row on the same screen: the panel and what is across from it. */
        u32 tile = dp_where(&root, &level);
        static const struct dp_box panel[3] = {{0, 24, 512, 456}, {24, 56, 696, 480}, {208, 24, 720, 456}};
        static const struct dp_box across[3] = {{512, 120, 720, 376}, {0, 0, 0, 0}, {0, 120, 208, 376}};
        u32 edge = dp_edge(tile);
        if (picture_width || view_takes_pictures() || edge == 1U) {
            box = panel[edge];
            if (edge != 1U) {
                if (across[edge].x0 < box.x0) box.x0 = across[edge].x0;
                if (across[edge].x1 > box.x1) box.x1 = across[edge].x1;
            }
        } else {
            box = panel[edge];
        }
    } else if (changed && dp_shown && !level && !dp_was.level && tiles == dp_was.tiles) {
        /* One tile to another: the swellings that change, and the middle. */
        box = moved;
        static const struct dp_rect middle = {190, 90, 530, 350};
        dp_grow(&box, &middle);
        for (u32 i = 0U; i < DP_TILES; i++)
            if (dp_from[DP_TAB + i].x0 != dp_to[DP_TAB + i].x0 ||
                dp_from[DP_TAB + i].y0 != dp_to[DP_TAB + i].y0)
                dp_grow(&box, &dp_to[DP_TAB + i]), dp_grow(&box, &dp_from[DP_TAB + i]);
    } else {
        box = dp_full;
    }
    if (dp_moving) {
        if (moved.x1 > moved.x0) {
            if (moved.x0 < box.x0) box.x0 = moved.x0;
            if (moved.y0 < box.y0) box.y0 = moved.y0;
            if (moved.x1 > box.x1) box.x1 = moved.x1;
            if (moved.y1 > box.y1) box.y1 = moved.y1;
        }
    }
    dp_was.tiles = tiles, dp_was.view = view, dp_was.page = menu_page, dp_was.place = place, dp_was.level = level;
    dp_compose(box);
    dp_shown = 1;
    dp_next_ms = boot_ms() + DP_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the pool and its border. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd < 0) {
        dp_clip = dp_full;
        dp_liquid(dp_full);
        dp_show(dp_full);
    }
    pending_render_invalid = 0U;
    return 1;
}

/* Nothing waits for a movement to end: every press acts at once and the next
 * morph starts from wherever the liquid is. */
static void look_input(void) {}

static void dp_choose(const u8 *row, u32 next) {
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[next]);
    chime(CHIME_MOVE);
}

/* The d-pad at the top. Left and Right walk the tiles as one list, in Home's
 * order and round its ends; Up and Down go to the neighbour along the border.
 * 1: done. */
static int look_press(u32 code, int *redraw) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, next;
    int way = code == BTN_DPAD_LEFT ? 0 : code == BTN_DPAD_RIGHT ? 1 : code == BTN_DPAD_UP ? 2
              : code == BTN_DPAD_DOWN ? 3 : -1;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || way < 0) return 0;
    count = dp_tiles(row, &muted);
    if (count > DP_TILES) count = DP_TILES;
    if (selection >= count) return 1;
    if (way < 2) {
        next = (selection + (way ? 1U : count - 1U)) % count;
    } else {
        next = dp_walk[selection][way - 2];
        /* A tile that isn't on this card: on to the last one, or from it round. */
        if (next >= count) next = selection + 1U == count ? 0U : count - 1U;
    }
    if (next == selection) return 1;
    *redraw = 1;
    dp_choose(row, next);
    return 1;
}

/* How straight the stick, held towards (x, y), points at a tile: 1 is straight. */
static float dp_aim(u32 tile, float x, float y) {
    const struct dp_rect *r = &dp_big_tab[tile];
    /* The middle of the part of the swelling that is on the screen, from the
     * middle of the screen. */
    float dx = ((r->x0 > 0.0f ? r->x0 : 0.0f) + (r->x1 < DW ? r->x1 : DW)) * 0.5f - DW / 2;
    float dy = ((r->y0 > 0.0f ? r->y0 : 0.0f) + (r->y1 < DH ? r->y1 : DH)) * 0.5f - DH / 2;
    return (x * dx + y * dy) / dp_sqrt((x * x + y * y) * (dx * dx + dy * dy));
}

/* The left stick at the top: the tile it points at is the chosen one. The stick
 * let go, the choice stays. Read once both axes of a report are in. 1: chose. */
static int look_stick(const struct input_event *event) {
    static s32 x, y;
    static int moved;
    u8 row[MENU_ROWS_MAX];
    u32 muted, count, best = 0U;
    float aim = -2.0f;
    if (event->type == DP_EV_ABS && event->code <= DP_ABS_Y) {
        *(event->code == DP_ABS_Y ? &y : &x) = event->value;
        moved = 1;
    }
    if (event->type != DP_EV_SYN || !moved) return 0;
    moved = 0;
    if (view != VIEW_MENU || menu_page || code_state || menu_dim_level ||
        pending_replacement == PENDING_REPLACEMENT_CONFIRM)
        return 0;
    if (x * x + y * y < DP_STICK * DP_STICK) return 0;
    count = dp_tiles(row, &muted);
    if (count > DP_TILES) count = DP_TILES;
    if (selection >= count) return 0;
    for (u32 i = 0U; i < count; i++) {
        float here = dp_aim(i, (float)x, (float)y);
        if (here > aim) aim = here, best = i;
    }
    /* Between two tiles the one already chosen stays, so it doesn't flicker. */
    if (best == selection || aim < dp_aim(selection, (float)x, (float)y) + 0.02f) return 0;
    dp_choose(row, best);
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!dp_moving) return timeout_ms;
    wait = dp_next_ms > now ? dp_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame of a morph, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    struct dp_box box;
    (void)look_hold_over(now); /* nothing moves by itself: nothing to draw */
    if (!dp_moving || now < dp_next_ms) return;
    dp_next_ms = now + DP_FRAME_MS;
    box = dp_step(now);
    if (box.x1 > box.x0) dp_compose(box);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void dp_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        dp_fill(x0 + in, y, x1 - x0 - 2 * in, 1, tone, 256U);
    }
}

/* A pool of the look's water with a soft rim; the chosen line is a drop of cream. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 44;
    dp_clip = (struct dp_box){0, 0, DW, DH};
    dp_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, DP_RIM);
    dp_slab(x0, top, x1, bottom, r, DP_WATER);

    (void)dp_text(&dp_big, x0 + 26, top + 30, v->title, DP_CREAM, 256U, 220);
    if (v->battery[0])
        (void)dp_text(&dp_small, x1 - 26 - dp_width(&dp_small, v->battery), top + 30, v->battery, DP_DIM, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? DP_WATER : DP_CREAM;
        if (lit) {
            dp_slab(x0 + 18, mid - 20, x1 - 18, mid + 20, 20, DP_CREAM);
            /* It swells out of the rim. */
            dp_slab(x0 - 3, mid - 13, x0 + 40, mid + 13, 13, DP_CREAM);
        }
        if (row == v->light) {
            (void)dp_text(&dp_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= dp_width(&dp_mid, v->value);
            (void)dp_text(&dp_mid, end, mid, v->value, tone, 256U, 90);
            (void)dp_text(&dp_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)dp_text(&dp_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = dp_text(&dp_small, x, y, "A ", DP_RIM, 256U, 40) + 8;
    x = dp_text(&dp_small, x, y, v->open, DP_DIM, 256U, 130) + 24;
    x = dp_text(&dp_small, x, y, "B ", DP_RIM, 256U, 40) + 8;
    (void)dp_text(&dp_small, x, y, v->back, DP_DIM, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(dp_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(dp_back);
    dp_centred(&dp_big, 360, 250, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(dp_back);
}
#endif
