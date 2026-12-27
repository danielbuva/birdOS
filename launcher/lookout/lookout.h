/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lookout: a theme for the menu (apps/lookout/README.md). A round card of bird
 * slides is clicked past a lens, one card for each place in the menu. A look
 * (bird-look.h, docs/FRONTENDS.md), chosen with -DBIRD_LOOK='"lookout/look.h"'.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what left and
 * right mean. Every frame is composed out of sight and
 * copied; nothing runs while nobody presses. */

#include "assets.generated.h"

/* The launcher has these further down. */
static __attribute__((noinline, minsize)) void open_place(u32 item);
__attribute__((noinline, minsize)) static u32 letter_on_row(u32 row);

#define LW 720
#define LH 480
#define LK_LENS_X 200
#define LK_LENS_Y 240
#define LK_LENS_R 150
#define LK_DISC_X (-150)        /* the card's hub is off the screen */
#define LK_DISC_R 500
#define LK_RING_R (LK_LENS_X - LK_DISC_X) /* where its windows are */
#define LK_STEP 91              /* 32 degrees, of 1024 a turn */
#define LK_HALF 48              /* half a window */
#define LK_TEXT_X 384
#define LK_CARD 12U             /* slides on one card */
#ifndef LOOKOUT_MOVE_MS
#define LOOKOUT_MOVE_MS 150U    /* a click; 0 builds one that doesn't move */
#endif
#define LK_FRAME_MS 16U
#define LK_FBIO_WAIT_VSYNC 0x40044620UL

#define LK_CREAM 0xeadfc4U
#define LK_INK 0x2b2a35U
#define LK_BRASS 0xd9b25fU

static u32 lk_back[LW * LH] __attribute__((aligned(4096)));
/* The table and the card at rest, drawn once. */
static u32 lk_rest[LW * LH] __attribute__((aligned(4096)));
static int lk_rest_drawn;
static int lk_shown;
static u64 lk_next_ms;

/* What is on the screen, so that a change can move there from here. */
static struct {
    u32 place, row, started_set;
    int turn, swap; /* which way the card turns, or comes in */
    u64 started;
} lk_at = {.place = ~0U};

/* ---- pixels ---- */

static inline u32 lk_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static int lk_sin(int angle) { return lk_sine[(u32)angle & 1023U]; }
static int lk_cos(int angle) { return lk_sin(angle + 256); }

static u32 lk_root(u32 value) {
#if defined(__clang__)
    /* All u32 values are exactly representable as double. Correct the
     * nearest hardware root to the original integer floor. */
    u64 q = (u64)__builtin_elementwise_sqrt((double)value);
    if (q * q > value) q--;
    if ((q + 1U) * (q + 1U) <= value) q++;
    return (u32)q;
#else
    if (!value) return 0U;
    u32 root = 0U, bit = 1U << ((31U - (u32)__builtin_clz(value)) & ~1U);
    for (; bit; bit >>= 2) {
        if (value >= root + bit) {
            value -= root + bit;
            root = (root >> 1) + bit;
        } else {
            root >>= 1;
        }
    }
    return root;
#endif
}

/* Where the drawing may go: for each row a span in sixteenths of a pixel. */
static int lk_from[LH], lk_to[LH], lk_top, lk_bottom;

static void lk_clip_screen(void) {
    lk_top = 0, lk_bottom = LH;
    for (int y = 0; y < LH; y++) lk_from[y] = 0, lk_to[y] = LW * 16;
}

/* A square of the given half with round corners; radius == half is a disc. */
static void lk_clip_round(int cx, int cy, int half, int radius) {
    lk_top = cy - half < 0 ? 0 : cy - half;
    lk_bottom = cy + half > LH ? LH : cy + half;
    for (int y = lk_top; y < lk_bottom; y++) {
        /* Sampling at row centres gives identical widths on mirrored
         * rows. Reuse a row already calculated inside this clip. */
        int mirror = 2 * cy - 1 - y;
        if (mirror >= lk_top && mirror < y) {
            lk_from[y] = lk_from[mirror];
            lk_to[y] = lk_to[mirror];
            continue;
        }
        int dy = (y - cy) * 16 + 8, straight = (half - radius) * 16;
        int over = (dy < 0 ? -dy : dy) - straight, width = half * 16;
        if (over > 0) {
            u32 square = (u32)(radius * radius * 256 - over * over);
            width = straight + (over >= radius * 16 ? 0 : (int)lk_root(square));
        }
        lk_from[y] = cx * 16 - width;
        lk_to[y] = cx * 16 + width;
        if (lk_from[y] < 0) lk_from[y] = 0;
        if (lk_to[y] > LW * 16) lk_to[y] = LW * 16;
    }
}

static short lk_delta[LW + 2];
typedef u32 lk_four __attribute__((vector_size(16), aligned(4), may_alias));

/* Blend a run with a single coverage, preserving the packed RGB arithmetic. */
static void lk_run(u32 *out, int n, u32 tone, u32 share) {
    if (share >= 256U) {
        lk_four colour = {tone, tone, tone, tone};
        for (; n >= 32; n -= 32, out += 32) {
            *(lk_four *)(out + 0) = colour; *(lk_four *)(out + 4) = colour;
            *(lk_four *)(out + 8) = colour; *(lk_four *)(out + 12) = colour;
            *(lk_four *)(out + 16) = colour; *(lk_four *)(out + 20) = colour;
            *(lk_four *)(out + 24) = colour; *(lk_four *)(out + 28) = colour;
        }
        for (; n >= 16; n -= 16, out += 16) {
            *(lk_four *)(out + 0) = colour; *(lk_four *)(out + 4) = colour;
            *(lk_four *)(out + 8) = colour; *(lk_four *)(out + 12) = colour;
        }
        for (; n >= 4; n -= 4, out += 4) *(lk_four *)out = colour;
        for (; n > 0; n--, out++) *out = tone;
    } else {
        u32 keep = 256U - share, rb = (tone & 0xff00ffU) * share, g = (tone & 0x00ff00U) * share;
        for (; n >= 4; n -= 4, out += 4) {
            lk_four p = *(lk_four *)out;
            *(lk_four *)out = ((((p & 0xff00ffU) * keep + rb) >> 8) & 0xff00ffU) |
                              ((((p & 0x00ff00U) * keep + g) >> 8) & 0x00ff00U);
        }
        for (; n > 0; n--, out++) *out = lk_mix(*out, tone, share);
    }
}

/* Mark only the columns where a quarter-row's coverage changes.
 * Every marked delta is cleared during the same row's traversal. */
#define LK_EVENT_WORDS ((LW + 2 + 63) / 64)
static inline void lk_event(u64 *events, int x, int delta) {
    lk_delta[x] += delta;
    events[x >> 6] |= 1ULL << (x & 63);
}

static void lk_span(int a, int b, u64 *events) {
    int first = a >> 4, last = b >> 4;
    if (b <= a) return;
    if (first == last) {
        lk_event(events, first, b - a);
        lk_event(events, first + 1, a - b);
        return;
    }
    int leading = 16 - (a & 15), trailing = b & 15;
    lk_event(events, first, leading);
    lk_event(events, first + 1, 16 - leading);
    lk_event(events, last, trailing - 16);
    lk_event(events, last + 1, -trailing);
}

#define LK_POINTS 48U

/* A filled polygon, points in sixteenths, its edges smoothed. */
static void lk_poly(const int *x, const int *y, u32 count, u32 tone, u32 alpha) {
    int low = y[0], high = y[0], left = x[0], right = x[0];
    for (u32 i = 1U; i < count; i++) {
        if (y[i] < low) low = y[i];
        if (y[i] > high) high = y[i];
        if (x[i] < left) left = x[i];
        if (x[i] > right) right = x[i];
    }
    low >>= 4, high = (high + 15) >> 4;
    left >>= 4, right = (right + 15) >> 4;
    if (low < lk_top) low = lk_top;
    if (high > lk_bottom) high = lk_bottom;
    if (left < 0) left = 0;
    if (right > LW) right = LW;
    if (left >= right) return;
    /* Edges enter and leave the quarter-row scan in order of their y
     * bounds. Keep the original directed intersection arithmetic. */
    struct lk_edge { int low, high, x, y, dx, dy; } edge[LK_POINTS];
    u32 edges = 0U, next = 0U, active_count = 0U;
    u8 active[LK_POINTS];
    for (u32 i = 0U, j = count - 1U; i < count; j = i++) {
        if (y[i] == y[j]) continue;
        struct lk_edge e = {y[i] < y[j] ? y[i] : y[j], y[i] > y[j] ? y[i] : y[j],
                            x[i], y[i], x[j] - x[i], y[j] - y[i]};
        u32 k = edges++;
        for (; k && edge[k - 1U].low > e.low; k--) edge[k] = edge[k - 1U];
        edge[k] = e;
    }
    for (int row = low; row < high; row++) {
        int from = lk_from[row], to = lk_to[row];
        int start = left > (from >> 4) ? left : from >> 4;
        int stop = right < ((to + 15) >> 4) ? right : (to + 15) >> 4;
        if (from >= to || start >= stop) continue;
        u32 *out = lk_back + (u32)row * LW;
        u64 events[LK_EVENT_WORDS] = {0};
        for (int quarter = 0; quarter < 4; quarter++) {
            int at = row * 16 + 2 + quarter * 4;
            int cross[LK_POINTS];
            u32 found = 0U;
            while (next < edges && edge[next].low <= at) {
                if (edge[next].high > at) active[active_count++] = (u8)next;
                next++;
            }
            u32 keep = 0U;
            for (u32 i = 0U; i < active_count; i++) {
                const struct lk_edge *e = &edge[active[i]];
                if (e->high <= at) continue;
                active[keep++] = active[i];
                int value = e->x + e->dx * (at - e->y) / e->dy;
                u32 k;
                for (k = found++; k && cross[k - 1U] > value; k--) cross[k] = cross[k - 1U];
                cross[k] = value;
            }
            active_count = keep;
            for (u32 i = 0U; i + 1U < found; i += 2U)
                lk_span(cross[i] < from ? from : cross[i], cross[i + 1U] > to ? to : cross[i + 1U], events);
        }
        int coverage = 0, pos = start;
        for (int w = start >> 6; w <= (stop + 1) >> 6; w++) {
            u64 bits = events[w];
            while (bits) {
                int i = w * 64 + __builtin_ctzll(bits);
                int end = i < stop ? i : stop;
                if (coverage && pos < end) lk_run(out + pos, end - pos, tone, (u32)coverage * 4U * alpha >> 8);
                coverage += lk_delta[i];
                lk_delta[i] = 0;
                pos = i;
                bits &= bits - 1U;
            }
        }
        if (coverage && pos < stop) lk_run(out + pos, stop - pos, tone, (u32)coverage * 4U * alpha >> 8);
    }
}

static void lk_fill_span(u32 *out, int from, int to, u32 tone, u32 alpha) {
    if (to <= from) return;
    int first = from >> 4, last = to >> 4;
    if (from & 15) {
        out[first] = lk_mix(out[first], tone, (u32)(16 - (from & 15)) * alpha >> 4);
        first++;
    }
    lk_run(out + first, last - first, tone, alpha);
    if (to & 15 && last < LW) out[last] = lk_mix(out[last], tone, (u32)(to & 15) * alpha >> 4);
}

/* One colour over the whole clip, or two from top to bottom. */
static void lk_fill(u32 top, u32 bottom, u32 alpha) {
    int height = lk_bottom - lk_top;
    for (int y = lk_top; y < lk_bottom; y++) {
        u32 tone = lk_mix(top, bottom, (u32)((y - lk_top) * 256 / (height ? height : 1)));
        lk_fill_span(lk_back + (u32)y * LW, lk_from[y], lk_to[y], tone, alpha);
    }
}

static void lk_disc(int cx, int cy, int radius, u32 tone, u32 alpha) {
    lk_clip_round(cx, cy, radius, radius);
    lk_fill(tone, tone, alpha);
    lk_clip_screen();
}

/* A disc less a smaller one in it: what a disc on top would not cover. */
static void lk_ring(int cx, int cy, int outer, int inner, u32 tone, u32 alpha) {
    int from[LH], to[LH];
    lk_clip_round(cx, cy, inner, inner);
    for (int y = lk_top; y < lk_bottom; y++) from[y] = lk_from[y], to[y] = lk_to[y];
    int top = lk_top, bottom = lk_bottom;
    /* The two sides have the same outer span. Compute it only once;
     * each row retains the original left-then-right edge blend order. */
    lk_clip_round(cx, cy, outer, outer);
    tone &= 0xffffffU;
    for (int y = lk_top; y < lk_bottom; y++) {
        u32 *out = lk_back + (u32)y * LW;
        if (y >= top && y < bottom) {
            lk_fill_span(out, lk_from[y], from[y], tone, alpha);
            lk_fill_span(out, to[y], lk_to[y], tone, alpha);
        } else {
            lk_fill_span(out, lk_from[y], lk_to[y], tone, alpha);
        }
    }
    lk_clip_screen();
}

static void lk_band(int x, int y, int width, int height, u32 tone, u32 alpha) {
    int left = x < 0 ? 0 : x, right = x + width > LW ? LW : x + width;
    if (right <= left) return;
    for (int row = y < 0 ? 0 : y; row < y + height && row < LH; row++)
        lk_run(lk_back + row * LW + left, right - left, tone & 0xffffffU, alpha);
}

/* ---- slides ---- */

/* A slide in the clip: its sky, then its shapes from far to near. drop moves it
 * in from above or below, the near things further than the far ones. */
static void lk_slide(int cx, int cy, int half, u32 scene, u32 plumage, int drop) {
    static const u8 depth[3] = {8, 13, 20};
    int left = (cx - half) * 16, top = (cy - half) * 16;
    lk_fill(lk_skies[scene * 2U], lk_skies[scene * 2U + 1U], 256U);
    for (u32 layer = 0U; layer < 3U; layer++) {
        int shift = top + drop * depth[layer];
        for (u32 at = lk_starts[scene]; at < lk_starts[scene + 1U];) {
            const u8 *shape = lk_shapes + at;
            u32 count = shape[2], color = shape[1];
            int x[LK_POINTS], y[LK_POINTS];
            at += 3U + count * 2U;
            if (shape[0] != layer || count > LK_POINTS) continue;
            for (u32 i = 0U; i < count; i++) {
                x[i] = left + shape[3U + i * 2U] * half * 32 / 255;
                y[i] = shift + shape[4U + i * 2U] * half * 32 / 255;
            }
            lk_poly(x, y, count,
                    color < 3U ? lk_plumage[plumage * 3U + color] : lk_palette[color], 256U);
        }
    }
}

static u32 lk_hash(const char *text) {
    u32 hash = 2166136261U;
    for (; text && *text; text++) hash = (hash ^ (u8)*text) * 16777619U;
    return hash;
}

static u32 lk_node_scene(u32 node) {
    static const struct { const char *start; u8 scene; } table[] = {
        {"menu-play-search", LS_SEARCH}, {"menu-play-systems", LS_GAME0},
        {"menu-play-ports", LS_GAME2}, {"menu-play-together", LS_SONG},
        {"menu-play", LS_PLAY}, {"menu-listen", LS_LISTEN}, {"menu-read", LS_READ},
        {"menu-watch", LS_WATCH}, {"menu-create", LS_CREATE}, {"menu-tools", LS_TOOLS},
        {"menu-recent", LS_RECENT}, {"menu-manage-system-about", LS_INFO},
        {"menu-manage-games", LS_FOLDER}, {"menu-manage-system-storage", LS_FOLDER},
        {"menu-manage-players", LS_SONG}, {"menu-manage-network", LS_GAME3},
        {"menu-manage-controls", LS_TOOLS}, {"menu-manage", LS_MANAGE},
        {"menu-quit", LS_QUIT}, {"menu-favorites", LS_STAR}, {"menu-collections", LS_STAR},
    };
    const char *key = menu_node[node].key;
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].start)) return table[i].scene;
    return LS_GAME3;
}

/* Which bird a row gets. The same row always gets the same one. */
static void lk_pick(u32 item, u32 *scene, u32 *plumage) {
    u32 index = item & ITEM_INDEX;
    const char *name = item_name(item);
    u32 hash = lk_hash(name);
    *plumage = hash % LK_PLUMAGES;
    if (item < ITEM_MEDIA) {
        *scene = LS_GAME0 + (hash >> 8) % 4U;
    } else if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        *scene = section == CATALOG_MEDIA_SECTION_LISTEN ? LS_SONG
                 : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? LS_READ : LS_WATCH;
    } else if (item < ITEM_SYSTEM) {
        *scene = lk_node_scene(index);
        /* The roots and their rows keep their colours from build to build. */
        *plumage = *scene % LK_PLUMAGES;
        if (menu_node[index].parent) *plumage = hash % LK_PLUMAGES;
    } else if (item < ITEM_CATEGORY) {
        *scene = LS_GAME0 + (hash >> 8) % 4U;
    } else if (item < ITEM_COLLECTION) {
        *scene = LS_FOLDER;
    } else {
        *scene = LS_STAR;
    }
}

/* A game's own picture, on a mount in the lens. */
static int lk_picture(int drop) {
    static u32 whole[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
    int width, height, x, y;
    if (!view_takes_pictures() || !picture_width || picture_item != selected_game()) return 0;
    art_draw(whole, picture_width, picture_blocks, picture_width, picture_height);
    width = (int)picture_width, height = (int)picture_height;
    if (width > 220) height = height * 220 / width, width = 220;
    if (height > 220) width = width * 220 / height, height = 220;
    lk_fill(0x3a3542U, 0x1c1a22U, 256U);
    x = LK_LENS_X - width / 2, y = LK_LENS_Y - height / 2 + drop;
    for (int row = 0; row < height; row++) {
        const u32 *from = whole + (u32)row * picture_height / (u32)height * picture_width;
        if (y + row < lk_top || y + row >= lk_bottom) continue;
        for (int column = 0; column < width; column++)
            lk_back[(y + row) * LW + x + column] = from[(u32)column * picture_width / (u32)width];
    }
    return 1;
}

/* ---- letters ---- */

struct lk_font {
    const struct lk_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};

static const struct lk_font lk_big = {lk_big_glyphs, lk_big_bits, LK_BIG_ASCENT, 3};
static const struct lk_font lk_mid = {lk_mid_glyphs, lk_mid_bits, LK_MID_ASCENT, 2};
static const struct lk_font lk_small = {lk_small_glyphs, lk_small_bits, LK_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int lk_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct lk_glyph *lk_next_glyph(const struct lk_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    u32 code = s[0];
    int used = 1;
    if (s[0] >= 0xc2 && s[0] < 0xe0 && (s[1] & 0xc0) == 0x80)
        code = (u32)(s[0] & 0x1f) << 6 | (u32)(s[1] & 0x3f), used = 2;
    else if (s[0] >= 0xe0 && s[0] < 0xf0 && (s[1] & 0xc0) == 0x80 && (s[2] & 0xc0) == 0x80)
        code = (u32)(s[0] & 0x0f) << 12 | (u32)(s[1] & 0x3f) << 6 | (u32)(s[2] & 0x3f), used = 3;
    *text += used;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U
                         : code >= 160U && code < 256U ? code - 160U + 95U
                         : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32)];
}

static int lk_width(const struct lk_font *font, const char *text) {
    int width = 0;
    if (lk_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += lk_next_glyph(font, &text)->advance;
    return width;
}

/* Draws from x, the middle of the letters at y; cuts with three dots what would
 * pass limit. Returns where it ended. */
static int lk_text(const struct lk_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x, cut;
    if (!alpha) return x;
    if (lk_coded(text)) {
        if (y - 4 * font->old_scale < 0 || y + 4 * font->old_scale >= LH) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone,
                          (u32)(limit / (6 * font->old_scale)));
        return x + lk_width(font, text);
    }
    text = look_said(text);
    cut = lk_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct lk_glyph *g = lk_next_glyph(font, &text);
        const u8 *bits = font->bits + g->at;
        if (pen + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int at = top + g->top + row;
            if (at < 0 || at >= LH) continue;
            for (int column = 0; column < g->width; column++) {
                int to = pen + g->left + column;
                u32 a = bits[row * g->width + column];
                if (a && to >= 0 && to < LW)
                    lk_back[at * LW + to] = lk_mix(lk_back[at * LW + to], tone, a * alpha >> 8);
            }
        }
        pen += g->advance;
    }
    if (cut) pen = lk_text(font, pen, y, "...", tone, alpha, limit);
    return pen;
}

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence. A name that already has small letters is left as it is. */
static const char *lk_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"}, {"Ii", "II"}, {"Iii", "III"},
    };
    u32 length = 0U;
    int first = 1;
    if (lk_coded(label)) return label;
    for (const char *at = label; *at; at++)
        if (*at >= 'a' && *at <= 'z' && !look_marked(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, first, out + length)) {
            length += 2U;
            first = 0;
            continue;
        }
        if (!first && c >= 'A' && c <= 'Z') c = (char)(c + 32);
        first = !sentence && (c == ' ' || c == '&' || c == '/' || c == '-' || c == '(');
        out[length++] = c;
    }
    out[length] = 0;
    for (u32 i = 0U; i < sizeof(kept) / sizeof(kept[0]); i++)
        for (u32 at = 0U; at < length; at++) {
            u32 n = 0U;
            while (kept[i][0][n] && out[at + n] == kept[i][0][n]) n++;
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') || (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

static const char *lk_title(const char *label, char *out, u32 size) {
    return lk_case(label, out, size, 0);
}

/* "GAME BOY" is words and "SNES" is not. */
static const char *lk_item_title(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        const char *at = name;
        while (*at && *at != ' ') at++;
        if (!*at) return name;
    }
    return lk_title(name, out, size);
}

/* ---- where we are ---- */

static void lk_where(u32 *root, u32 *level) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    u32 depth = 0U, at = node;
    while (at && menu_parent(at)) at = menu_parent(at), depth++;
    if (node) depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    *root = at;
    *level = depth;
}

static u32 lk_place(void) {
    u32 inner = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    return view << 24 | inner;
}

static u32 lk_count(void) {
    if (view == VIEW_ADD) return add_rows();
    if (view == VIEW_CHOICES) return current_count();
    return current_count();
}

/* The next root's card, from a root's own. */
static void lk_next_root(int direction) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, root, level, at = 0U;
    u32 count = menu_page_rows(MENU_NODE_HOME, row, &muted);
    lk_where(&root, &level);
    while (at < count && row[at] != root) at++;
    for (;;) {
        const struct menu_node *node;
        if (at >= count || (direction < 0 ? !at : at + 1U >= count)) return;
        at += (u32)direction;
        node = &menu_node[row[at]];
        if (muted >> at & 1U) continue;
        if (node->kind != MENU_KIND_PAGE && node->kind != MENU_KIND_LIST) continue;
        reset_selected_text_scroll();
        (void)go_to_menu_page(MENU_NODE_HOME, row[at]);
        if (node->kind == MENU_KIND_PAGE) (void)go_to_menu_page(row[at], 0U);
        else open_place(ITEM_NODE | row[at]);
        chime('1'); /* the lever: a new card */
        return;
    }
}

/* Left and right change the card: the next twelve of a long list, or the next
 * root's from a root. On a setting they are the launcher's, and change it.
 * 1: done here. */
static int look_press(u32 code, int *redraw) {
    u32 root, level, count;
    int direction;
    *redraw = 0;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state) return 0;
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT) return 0;
    if (view == VIEW_MENU && menu_page && selected_kind() == MENU_KIND_SETTING) return 0;
    direction = code == BTN_DPAD_LEFT ? -1 : 1;
    count = current_count();
    lk_where(&root, &level);
    if (count > LK_CARD) {
        u32 cards = (count + LK_CARD - 1U) / LK_CARD;
        u32 card = (selection / LK_CARD + cards + (u32)direction) % cards;
        u32 next = card * LK_CARD + selection % LK_CARD;
        reset_selected_text_scroll();
        selection = next < count ? next : count - 1U;
        chime('1'); /* the lever: a new card */
    } else if (level == 1U) {
        lk_next_root(direction);
    }
    *redraw = 1;
    return 1;
}

/* ---- the frame ---- */

static const char *lk_value(u32 item, const char **name) {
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

static void lk_background(void) {
    lk_clip_screen();
    lk_fill(0x23423aU, 0x0c1917U, 256U);
}

static void lk_paper(int off) {
    int hub = LK_DISC_X + off;
    lk_disc(hub + 8, LK_LENS_Y + 6, LK_DISC_R, 0U, 70U);
    lk_disc(hub, LK_LENS_Y, LK_DISC_R, LK_BRASS, 256U);
    lk_disc(hub, LK_LENS_Y, LK_DISC_R - 4, LK_CREAM, 256U);
}

/* The table with the card on it, off to the side while a card comes in. */
static void lk_table(int off) {
    if (off) {
        lk_background();
        lk_paper(off);
        return;
    }
    if (!lk_rest_drawn) {
        lk_background();
        lk_paper(0);
        for (u32 i = 0U; i < LW * LH; i += 2U)
            *(u64 *)(void *)&lk_rest[i] = *(const u64 *)(const void *)&lk_back[i];
        lk_rest_drawn = 1;
        return;
    }
    for (u32 i = 0U; i < LW * LH; i += 4U)
        *(xrgb_quad *)(void *)&lk_back[i] = *(const xrgb_quad *)(const void *)&lk_rest[i];
}

/* The card: cream paper round a hub off the screen, a window for each slide
 * near the lens and a notch for each of the card's twelve. */
static void lk_card(int off, int turn) {
    int hub = LK_DISC_X + off;
    u32 count = lk_count();
    /* Holes in the rim, which turn with the card. */
    for (int k = -4; k <= 4; k++) {
        int angle = k * (LK_STEP / 3) + turn / 3;
        int x = hub + (LK_DISC_R - 24) * lk_cos(angle) / 16384;
        int y = LK_LENS_Y + (LK_DISC_R - 24) * lk_sin(angle) / 16384;
        lk_disc(x, y, 5, 0xbfb092U, 256U);
    }
    for (int k = -2; k <= 2; k++) {
        int angle = k * LK_STEP + turn;
        int x = hub + LK_RING_R * lk_cos(angle) / 16384;
        int y = LK_LENS_Y + LK_RING_R * lk_sin(angle) / 16384;
        int row = (int)selection + k;
        u32 scene, plumage;
        /* The card goes round, as the selection does. */
        if (count > 2U) row = (row + 2 * (int)count) % (int)count;
        if (y < -LK_HALF * 2 || y > LH + LK_HALF * 2) continue;
        lk_clip_round(x, y, LK_HALF + 6, 16);
        lk_fill(LK_INK, LK_INK, 256U);
        lk_clip_round(x, y, LK_HALF, 11);
        if (row >= 0 && row < (int)count && item_name(item_on_row((u32)row))) {
            lk_pick(item_on_row((u32)row), &scene, &plumage);
            lk_slide(x, y, LK_HALF, scene, plumage, 0);
        } else {
            lk_fill(0x554f5cU, 0x39343fU, 256U); /* an empty window */
        }
        lk_clip_screen();
    }
}

static void lk_lens(u32 item, int drop) {
    u32 scene = LS_PLAY, plumage = 0U;
    lk_ring(LK_LENS_X + 7, LK_LENS_Y + 10, LK_LENS_R + 16, LK_LENS_R + 4, 0U, 90U);
    lk_ring(LK_LENS_X, LK_LENS_Y, LK_LENS_R + 16, LK_LENS_R + 12, 0x8a6a2cU, 256U);
    lk_ring(LK_LENS_X, LK_LENS_Y, LK_LENS_R + 13, LK_LENS_R + 4, LK_BRASS, 256U);
    lk_ring(LK_LENS_X, LK_LENS_Y, LK_LENS_R + 5, LK_LENS_R - 1, 0x14121aU, 256U);
    lk_clip_round(LK_LENS_X, LK_LENS_Y, LK_LENS_R, LK_LENS_R);
    if (!lk_picture(drop)) {
        if (item != ITEM_NONE && item_name(item)) lk_pick(item, &scene, &plumage);
        lk_slide(LK_LENS_X, LK_LENS_Y, LK_LENS_R, scene, plumage, drop);
    }
    lk_clip_screen();
    /* Two glints on the glass. */
    for (int angle = 560; angle <= 720; angle += 8) {
        int x = LK_LENS_X + (LK_LENS_R - 12) * lk_cos(angle) / 16384;
        int y = LK_LENS_Y + (LK_LENS_R - 12) * lk_sin(angle) / 16384;
        lk_disc(x, y, 3, 0xffffffU, 46U);
    }
    lk_disc(LK_LENS_X + 92, LK_LENS_Y + 92, 6, 0xffffffU, 40U);
}

/* The rows beside the card: the lit one large, three over and three under it. */
static void lk_captions(int shift) {
    struct look_lines told;
    if (view != VIEW_ADD && look_lines(&told, in_small)) {
        (void)lk_text(&lk_small, LK_TEXT_X, 408, told.who, 0xffffffU, 235U, 310);
        (void)lk_text(&lk_small, LK_TEXT_X, 430, told.what, 0xffffffU, 165U, 310);
    }
    static const short at[7] = {124, 154, 184, 226, 300, 334, 368};
    u32 count = lk_count();
    if (!count) {
        if (view != VIEW_MENU)
            (void)lk_text(&lk_mid, LK_TEXT_X, 226, menu_word[WORD_LOADING], 0xffffffU, 190U, 310);
        return;
    }
    for (int k = -3; k <= 3; k++) {
        char title[96], words[64], note[96];
        int row = (int)selection + k, lit = !k, y = at[k + 3] + (lit ? 0 : shift);
        u32 item = 0U, alpha = lit ? 256U : (u32)(k < 0 ? -k : k) == 1U ? 190U
                                 : (u32)(k < 0 ? -k : k) == 2U ? 140U : 90U;
        const char *name, *value = 0, *under = 0;
        int system = 0;
        const struct lk_font *font = lit ? &lk_big : &lk_mid;
        int end, limit = 312;
        if (row < 0 || row >= (int)count) continue;
        if (view == VIEW_CHOICES) {
            name = menu_word[row ? WORD_POWER : WORD_EMULATOR];
            value = row ? choices_power_text() : choices_core_text();
        } else {
            item = item_on_row((u32)row);
            name = item_name(item);
            if (!name) continue;
            value = lk_value(item, &name);
        }
        name = view == VIEW_CHOICES ? lk_title(name, title, sizeof(title))
               : item >= ITEM_NODE && item < ITEM_SYSTEM
                   ? lk_title(name, title, sizeof(title)) : lk_item_title(item, title, sizeof(title));
        if (view == VIEW_MENU && row_is_muted((u32)row)) alpha /= 3U;
        if (lit) {
            lk_band(LK_TEXT_X - 14, y - 25, LW - LK_TEXT_X + 14, 50, 0xffffffU, 30U);
            lk_band(LK_TEXT_X - 14, y - 25, 4, 50, LK_BRASS, 256U);
            under = view == VIEW_CHOICES ? choices_note() : view == VIEW_ADD ? 0 : selected_note();
            if (!under && view != VIEW_CHOICES && view != VIEW_GAMES && item < ITEM_MEDIA)
                under = lk_item_title(ITEM_SYSTEM | catalog_entry_system(item), words,
                                      sizeof(words)), system = 1;
        }
        if (value) limit = 312 - lk_width(&lk_mid, lk_title(value, words, sizeof(words))) - 44;
        if (limit < 120) limit = 120;
        end = lk_text(font, LK_TEXT_X, y, name, 0xffffffU, alpha, limit);
        if (value) {
            const char *shown = lk_title(value, words, sizeof(words));
            int width = lk_width(&lk_mid, shown), right = 690;
            (void)lk_text(&lk_mid, right - width, y, shown, LK_BRASS, alpha, width + 4);
            if (lit && (view == VIEW_CHOICES ||
                        (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING))) {
                (void)lk_text(&lk_mid, right - width - 18, y, "<", LK_BRASS, alpha, 20);
                (void)lk_text(&lk_mid, right + 10, y, ">", LK_BRASS, alpha, 20);
            }
        } else if (view == VIEW_ADD ? add_row_is_member((u32)row)
                                    : view != VIEW_FAVORITES && is_item_favorite(item)) {
            int x[5], star_y[5], cx = (end + 14 < 708 ? end + 14 : 708) * 16;
            for (int i = 0; i < 5; i++) {
                int angle = 768 + i * 410; /* every other tip of five */
                x[i] = cx + 8 * 16 * lk_cos(angle) / 16384;
                star_y[i] = y * 16 + 8 * 16 * lk_sin(angle) / 16384;
            }
            lk_poly(x, star_y, 5U, LK_BRASS, alpha);
        }
        if (under)
            (void)lk_text(&lk_small, LK_TEXT_X + 2, y + 38,
                          system ? under : lk_case(under, note, sizeof(note), 1), LK_BRASS, 230U, 316);
    }
}

/* What the card is, and where on it. */
static void lk_heading(void) {
    char title[96], line[64];
    u32 root, level, count = lk_count(), length = 0U;
#ifdef BIRD_GOODBYE
    const char *name = LOOK_SAYS("Home");
#else
    const char *name;
#endif
    lk_where(&root, &level);
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        name = lk_item_title(ITEM_SYSTEM | active_system, title, sizeof(title));
    else if (view == VIEW_MEDIA_ENTRIES)
        name = lk_title(catalog_media_category_name(active_media_category), title, sizeof(title));
    else if (view == VIEW_COLLECTION)
        name = lk_title(open_name, title, sizeof(title));
    else if (view == VIEW_ADD)
        name = "Add to";
    else if (view == VIEW_CHOICES)
        name = lk_item_title(choices.item, title, sizeof(title));
    else if (view != VIEW_MENU)
        name = lk_title(menu_node[view_node()].label, title, sizeof(title));
    else
        name = lk_title(menu_node[menu_page].label, title, sizeof(title));
    (void)lk_text(&lk_mid, LK_TEXT_X, 62, name, LK_BRASS, 256U, 320);
    if (count <= LK_CARD) return;
    u32 card = selection / LK_CARD, last = card * LK_CARD + LK_CARD - 1U;
    if (last >= count) last = count - 1U;
    static const char of[] = " of ";
    length = append_text(line, 0U, "Card ");
    length = append_number(line, length, card + 1U);
    length = append_text(line, length, of);
    length = append_number(line, length, (count + LK_CARD - 1U) / LK_CARD);
    if (view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES) {
        char a = (char)letter_on_row(card * LK_CARD), b = (char)letter_on_row(last);
        if (a >= 'a' && a <= 'z') a = (char)(a - 32);
        if (b >= 'a' && b <= 'z') b = (char)(b - 32);
        length = append_text(line, length, "    ");
        line[length++] = a;
        if (b != a) line[length++] = '-', line[length++] = b;
        line[length] = 0;
    }
    (void)lk_text(&lk_small, LK_TEXT_X + 1, 84, line, 0xffffffU, 150U, 320);
    /* This card's twelve slides. */
    for (u32 i = 0U; i < LK_CARD && card * LK_CARD + i < count; i++) {
        int lit = card * LK_CARD + i == selection;
        lk_disc(LK_TEXT_X + 4 + (int)i * 13, 101, lit ? 4 : 2, lit ? LK_BRASS : 0x8fa39cU, 256U);
    }
}

BAR_PUT(lookout_mark_put, lk_band(x, y, 1, 1, colour, share * 210U >> 8))

static void lk_status(void) {
    char text[8];
    u32 length, tone = charging_state == 1 ? 0x8ee08eU : 0xffffffU;
    int x = 696, y = 24;
    if (battery_percent >= 0 && battery_percent <= 100) {
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            x -= lk_width(&lk_small, text);
            (void)lk_text(&lk_small, x, y, text, 0xffffffU, 210U, 60);
            x -= 7;
        }
        if (bar_battery_icon()) {
            x -= 29;
            lk_band(x, y - 7, 26, 2, tone, 210U), lk_band(x, y + 5, 26, 2, tone, 210U);
            lk_band(x, y - 7, 2, 14, tone, 210U), lk_band(x + 24, y - 7, 2, 14, tone, 210U);
            lk_band(x + 26, y - 3, 3, 6, tone, 210U);
            lk_band(x + 4, y - 3, battery_percent * 18 / 100, 6, tone, 210U);
            x -= 8;
        }
    }
    (void)draw_bar_smooth(lookout_mark_put, x, y - 9, 0xffffffU, BAR_REGULAR);
}

static void lk_dot(int x, int y, int w, int h, u32 tone) { lk_band(x, y, w, h, tone, 256U); }
static int lk_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = lk_case(word, title, sizeof(title), 1);
    int width = lk_width(&lk_small, name);
    x -= width;
    (void)lk_text(&lk_small, x, 456, name, 0xffffffU, 170U, width + 4);
    width = lk_width(&lk_small, button);
    x -= width + 6;
    (void)lk_text(&lk_small, x, 456, bird_key_mark(button), LK_BRASS, 256U, width + 4);
    bird_key_over(button, x + width / 2, 456, 14, LK_BRASS, lk_dot);
    return x - 16;
}

static void lk_footer(void) {
    const char *action = selected_action();
    u32 root, level;
    int x = 704;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = lk_hint(x, "B", menu_word[WORD_KEEP]);
        (void)lk_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (random_scope() != RANDOM_NONE) x = lk_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = lk_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = lk_hint(x, "A", action);
        lk_where(&root, &level);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            (void)lk_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                            selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = lk_title(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                  ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title));
        int end = lk_text(&lk_small, 20, 456, head, LK_INK, 256U, 110);
        (void)lk_text(&lk_small, end + 8, 456, pending_launch_name(&pending_launch), LK_INK,
                      256U, 230);
    }
}

/* Search: what was typed, four finds and the keys, on the card's paper. */
static void lk_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    lk_top = 8, lk_bottom = 436;
    for (int y = lk_top; y < lk_bottom; y++) lk_from[y] = 24 * 16, lk_to[y] = 696 * 16;
    lk_fill(LK_CREAM, LK_CREAM, 256U);
    lk_clip_screen();
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = lk_text(&lk_big, 56, 46, text, LK_INK, 256U, 500);
        lk_band(end + 3, 34, 2, 26, 0xc9503fU, 256U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)lk_text(&lk_small, 664 - lk_width(&lk_small, text), 48, text, LK_INK, 160U, 80);
    } else {
        char hint[48];
        (void)lk_text(&lk_mid, 56, 46, lk_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1),
                      LK_INK, 150U, 400);
    }
    lk_band(40, 74, 640, 2, LK_BRASS, 256U);
    if (length && !search_count) {
        char words[48];
        (void)lk_text(&lk_mid, 92, 106, lk_case(menu_word[WORD_NO_MATCH], words, sizeof(words), 1),
                      LK_INK, 180U, 400);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 102 + (int)i * 37;
        u32 row = first + i, item = item_on_row(row), scene, plumage;
        if (row == selection) lk_band(40, y - 18, 640, 36, LK_BRASS, 120U);
        lk_pick(item, &scene, &plumage);
        lk_clip_round(64, y, 16, 5);
        lk_slide(64, y, 16, scene, plumage, 0);
        lk_clip_screen();
        (void)lk_text(&lk_mid, 92, y, lk_item_title(item, title, sizeof(title)), LK_INK, 256U, 576);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 270 + (int)search_key_row(key) * 40;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
            : lk_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                      word, sizeof(word), 1);
        if (lit) lk_band(x + 3, y - 18, width - 6, 36, LK_INK, 256U);
        (void)lk_text(wide ? &lk_small : &lk_mid,
                      x + (width - lk_width(wide ? &lk_small : &lk_mid, label)) / 2, y, label,
                      lit ? LK_CREAM : LK_INK, 256U, width);
    }
}

/* How far of the click is left, in 1/256: it goes a little past and back, as a
 * card does at its stop. */
static int lk_left(u64 now) {
    u32 t = (u32)(now - lk_at.started);
    int u, square;
    if (!lk_at.started_set || LOOKOUT_MOVE_MS == 0U || t >= LOOKOUT_MOVE_MS) return 0;
    u = 256 - (int)(t * 256U / (LOOKOUT_MOVE_MS ? LOOKOUT_MOVE_MS : 1U));
    square = u * u / 256;
    return square * u / 256 * 2 - square + u * square / 512;
}

/* Notes what changed since the last frame and starts moving towards it. */
static void lk_follow(u64 now) {
    u32 place = lk_place(), count = lk_count();
    int turn = 0, swap = 0;
    if (lk_at.place == ~0U) {
        lk_at.place = place, lk_at.row = selection;
        return;
    }
    if (place != lk_at.place) {
        swap = 1;
    } else if (selection == lk_at.row) {
        return;
    } else if (count > LK_CARD && selection / LK_CARD != lk_at.row / LK_CARD &&
               selection != lk_at.row + 1U && selection + 1U != lk_at.row) {
        swap = 1;
    } else {
        /* One step, also round the end. */
        turn = selection > lk_at.row ? 1 : -1;
        if (selection + 1U == count && !lk_at.row) turn = -1;
        if (!selection && lk_at.row + 1U == count) turn = 1;
    }
    lk_at.place = place, lk_at.row = selection;
    if (!LOOKOUT_MOVE_MS || !look_may_animate()) return;
    lk_at.turn = turn, lk_at.swap = swap;
    lk_at.started_set = 1;
    /* One step already, so the first frame shows the press. */
    lk_at.started = now - LK_FRAME_MS;
}

static void lk_compose(void) {
    volatile u8 *display = fb;
    u64 now = boot_ms();
    int left, off, turn, drop;
    u32 ignored;
    lk_follow(now);
    left = lk_left(now);
    off = lk_at.swap ? -300 * left / 256 : 0;
    turn = lk_at.turn * LK_STEP * left / 256;
    drop = (lk_at.swap ? -90 : lk_at.turn * 70) * left / 256;
    if (view == VIEW_SEARCH) lk_background();
    else lk_table(off);
    fb = (volatile u8 *)lk_back;
    if (view == VIEW_SEARCH) {
        lk_search();
    } else {
        u32 item = ITEM_NONE;
        if (view == VIEW_CHOICES) item = choices.item;
        else if (view == VIEW_ADD) item = add_item;
        else if (current_count()) item = item_on_row(selection);
        lk_card(off, turn);
        lk_lens(item, drop);
        lk_captions(lk_at.turn * 34 * left / 256);
        lk_heading();
        lk_status();
    }
    lk_footer();
    fb = display;
    (void)sys_ioctl(fb_fd, LK_FBIO_WAIT_VSYNC, &ignored);
    {
        const u64 *from = (const u64 *)lk_back;
        volatile u64 *to = (volatile u64 *)fb;
        BIRD_PROFILE_RECTANGLE(0, 0, LW, LH);
        for (u32 n = LW * LH / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    lk_compose();
    lk_shown = 1;
    lk_next_ms = boot_ms() + LK_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the table and the empty viewer. */
static int look_startup(void) {
    if (!look_screen()) return 0;
#ifndef BIRD_GOODBYE
    /* The first interactive composition builds the same table cache. */
    if (input_fd >= 0) {
        pending_render_invalid = 0U;
        return 1;
    }
#endif
    lk_table(0);
    lk_disc(LK_LENS_X, LK_LENS_Y, LK_LENS_R + 16, LK_BRASS, 256U);
    lk_disc(LK_LENS_X, LK_LENS_Y, LK_LENS_R, 0x14121aU, 256U);
    for (u32 i = 0U; i < LW * LH; i += 2U)
        *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(lk_back + i);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* A frame past the end of a click, so that the last one drawn is at rest. */
static int lk_moving(void) {
    return lk_shown && !saver && !menu_dim_level && lk_at.started_set;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!lk_moving()) return timeout_ms;
    wait = lk_next_ms > now ? lk_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now); /* nothing moves by itself: nothing to draw */
    if (!lk_moving() || now < lk_next_ms) return;
    if (now - lk_at.started >= LOOKOUT_MOVE_MS) lk_at.started_set = 0U;
    lk_next_ms = now + LK_FRAME_MS;
    lk_compose();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void lk_qfill(int x, int y, int w, int h, u32 tone) {
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) lk_back[row * 720 + column] = tone;
}

static void lk_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        lk_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A trail board: cream card in a double frame, the chosen line in dark ink. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 12;

    lk_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, LK_INK);
    lk_slab(x0, top, x1, bottom, r, LK_CREAM);
    lk_slab(x0 + 6, top + 6, x1 - 6, bottom - 6, 8, LK_INK);
    lk_slab(x0 + 8, top + 8, x1 - 8, bottom - 8, 7, LK_CREAM);
    (void)lk_text(&lk_big, x0 + 26, top + 30, v->title, LK_INK, 256U, 220);
    if (v->battery[0])
        (void)lk_text(&lk_small, x1 - 26 - lk_width(&lk_small, v->battery), top + 30, v->battery, 0x6d6558U, 256U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? LK_CREAM : LK_INK;
        if (lit) lk_slab(x0 + 18, mid - 21, x1 - 18, mid + 21, 8, LK_INK);
        if (row == v->light) {
            (void)lk_text(&lk_mid, end - 10, mid, ">", tone, 256U, 20), end -= 22;
            end -= lk_width(&lk_mid, v->value);
            (void)lk_text(&lk_mid, end, mid, v->value, tone, 256U, 90);
            (void)lk_text(&lk_mid, end - 20, mid, "<", tone, 256U, 20), end -= 34;
        }
        (void)lk_text(&lk_mid, x0 + 44, mid, v->label[row], tone, 256U, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = lk_text(&lk_small, x, y, "A ", 0xb4532aU, 256U, 40) + 8;
    x = lk_text(&lk_small, x, y, v->open, 0x6d6558U, 256U, 130) + 24;
    x = lk_text(&lk_small, x, y, "B ", 0xb4532aU, 256U, 40) + 8;
    (void)lk_text(&lk_small, x, y, v->back, 0x6d6558U, 256U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(lk_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(lk_back);
    (void)lk_text(&lk_big, 470, 240, goodbye_title(), 0xf0e4c4U, 256U, 230);
    goodbye_give(lk_back);
}
#endif
