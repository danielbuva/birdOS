/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lyrebird: a menu that is the player's own (apps/lyrebird/README.md). A picture
 * behind it, an accent colour, one of three layouts and a dark or a light page,
 * all changed on the handheld: START on the top screen, then the arrows. The
 * favorites stand in a row there, games and music side by side, and what has no
 * artwork gets a sleeve of its own. Named after the bird that makes every sound
 * it hears its own.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what the d-pad
 * means at the top. The picture is drawn once; a frame copies it and draws the
 * words over it, only inside the rectangle that changed, and nothing runs while
 * nothing moves. Part of bird-launcher.c. */

#include "../xmbird/assets.generated.h" /* our own icons and the M PLUS 1p letters */
#include "assets.generated.h"           /* large letters */
#include "../kit/kept.h"

#define LW 720
#define LH 480
#ifndef LYREBIRD_MS
#define LYREBIRD_MS 140U /* a highlight's glide; 0 builds one that doesn't move */
#endif
#define LB_FRAME_MS 16U
#define LB_VSYNC 0x40044620UL
#define LB_ROOTS 12U
#define LB_SHELF 5U
#define LB_TILE_W 128
#define LB_TILE_H 100
#define LB_SHELF_Y 340
#define LB_ROW 38
#define LB_ROWS 8U
#define LB_APPS_READY "/run/bird/application-contract-ready"
#define LB_WAIT_MS 10000U
#define LB_CHECK_MS 100U
#ifndef LB_STATE
#define LB_STATE "/storage/bird-data/Bird/state/lyrebird"
#define LB_STATE_TEMP "/storage/bird-data/Bird/state/lyrebird.tmp"
#endif
/* The four choices alone, for the theme's start archive: themes.py copies them
 * from the card into it as CHOICE_BUILT (apps/lyrebird/README.md). */
#define LB_CHOICE "/storage/bird-data/Bird/state/theme-choice-lyrebird"
#define LB_CHOICE_TEMP "/storage/bird-data/Bird/state/theme-choice-lyrebird.tmp"
#define LB_CHOICE_BUILT "/opt/bird/theme/choice"
#define LB_BUILT_KEPT "/run/bird/lyrebird-built"
#define LB_BUILT_KEPT_TEMP "/run/bird/lyrebird-built.tmp"
/* The same text in memory, so that the menu after a game is the player's from
 * its first frame. */
#define LB_CACHE "/run/bird/lyrebird"
#define LB_CACHE_TEMP "/run/bird/lyrebird.tmp"
/* What Photos leaves when a picture is kept (docs/START_PICTURE.md). */
#define LB_PHOTO "/storage/bird-data/Bird/state/start-picture-new.rgb"

enum { LB_DECK, LB_WALL, LB_POSTER, LB_LAYOUTS };
enum { LB_DUSK, LB_TIDE, LB_PLUME, LB_GRID, LB_DOTS, LB_PLAIN, LB_BUILT_IN,
       LB_MY_PHOTO = LB_BUILT_IN, LB_COVER, LB_PICTURES };
enum { LB_NIGHT, LB_PAPER };
enum { LB_SET_LAYOUT, LB_SET_COLOUR, LB_SET_PICTURE, LB_SET_SHADE, LB_SETTINGS };
#define LB_COLOURS 8U

static const char *const lb_layout_name[LB_LAYOUTS] = {"Deck", "Wall", "Poster"};
static const char *const lb_picture_name[LB_PICTURES] = {
    "Dusk", "Tide", "Plume", "Grid", "Dots", "Plain", "My photo", "Cover art"};
static const char *const lb_colour_name[LB_COLOURS] = {
    "Coral", "Tangerine", "Lemon", "Mint", "Aqua", "Sky", "Violet", "Pink"};
static const u32 lb_colour[LB_COLOURS] = {0xff6f6fU, 0xff9d45U, 0xf4d35eU, 0x52dca6U,
                                          0x43cfe6U, 0x6ea3ffU, 0xa98cffU, 0xff79c2U};

/* What the player chose. cover is the path of the game whose art is behind. */
static struct {
    u8 layout, colour, picture, shade;
    char cover[CATALOG_PATH_MAX_BYTES + 1U];
} lb = {LB_DECK, 6U, LB_DUSK, LB_NIGHT, {0}};

struct lb_box { int x0, y0, x1, y1; };
static const struct lb_box lb_full = {0, 0, LW, LH};
/* One row's glide, for the cost count. */
static const struct lb_box lb_step_box __attribute__((unused)) = {24, 56, 320, 132};

static u32 lb_back[LW * LH] __attribute__((aligned(4096)));  /* the picture */
static u32 lb_frame[LW * LH] __attribute__((aligned(4096))); /* what is shown */
static struct lb_box lb_clip;

static int lb_shown, lb_open, lb_row_open; /* the panel and its row */
static int lb_shelf = -1;                  /* the lit favorite; -1: a root */
static int lb_dirty_back = 1;              /* the picture must be drawn anew */
static int lb_from_cache, lb_from_card, lb_apps_ready, lb_has_photo;
/* What the next cold start shows: the defaults, unless the archive says else. */
static u8 lb_built[LB_SETTINGS] = {LB_DECK, 6U, LB_DUSK, LB_NIGHT};
static int lb_built_kept;
static u8 lb_kept;                         /* the card's file (kept.h) */
static u64 lb_check_ms, lb_hold_end_ms;
static struct lb_box lb_hl, lb_hl_from, lb_hl_to;
static u64 lb_started, lb_next_ms;
static int lb_moving;
static struct { u32 view, page, place, pins; } lb_was;

/* Art read for the shelf, cut to a tile; and the lit game's picture. */
static struct {
    u32 item;
    int has;
    u32 pixels[LB_TILE_W * LB_TILE_H];
} lb_tile[LB_SHELF];
static u8 lb_art[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / 2U];
static u32 lb_art_pixels[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
static u32 lb_art_item = ITEM_NONE, lb_art_w, lb_art_h;

static struct {
    u32 item[LB_SHELF];
    u16 row[LB_SHELF];
    u8 recent[LB_SHELF];
    u32 count;
} lb_pins;

/* Defined further down the launcher. */
static void open_recent(void);
static void open_place(u32 item);
static int write_app_request(const char *address);
static int save_ui_resume(void);

/* ---- pixels ---- */

static inline u32 lb_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

static u32 lb_accent(void) { return lb_colour[lb.colour]; }
static u32 lb_paper(void) { return lb.shade == LB_PAPER ? 0xf4efe6U : 0x101018U; }
static u32 lb_ink(void) { return lb.shade == LB_PAPER ? 0x1b1a22U : 0xf6f3ecU; }
static u32 lb_faint(void) { return lb_mix(lb_ink(), lb_paper(), 96U); }
/* The accent where it is read: darker on the light page. */
static u32 lb_mark(void) {
    return lb.shade == LB_PAPER ? lb_mix(lb_accent(), 0x000000U, 110U) : lb_accent();
}

static void lb_fill(int x, int y, int w, int h, u32 tone, u32 share) {
    int left = x < lb_clip.x0 ? lb_clip.x0 : x, top = y < lb_clip.y0 ? lb_clip.y0 : y;
    int right = x + w > lb_clip.x1 ? lb_clip.x1 : x + w;
    int bottom = y + h > lb_clip.y1 ? lb_clip.y1 : y + h;
    for (int row = top; row < bottom; row++) {
        u32 *out = lb_frame + row * LW;
        if (share >= 256U)
            for (int column = left; column < right; column++) out[column] = tone;
        else
            for (int column = left; column < right; column++)
                out[column] = lb_mix(out[column], tone, share);
    }
}

/* A box with round corners. */
static void lb_round(int x, int y, int w, int h, int r, u32 tone, u32 share) {
    for (int row = 0; row < r; row++) {
        int dy = r - row, dx = 0;
        while (dx * dx + dy * dy <= r * r) dx++;
        int cut = r - dx + 1;
        if (cut < 0) cut = 0;
        lb_fill(x + cut, y + row, w - 2 * cut, 1, tone, share);
        lb_fill(x + cut, y + h - 1 - row, w - 2 * cut, 1, tone, share);
    }
    lb_fill(x, y + r, w, h - 2 * r, tone, share);
}

/* ---- words and icons ---- */

struct lb_font {
    const struct xmb_glyph *glyphs;
    const u8 *bits;
    int ascent;
};
static const struct lb_font lb_huge = {lb_huge_glyphs, lb_huge_bits, LB_HUGE_ASCENT};
static const struct lb_font lb_big = {xmb_big_glyphs, xmb_big_bits, XMB_BIG_ASCENT};
static const struct lb_font lb_mid = {xmb_mid_glyphs, xmb_mid_bits, XMB_MID_ASCENT};
static const struct lb_font lb_small = {xmb_small_glyphs, xmb_small_bits, XMB_SMALL_ASCENT};

static const struct xmb_glyph *lb_glyph(const struct lb_font *font, char c) {
    u32 code = (u8)c;
    return &font->glyphs[code >= 32U && code < 127U ? code - 32U : (u32)('?' - 32)];
}

/* A language's own letters, which only the menu's font knows. */
static int lb_coded(const char *text) {
    if (look_marked(text)) return 1;
    for (; *text; text++)
        if (language_byte(*text) || (u8)*text >= 0x7fU) return 1;
    return 0;
}

static int lb_width(const struct lb_font *font, const char *text) {
    int width = 0;
    if (lb_coded(text)) return (int)string_length(text) * 12;
    while (*text) width += lb_glyph(font, *text++)->advance;
    return width;
}

/* Words with their middle at y, cut with dots at limit. Returns where they end. */
static int lb_text(const struct lb_font *font, int x, int y, const char *text,
                   u32 tone, u32 alpha, int limit) {
    int top = y - font->ascent * (font == &lb_huge ? 68 : 55) / 100 - 2, end = x + limit, cut;
    if (lb_coded(text)) {
        if (x >= lb_clip.x0 && x < lb_clip.x1 && y >= lb_clip.y0 && y < lb_clip.y1)
            draw_text_limited(x, y - 7, text, 2, lb_mix(lb_paper(), tone, alpha), (u32)(limit / 12));
        return x + lb_width(font, text);
    }
    cut = lb_width(font, text) > limit;
    if (cut) end -= 3 * lb_glyph(font, '.')->advance;
    while (*text) {
        const struct xmb_glyph *g = lb_glyph(font, *text++);
        const u8 *mask = font->bits + g->at;
        if (x + g->advance > end) break;
        if (x + g->left + g->width > lb_clip.x0 && x + g->left < lb_clip.x1)
            for (int row = 0; row < g->height; row++) {
                int at = top + g->top + row;
                if (at < lb_clip.y0 || at >= lb_clip.y1) continue;
                for (int column = 0; column < g->width; column++) {
                    u32 a = mask[row * g->width + column];
                    int px = x + g->left + column;
                    if (a && px >= lb_clip.x0 && px < lb_clip.x1)
                        lb_frame[at * LW + px] = lb_mix(lb_frame[at * LW + px], tone, a * alpha >> 8);
                }
            }
        x += g->advance;
    }
    if (cut) x = lb_text(font, x, y, "...", tone, alpha, limit);
    return x;
}

static void lb_centred(const struct lb_font *font, int x, int y, const char *text,
                       u32 tone, u32 alpha, int limit) {
    int width = lb_width(font, text);
    if (width > limit) width = limit;
    (void)lb_text(font, x - width / 2, y, text, tone, alpha, limit);
}

/* The menu's words are capitals; here they are written small. */
static const char *lb_low(const char *label, char *out, u32 size) {
    u32 length = 0U;
    if (lb_coded(label)) return label;
    for (; label[length] && length + 1U < size; length++) {
        char c = label[length];
        out[length] = c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
    }
    out[length] = 0;
    return out;
}

/* A node's name is a word of ours, a game's or a file's is its own. */
static const char *lb_name(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return lb_low(name, out, size);
    return name;
}

static void lb_icon(int cx, int cy, u32 icon, int size, u32 tone, u32 alpha) {
    const u8 *mask = size == 64 ? xmb_icons + icon * 4096U : xmb_icons_half + icon * 1024U;
    int left = cx - size / 2, top = cy - size / 2;
    for (int y = 0; y < size; y++) {
        if (top + y < lb_clip.y0 || top + y >= lb_clip.y1) continue;
        for (int x = 0; x < size; x++) {
            u32 a = mask[y * size + x];
            if (a && left + x >= lb_clip.x0 && left + x < lb_clip.x1) {
                u32 *out = &lb_frame[(top + y) * LW + left + x];
                *out = lb_mix(*out, tone, a * alpha >> 8);
            }
        }
    }
}

static u32 lb_root_icon(u32 node) {
    static const struct { const char *key; u8 icon; } table[] = {
        {"menu-play", XI_PLAY},       {"menu-listen", XI_LISTEN},
        {"menu-read", XI_READ},       {"menu-watch", XI_WATCH},
        {"menu-create", XI_CREATE},   {"menu-tools", XI_TOOLS},
        {"menu-recent", XI_CLOCK},    {"menu-manage", XI_SLIDERS},
        {"menu-quit", XI_POWER},      {"menu-favorites", XI_STAR},
        {"menu-collections", XI_STACK}};
    const char *key = menu_node[node].key;
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].key)) return table[i].icon;
    return XI_APP;
}

/* What an item is, for its sleeve. */
static u32 lb_item_icon(u32 item) {
    if (item >= ITEM_COLLECTION) return XI_STACK;
    if (item >= ITEM_CATEGORY) return XI_FOLDER;
    if (item >= ITEM_SYSTEM) return XI_GAME;
    if (item >= ITEM_NODE) return lb_root_icon(item & ITEM_INDEX);
    if (item >= ITEM_MEDIA) return XI_SONG;
    return XI_GAME;
}

/* ---- the picture behind ---- */

/* A whole circle in 64 steps, -127..127, from a quarter's table. */
static int lb_sine(int step) {
    static const signed char quarter[17] = {0, 12, 25, 37, 49, 60, 71, 81, 90,
                                            98, 106, 112, 117, 122, 125, 126, 127};
    step &= 63;
    if (step < 17) return quarter[step];
    if (step < 33) return quarter[32 - step];
    return -lb_sine(step - 32);
}

static void lb_dot(int x, int y, u32 tone, u32 share) {
    if (x >= 0 && x < LW && y >= 0 && y < LH)
        lb_back[y * LW + x] = lb_mix(lb_back[y * LW + x], tone, share);
}

/* The dusk layers depend only on row colour and two hill silhouettes.
 * Compose each pixel once, in the original sun/far/near order. */
static __attribute__((noinline)) void lb_dusk(u32 page, u32 accent, u32 second, int paper) {
    short far[LW], near[LW];
    int first_hill = LH, last_hill = 0;
    for (int x = 0; x < LW; x++) {
        far[x] = (short)(330 + lb_sine(x / 9) * 34 / 127 + lb_sine(x / 4 + 9) * 9 / 127);
        near[x] = (short)(388 + lb_sine(x / 7 + 30) * 40 / 127 + lb_sine(x / 3) * 6 / 127);
        if (far[x] < first_hill) first_hill = far[x];
        if (near[x] < first_hill) first_hill = near[x];
        if (far[x] > last_hill) last_hill = far[x];
        if (near[x] > last_hill) last_hill = near[x];
    }
    u32 top = lb_mix(page, accent, paper ? 18U : 24U);
    u32 low = lb_mix(page, second, paper ? 46U : 54U);
    u32 far_tone = lb_mix(page, accent, 70U), near_tone = lb_mix(page, second, 34U);
    int extent = 0;
    for (int y = 0; y < LH; y++) {
        u32 base = lb_mix(top, low, (u32)y * 256U / LH);
        int dy = y - 230, left = 0, right = 0;
        u32 sun = base;
        if (dy * dy < 130 * 130 && !(dy > 10 && (y / 9) % 3 == 0)) {
            while (extent * extent + dy * dy >= 130 * 130) extent--;
            while ((extent + 1) * (extent + 1) + dy * dy < 130 * 130) extent++;
            left = 520 - extent; right = 520 + extent + 1;
            sun = lb_mix(base, lb_mix(accent, second, (u32)(dy + 130)), paper ? 110U : 150U);
        }
        u32 *out = lb_back + y * LW;
        for (int segment = 0; segment < 3; segment++) {
            int from = segment == 0 ? 0 : segment == 1 ? left : right;
            int to = segment == 0 ? left : segment == 1 ? right : LW;
            u32 tone = segment == 1 ? sun : base;
            if (from >= to) continue;
            u32 tones[4];
            tones[0] = tone;
            tones[1] = lb_mix(tone, far_tone, 190U);
            tones[2] = lb_mix(tone, near_tone, 230U);
            tones[3] = lb_mix(tones[1], near_tone, 230U);
            if (y < first_hill || y >= last_hill) {
                tone = tones[y < first_hill ? 0 : 3];
                for (int x = from; x < to; x++) out[x] = tone;
            } else {
                for (int x = from; x < to; x++)
                    out[x] = tones[(y >= far[x]) | ((y >= near[x]) << 1)];
            }
        }
    }
}

/* The built-in pictures: each made from the accent and the page. */
static void lb_built_in(u32 which) {
    u32 page = lb_paper(), accent = lb_accent();
    u32 second = lb_colour[(lb.colour + 3U) % LB_COLOURS];
    int paper = lb.shade == LB_PAPER;
    if (which == LB_DUSK) { lb_dusk(page, accent, second, paper); return; }
    for (int y = 0; y < LH; y++) {
        u32 top = lb_mix(page, accent, paper ? 18U : 24U);
        u32 low = lb_mix(page, second, paper ? 46U : 54U);
        u32 tone = lb_mix(top, low, (u32)y * 256U / LH);
        if (which == LB_PLAIN) tone = page;
        for (int x = 0; x < LW; x++) lb_back[y * LW + x] = tone;
    }
    if (which == LB_TIDE) {
        for (int band = 0; band < 7; band++) {
            u32 tone = lb_mix(accent, second, (u32)band * 40U);
            for (int x = 0; x < LW; x++) {
                int y0 = 150 + band * 46 + lb_sine(x / 8 + band * 11) * (12 + band * 3) / 127;
                for (int y = y0; y < LH; y++) lb_dot(x, y, tone, paper ? 22U : 26U);
                for (int y = 0; y < 3; y++) lb_dot(x, y0 + y, tone, 150U);
            }
        }
    } else if (which == LB_PLUME) {
        /* A lyrebird's tail: long curved feathers from one foot. */
        for (int feather = 0; feather < 13; feather++) {
            u32 tone = feather == 0 || feather == 12 ? accent
                       : lb_mix(accent, second, (u32)feather * 20U);
            int lean = (feather - 6) * 56;
            for (int t = 0; t < 512; t++) {
                int y = 500 - t * 420 / 512;
                int x = 500 + lean * t / 512 * t / 512 +
                        lb_sine(t / 14 + feather * 5) * (t / 24) / 127;
                int wide = feather == 0 || feather == 12 ? 4 : 1;
                for (int k = -wide; k <= wide; k++) lb_dot(x + k, y, tone, paper ? 150U : 130U);
                if (t % 14 == 0 && t > 90)
                    for (int k = 0; k < t / 16; k++) {
                        lb_dot(x - k, y + k * 2 / 3, tone, 60U);
                        lb_dot(x + k, y + k * 2 / 3, tone, 60U);
                    }
            }
        }
    } else if (which == LB_GRID) {
        for (int y = 270; y < LH; y++) lb_dot(0, y, accent, 0U);
        for (int x = 0; x < LW; x++)
            for (int k = 0; k < 2; k++) lb_dot(x, 270 + k, accent, 180U);
        for (int n = 1, y = 270; y < LH; n++, y += n * 4)
            for (int x = 0; x < LW; x++) lb_dot(x, y, accent, 110U);
        for (int line = -9; line <= 9; line++)
            for (int y = 270; y < LH; y++) {
                int x = LW / 2 + line * 30 + line * (y - 270) * 2 / 3;
                lb_dot(x, y, accent, 110U);
                lb_dot(x + 1, y, accent, 60U);
            }
        for (int y = 0; y < 90; y++)
            for (int x = 0; x < LW; x += 1)
                if (((x * 37 + y * 91) % 1601) == 0) lb_dot(x, y * 3, lb_ink(), 150U);
    } else if (which == LB_DOTS) {
        for (int cy = 10; cy < LH; cy += 20)
            for (int cx = 10 + (cy / 20 % 2) * 10; cx < LW; cx += 20) {
                int r = 1 + (cx + cy) * 8 / (LW + LH);
                for (int y = -r; y <= r; y++)
                    for (int x = -r; x <= r; x++)
                        if (x * x + y * y <= r * r)
                            lb_dot(cx + x, cy + y, lb_mix(accent, second, (u32)cx * 256U / LW),
                                   paper ? 110U : 90U);
            }
    }
}

/* The player's photo, as Photos kept it: 720x480 of R, G and B. 0: not there. */
static __attribute__((noinline, minsize)) int lb_photo(void) {
    static u8 line[LW * 3];
    long fd = fixed_open(LB_PHOTO, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return 0;
    for (u32 y = 0U; y < LH; y++) {
        if (read_exact((int)fd, line, sizeof(line), (u64)y * sizeof(line)) < 0) {
            sys_close((int)fd);
            return 0;
        }
        for (u32 x = 0U; x < LW; x++)
            lb_back[y * LW + x] = (u32)line[x * 3U] << 16 | (u32)line[x * 3U + 1U] << 8 |
                                  line[x * 3U + 2U];
    }
    sys_close((int)fd);
    return 1;
}

/* A game's art over the whole screen, cut to fill it. */
static __attribute__((noinline, minsize)) int lb_cover(u32 item) {
    u32 w, h;
    if (item == ITEM_NONE || !look_read_picture(item, 0, lb_art, &w, &h) || !w || !h) return 0;
    lb_art_item = ITEM_NONE; /* the list's picture was here */
    art_draw(lb_art_pixels, w, lb_art, w, h);
    u32 by_width = w * LH <= h * LW; /* the narrower side fills */
    for (u32 y = 0U; y < LH; y++)
        for (u32 x = 0U; x < LW; x++) {
            u32 sx = by_width ? x * w / LW : (x + (w * LH / h - LW) / 2U) * h / LH;
            u32 sy = by_width ? (y + (h * LW / w - LH) / 2U) * w / LW : y * h / LH;
            lb_back[y * LW + x] = lb_art_pixels[(sy < h ? sy : h - 1U) * w + (sx < w ? sx : w - 1U)];
        }
    return 1;
}

static u32 lb_cover_item(void) {
    u32 length = (u32)string_length(lb.cover);
    return length ? find_item(lb.cover, length) : ITEM_NONE;
}

static __attribute__((noinline, minsize)) void lb_draw_back(void) {
    int own = 0;
    if (lb.picture == LB_MY_PHOTO) own = lb_apps_ready && lb_photo();
    else if (lb.picture == LB_COVER) own = lb_apps_ready && lb_cover(lb_cover_item());
    if (!own) lb_built_in(lb.picture < LB_BUILT_IN ? lb.picture : LB_DUSK);
    else /* a little of the page over it, so that words stay readable */
        for (u32 i = 0U; i < LW * LH; i++)
            lb_back[i] = lb_mix(lb_back[i], lb_paper(), lb.shade == LB_PAPER ? 100U : 70U);
    lb_dirty_back = 0;
}

/* ---- what is kept ---- */

/* kept: what it says about the file (kept.h). */
static __attribute__((noinline, minsize)) int lb_read(const char *path, u8 *kept) {
    char text[64U + CATALOG_PATH_MAX_BYTES];
    long count = read_small_file(path, text, sizeof(text) - 1U);
    u32 at = 0U;
    *kept = kept_after(count, 0);
    if (count < 8) return 0;
    text[count] = 0;
    /* "lyrebird 1", then four digits, then the cover's path. */
    if (!string_starts_with(text, "lyrebird 1\n")) return 0;
    at = 11U;
    if (text[at] < '0' || text[at] >= '0' + LB_LAYOUTS || text[at + 1U] < '0' ||
        text[at + 1U] >= (char)('0' + LB_COLOURS) || text[at + 2U] < '0' ||
        text[at + 2U] >= '0' + LB_PICTURES || text[at + 3U] < '0' || text[at + 3U] > '1' ||
        text[at + 4U] != '\n')
        return 0;
    lb.layout = (u8)(text[at] - '0');
    lb.colour = (u8)(text[at + 1U] - '0');
    lb.picture = (u8)(text[at + 2U] - '0');
    lb.shade = (u8)(text[at + 3U] - '0');
    u32 length = 0U;
    for (at += 5U; text[at] && text[at] != '\n' && length < CATALOG_PATH_MAX_BYTES; at++)
        lb.cover[length++] = text[at];
    lb.cover[length] = 0;
    *kept = kept_after(count, text[at] == '\n' && (long)at + 1 == count);
    lb_dirty_back = 1;
    return 1;
}

static __attribute__((noinline, minsize)) void lb_write(const char *temp, const char *path, u8 *kept) {
    char text[64U + CATALOG_PATH_MAX_BYTES];
    u32 length = append_text(text, 0U, "lyrebird 1\n");
    text[length++] = (char)('0' + lb.layout);
    text[length++] = (char)('0' + lb.colour);
    text[length++] = (char)('0' + lb.picture);
    text[length++] = (char)('0' + lb.shade);
    text[length++] = '\n';
    length = append_text(text, length, lb.cover);
    text[length++] = '\n';
    text[length] = 0;
    if (kept_store(temp, path, text, length, kept)) log_text("lyrebird_save result=failed\n");
}

static void lb_cache(void) {
    u8 kept = KEPT_FINE; /* the copy in memory is ours to replace */
    lb_write(LB_CACHE_TEMP, LB_CACHE, &kept);
}

/* The digits in a file over `value`; one that is no choice leaves its default.
 * 0: there is no such file. */
static __attribute__((noinline, minsize)) int lb_digits(const char *path, u8 *value) {
    static const u8 limit[LB_SETTINGS] = {LB_LAYOUTS, LB_COLOURS, LB_PICTURES, 2U};
    char text[10];
    long count = read_small_file(path, text, sizeof(text) - 1U);
    for (u32 i = 0U; i < LB_SETTINGS && (long)i < count; i++)
        if (text[i] >= '0' && text[i] < (char)('0' + limit[i])) value[i] = (u8)(text[i] - '0');
    return count >= 0;
}

static __attribute__((noinline, minsize)) void lb_digits_text(const u8 *value, char *text) {
    for (u32 i = 0U; i < LB_SETTINGS; i++) text[i] = (char)('0' + value[i]);
    text[LB_SETTINGS] = '\n';
    text[LB_SETTINGS + 1U] = 0;
}

/* Before the card is there: the choices from the copy in memory, and on a cold
 * start from the start archive. The archive's digits are remembered too: only
 * the start's own program can read them, so it leaves them in memory. */
static __attribute__((noinline, minsize)) void lb_read_early(void) {
    u8 kept;
    lb_from_cache = lb_read(LB_CACHE, &kept) ? 1 : -1;
    lb_built_kept = lb_digits(LB_BUILT_KEPT, lb_built);
    if (!lb_built_kept) (void)lb_digits(LB_CHOICE_BUILT, lb_built);
    if (lb_from_cache > 0) return;
    lb.layout = lb_built[0], lb.colour = lb_built[1], lb.picture = lb_built[2], lb.shade = lb_built[3];
}

static __attribute__((noinline, minsize)) void lb_keep_built(void) {
    char text[LB_SETTINGS + 2U];
    lb_digits_text(lb_built, text);
    lb_built_kept = !store_setting(LB_BUILT_KEPT_TEMP, LB_BUILT_KEPT, text);
}

/* The panel's last row is there only while the start would show something else. */
static int lb_start_differs(void) {
    return lb_apps_ready && (lb.layout != lb_built[0] || lb.colour != lb_built[1] ||
                             lb.picture != lb_built[2] || lb.shade != lb_built[3]);
}

static u32 lb_panel_rows(void) { return LB_SETTINGS + (lb_start_differs() ? 1U : 0U); }

static void lb_find_photo(void) {
    long fd = fixed_open(LB_PHOTO, O_RDONLY | O_CLOEXEC);
    lb_has_photo = fd >= 0;
    if (fd >= 0) sys_close((int)fd);
    lb_from_card = 2;
}

/* Once the card is there the player is known, and their choices are read at
 * once: one short file, so that the default look shows as briefly as it can.
 * The pictures wait until applications are ready (docs/FRONTENDS.md). */
static void lb_load(void) {
    if (!lb_from_cache) lb_read_early();
    if (!lock_known) return; /* nor, a moment longer, is the player */
    if (lb_from_card) {
        if (lb_apps_ready && lb_from_card == 1) lb_find_photo();
        return;
    }
    lb_from_card = 1;
    if (!lb_built_kept) lb_keep_built();
    if (lb_read(person_path(LB_STATE), &lb_kept)) {
        lb_cache();
    } else { /* someone else's look may be in memory: this player has none yet */
        lb.layout = LB_DECK, lb.colour = 6U, lb.picture = LB_DUSK, lb.shade = LB_NIGHT;
        lb.cover[0] = 0;
        lb_dirty_back = 1;
        fixed_unlink(LB_CACHE);
    }
    if (lb_apps_ready) lb_find_photo();
}

/* 1 once: applications have just become ready (or the wait is over). */
static int lb_ready_now(u64 now) {
    long fd;
    if (lb_apps_ready || !storage_ready || now < lb_check_ms) return 0;
    lb_check_ms = now + LB_CHECK_MS;
    if (!lb_hold_end_ms) lb_hold_end_ms = now + LB_WAIT_MS;
    fd = fixed_open(LB_APPS_READY, O_RDONLY);
    if (fd >= 0) sys_close((int)fd);
    else if (now < lb_hold_end_ms) return 0;
    lb_apps_ready = 1;
    lb_dirty_back |= lb.picture >= LB_BUILT_IN;
    return 1;
}

/* ---- the shelf ---- */

static void lb_pin(u32 item, u32 row, int recent) {
    if (lb_pins.count >= LB_SHELF || item == ITEM_NONE || !item_exists(item) || item_is_locked(item))
        return;
    for (u32 i = 0U; i < lb_pins.count; i++)
        if (lb_pins.item[i] == item) return;
    lb_pins.item[lb_pins.count] = item;
    lb_pins.row[lb_pins.count] = (u16)row;
    lb_pins.recent[lb_pins.count] = (u8)recent;
    lb_pins.count++;
}

/* Changes when the lists the shelf is made of do: they are read behind the menu,
 * with nothing to redraw for in the plain one. */
static u32 lb_pins_tag(void) {
    return (u32)favorites_loaded << 16 ^ (u32)recent_loaded << 17 ^ favorite_rows() << 8 ^
           recent_shown();
}

/* Favorites first; what was opened lately fills what is left. */
static void lb_find_pins(void) {
    lb_pins.count = 0U;
    for (u32 row = 0U; row < favorite_rows() && lb_pins.count < LB_SHELF; row++)
        lb_pin(favorite_item(row), row, 0);
    if (menu_lock != MENU_LOCK_KIDS)
        for (u32 row = 0U; row < recent_shown() && lb_pins.count < LB_SHELF; row++)
            lb_pin(recent_items[row], row, 1);
    if (lb_shelf >= (int)lb_pins.count) lb_shelf = (int)lb_pins.count - 1;
}

/* A shelf tile's art, read once for each item. */
static int lb_tile_art(u32 slot) {
    u32 item = lb_pins.item[slot], w, h;
    if (lb_tile[slot].item == item + 1U) return lb_tile[slot].has;
    if (!lb_apps_ready) return 0;
    lb_tile[slot].item = item + 1U;
    lb_tile[slot].has = 0;
    if (item >= ITEM_MEDIA || !look_read_picture(item, 0, lb_art, &w, &h) || !w || !h) return 0;
    lb_art_item = ITEM_NONE;
    art_draw(lb_art_pixels, w, lb_art, w, h);
    u32 by_width = w * LB_TILE_H <= h * LB_TILE_W;
    for (u32 y = 0U; y < LB_TILE_H; y++)
        for (u32 x = 0U; x < LB_TILE_W; x++) {
            u32 sx = by_width ? x * w / LB_TILE_W
                              : (x + (w * LB_TILE_H / h - LB_TILE_W) / 2U) * h / LB_TILE_H;
            u32 sy = by_width ? (y + (h * LB_TILE_W / w - LB_TILE_H) / 2U) * w / LB_TILE_W
                              : y * h / LB_TILE_H;
            lb_tile[slot].pixels[y * LB_TILE_W + x] =
                lb_art_pixels[(sy < h ? sy : h - 1U) * w + (sx < w ? sx : w - 1U)];
        }
    return lb_tile[slot].has = 1;
}

/* A sleeve for what has no artwork: a colour from its name, its first letter
 * large and what kind of thing it is. */
static void lb_sleeve(int x, int y, int w, int h, u32 item, const char *name) {
    u32 hash = 2166136261U;
    for (const char *at = name; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    hash ^= hash >> 15;
    hash *= 2246822519U;
    hash ^= hash >> 13;
    u32 one = lb_colour[hash % LB_COLOURS], two = lb_colour[(hash >> 8) % LB_COLOURS];
    u32 pattern = hash >> 16 & 3U;
    for (int row = 0; row < h; row++) {
        int py = y + row;
        if (py < lb_clip.y0 || py >= lb_clip.y1) continue;
        u32 base = lb_mix(lb_mix(one, 0x101018U, 120U), lb_mix(two, 0x101018U, 190U),
                          (u32)row * 256U / (u32)h);
        for (int column = 0; column < w; column++) {
            int px = x + column;
            if (px < lb_clip.x0 || px >= lb_clip.x1) continue;
            int u = column - w * 3 / 4, v = row - h / 4;
            int lit = pattern == 0U ? ((column + row) / 14 & 1) != 0 && column + row > (w + h) / 2
                      : pattern == 1U ? (u * u + v * v) / 260 % 2 == 0 && u * u + v * v < h * h / 2
                      : pattern == 2U ? row % 16 < 3 && row > h / 2
                                      : (column % 18 - 9) * (column % 18 - 9) +
                                                (row % 18 - 9) * (row % 18 - 9) < 8 && column > w / 2;
            lb_frame[py * LW + px] = lit ? lb_mix(base, one, 90U) : base;
        }
    }
    char letter[2] = {name[0], 0};
    if (lb_coded(letter)) lb_icon(x + 40, y + h / 2 - 8, lb_item_icon(item), 64, 0xffffffU, 220U);
    else (void)lb_text(&lb_huge, x + 10, y + h / 2 - 4, letter, 0xffffffU, 240U, w - 20);
    lb_icon(x + w - 20, y + 20, lb_item_icon(item), 32, 0xffffffU, 150U);
}

static void lb_blit(int x, int y, const u32 *pixels, int w, int h, int stride) {
    for (int row = 0; row < h; row++) {
        if (y + row < lb_clip.y0 || y + row >= lb_clip.y1) continue;
        for (int column = 0; column < w; column++)
            if (x + column >= lb_clip.x0 && x + column < lb_clip.x1)
                lb_frame[(y + row) * LW + x + column] = pixels[row * stride + column];
    }
}

static struct lb_box lb_tile_box(u32 slot) {
    int x = 24 + (int)slot * (LB_TILE_W + 8);
    return (struct lb_box){x, LB_SHELF_Y, x + LB_TILE_W, LB_SHELF_Y + LB_TILE_H};
}

static void lb_shelf_draw(void) {
    char low[96];
    if (!lb_pins.count) {
        lb_round(24, LB_SHELF_Y, 672, LB_TILE_H, 10, lb_paper(), 150U);
        lb_icon(72, LB_SHELF_Y + 50, XI_STAR, 32, lb_mark(), 256U);
        (void)lb_text(&lb_mid, 108, LB_SHELF_Y + 40, favorites_loaded ? "your favorites live here"
                                                                 : "getting your games",
                      lb_ink(), 256U, 560);
        if (favorites_loaded)
            (void)lb_text(&lb_small, 108, LB_SHELF_Y + 68, "press Y on a game, an album or a film",
                          lb_faint(), 256U, 560);
        return;
    }
    for (u32 i = 0U; i < lb_pins.count; i++) {
        struct lb_box b = lb_tile_box(i);
        u32 item = lb_pins.item[i];
        const char *name = item_name(item);
        if (!name) continue;
        name = lb_name(item, name, low, sizeof(low));
        if (lb_tile_art(i))
            lb_blit(b.x0, b.y0, lb_tile[i].pixels, LB_TILE_W, LB_TILE_H, LB_TILE_W);
        else
            lb_sleeve(b.x0, b.y0, LB_TILE_W, LB_TILE_H, item, name);
        lb_fill(b.x0, b.y1 - 24, LB_TILE_W, 24, 0x08080cU, 180U);
        (void)lb_text(&lb_small, b.x0 + 6, b.y1 - 12, name, 0xffffffU, 256U, LB_TILE_W - 10);
        if (lb_pins.recent[i]) {
            lb_round(b.x0 + 4, b.y0 + 4, 26, 20, 6, 0x08080cU, 190U);
            lb_icon(b.x0 + 17, b.y0 + 14, XI_CLOCK, 32, 0xffffffU, 200U);
        }
    }
}

/* The frame round the lit tile, or the bar beside the lit row. */
static void lb_highlight(const struct lb_box *b, int ring) {
    u32 accent = lb_accent();
    int w = b->x1 - b->x0, h = b->y1 - b->y0;
    if (w <= 0 || h <= 0) return;
    look_chosen(b->y0, b->y1 + (ring ? 30 : 0));
    if (ring) {
        lb_fill(b->x0 - 5, b->y0 - 5, w + 10, 5, accent, 256U);
        lb_fill(b->x0 - 5, b->y1, w + 10, 5, accent, 256U);
        lb_fill(b->x0 - 5, b->y0, 5, h, accent, 256U);
        lb_fill(b->x1, b->y0, 5, h, accent, 256U);
    } else {
        lb_round(b->x0, b->y0, w, h, h > 16 ? 8 : 2, accent, lb.shade == LB_PAPER ? 110U : 100U);
        lb_fill(b->x0, b->y0 + 6, 4, h - 12, lb_mark(), 256U);
    }
}

/* ---- the top screen ---- */

static u32 lb_roots(u8 *row, u32 *muted) { return home_page_rows(row, muted); }

/* Where root i of count stands. */
static struct lb_box lb_root_box(u32 i, u32 count) {
    if (lb.layout == LB_WALL) {
        u32 columns = count > 9U ? 4U : 3U, lines = (count + columns - 1U) / columns;
        int w = (672 - (int)(columns - 1U) * 8) / (int)columns;
        int h = lines ? (270 - (int)(lines - 1U) * 8) / (int)lines : 270;
        int x = 24 + (int)(i % columns) * (w + 8), y = 54 + (int)(i / columns) * (h + 8);
        return (struct lb_box){x, y, x + w, y + h};
    }
    if (lb.layout == LB_POSTER) return (struct lb_box){24, 156, 440, 220};
    int step = count > 9U ? 270 / (int)count : 30;
    int y = 54 + (int)i * step;
    return (struct lb_box){24, y, 280, y + step - 1};
}

static struct lb_box lb_panel_box(void) {
    return (struct lb_box){392, 44, 704, lb_start_differs() ? 378 : 332};
}

static void lb_home(void) {
    u8 row[LB_ROOTS > MENU_ROWS_MAX ? LB_ROOTS : MENU_ROWS_MAX], inner[MENU_ROWS_MAX];
    u32 muted, count = lb_roots(row, &muted), chosen = selection < count ? selection : 0U;
    char title[64];
    if (count > LB_ROOTS) count = LB_ROOTS;
    if (lb.layout == LB_DECK) {
        lb_round(16, 46, 272, 286, 12, lb_paper(), 176U);
        if (lb_shelf < 0) lb_highlight(&lb_hl, 0);
        for (u32 i = 0U; i < count; i++) {
            struct lb_box b = lb_root_box(i, count);
            int y = (b.y0 + b.y1) / 2;
            int lit = i == chosen && lb_shelf < 0;
            u32 alpha = muted >> i & 1U ? 100U : 256U;
            lb_icon(50, y, lb_root_icon(row[i]), 32, lit ? lb_mark() : lb_ink(), alpha);
            (void)lb_text(lit ? &lb_big : &lb_mid, 76, y, lb_low(menu_node[row[i]].label, title, sizeof(title)),
                          lit ? lb_mark() : lb_ink(), alpha, 196);
        }
        /* Beside them, what the chosen one holds, large. */
        if (count && !lb_open) {
            u32 node = row[chosen];
            const char *name = lb_low(menu_node[node].label, title, sizeof(title));
            u32 inside = menu_node[node].kind == MENU_KIND_PAGE ? menu_page_rows(node, inner, &muted) : 0U;
            lb_round(312, 46, 392, 286, 12, lb_paper(), 128U);
            (void)lb_text(&lb_huge, 336, 96, name, lb_mark(), 256U, 352);
            lb_fill(340, 134, 56, 5, lb_accent(), 256U);
            for (u32 i = 0U; i < inside && i < 5U; i++)
                (void)lb_text(&lb_mid, 338, 168 + (int)i * 32,
                              lb_low(menu_node[inner[i]].label, title, sizeof(title)), lb_ink(),
                              i == 4U && inside > 5U ? 110U : 230U, 340);
            if (!inside) lb_icon(510, 232, lb_root_icon(node), 64, lb_mark(), 200U);
        }
    } else if (lb.layout == LB_WALL) {
        for (u32 i = 0U; i < count; i++) {
            struct lb_box b = lb_root_box(i, count);
            int lit = i == chosen && lb_shelf < 0;
            u32 alpha = muted >> i & 1U ? 100U : 256U;
            lb_round(b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0, 14, lb_paper(), 190U);
            if (lit) lb_highlight(&lb_hl, 0);
            lb_icon(b.x0 + 46, (b.y0 + b.y1) / 2, lb_root_icon(row[i]), lit ? 64 : 32,
                    lit ? lb_mark() : lb_ink(), alpha);
            (void)lb_text(lit ? &lb_big : &lb_mid, b.x0 + 86, (b.y0 + b.y1) / 2,
                          lb_low(menu_node[row[i]].label, title, sizeof(title)),
                          lit ? lb_mark() : lb_ink(), alpha, b.x1 - b.x0 - 92);
        }
    } else if (count) {
        /* A poster: one name as large as the page allows, its neighbours above
         * and below it. */
        lb_round(16, 46, 440, 286, 12, lb_paper(), 150U);
        if (lb_shelf < 0) lb_highlight(&lb_hl, 0);
        for (int step = -3; step <= 3; step++) {
            int at = (int)chosen + step;
            if (at < 0 || at >= (int)count) continue;
            u32 alpha = muted >> at & 1U ? 90U : 256U;
            const char *name = lb_low(menu_node[row[at]].label, title, sizeof(title));
            int y = 188 + step * 36 + (step > 0 ? 18 : step < 0 ? -18 : 0);
            if (!step) {
                (void)lb_text(&lb_huge, 44, y, name, lb_shelf < 0 ? lb_mark() : lb_ink(), alpha, 320);
                lb_icon(404, y, lb_root_icon(row[at]), 64, lb_mark(), alpha);
            } else {
                (void)lb_text(step == 1 || step == -1 ? &lb_big : &lb_mid, 44, y, name, lb_ink(),
                              alpha * (step == 1 || step == -1 ? 160U : 90U) >> 8, 360);
            }
        }
    }
    lb_shelf_draw();
    if (lb_shelf >= 0) lb_highlight(&lb_hl, 1);
}

/* ---- the panel ---- */

static const char *lb_setting_value(u32 setting, char *out, u32 size) {
    if (setting == LB_SET_LAYOUT) return lb_layout_name[lb.layout];
    if (setting == LB_SET_COLOUR) return lb_colour_name[lb.colour];
    if (setting == LB_SET_SHADE) return lb.shade == LB_PAPER ? "Paper" : "Night";
    if (lb.picture == LB_COVER) {
        u32 item = lb_cover_item();
        const char *name = item == ITEM_NONE ? 0 : item_name(item);
        if (name) return name;
    }
    (void)out, (void)size;
    return lb_picture_name[lb.picture];
}

static void lb_studio(void) {
    static const char *const label[LB_SETTINGS] = {"Layout", "Color", "Picture", "Page"};
    struct lb_box b = lb_panel_box();
    char out[8];
    lb_round(b.x0 - 3, b.y0 - 3, b.x1 - b.x0 + 6, b.y1 - b.y0 + 6, 16, lb_accent(), 256U);
    lb_round(b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0, 14, lb_paper(), 246U);
    (void)lb_text(&lb_big, b.x0 + 20, b.y0 + 28, "make it yours", lb_mark(), 256U, 280);
    for (u32 i = 0U; i < LB_SETTINGS; i++) {
        int y = b.y0 + 64 + (int)i * 46, lit = (int)i == lb_row_open;
        if (lit) lb_round(b.x0 + 10, y - 2, b.x1 - b.x0 - 20, 44, 8, lb_accent(), 70U);
        (void)lb_text(&lb_small, b.x0 + 20, y + 11, label[i], lb_faint(), 256U, 100);
        if (lit) (void)lb_text(&lb_mid, b.x0 + 20, y + 30, "<", lb_mark(), 256U, 20);
        (void)lb_text(&lb_mid, b.x0 + 40, y + 30, lb_setting_value(i, out, sizeof(out)), lb_ink(),
                      256U, 236);
        if (lit) (void)lb_text(&lb_mid, b.x1 - 30, y + 30, ">", lb_mark(), 256U, 20);
    }
    if (lb_start_differs()) {
        int y = b.y0 + 64 + LB_SETTINGS * 46, lit = lb_row_open == LB_SETTINGS;
        if (lit) lb_round(b.x0 + 10, y - 2, b.x1 - b.x0 - 20, 44, 8, lb_accent(), 70U);
        (void)lb_text(&lb_small, b.x0 + 20, y + 11, lit ? "A to do it" : "Next time it starts",
                      lb_faint(), 256U, 236);
        (void)lb_text(&lb_mid, b.x0 + 40, y + 30, "Show from the start", lb_ink(), 256U, 256);
    }
    /* The colours, as they are. */
    for (u32 i = 0U; i < LB_COLOURS; i++) {
        int x = b.x0 + 20 + (int)i * 34, lit = i == lb.colour;
        lb_round(x, b.y1 - 26 - (lit ? 3 : 0), 28, lit ? 22 : 16, 6, lb_colour[i], 256U);
    }
}

/* ---- lists ---- */

static const char *lb_row_value(u32 item, const char **name) {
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

static const char *lb_place(void) {
    if (view == VIEW_MENU) return menu_node[menu_page].label;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) return catalog_media_category_name(active_media_category);
    if (view == VIEW_COLLECTION) return open_name;
    if (view == VIEW_SEARCH) return menu_node[menu_list_node[MENU_LIST_SEARCH]].label;
    return menu_node[view_node()].label;
}

static void lb_key_dot(int x, int y, int w, int h, u32 tone) { lb_round(x, y, w, h, 0, tone, 256U); }
/* A button and what it does; returns where the next one starts. */
static int lb_hint(int x, const char *button, const char *word) {
    char low[48];
    int wide = lb_width(&lb_small, button) + 12;
    if (wide < 22) wide = 22;
    lb_round(x, 450, wide, 22, 10, bird_key_fill(button, lb_mark()), 256U);
    lb_centred(&lb_small, x + wide / 2, 461, bird_key_mark(button), bird_key_ink(button, lb_paper()), 256U, 60);
    bird_key_over(button, x + wide / 2, 461, 20, bird_key_ink(button, lb_paper()), lb_key_dot);
    return lb_text(&lb_small, x + wide + 6, 461, lb_low(word, low, sizeof(low)), lb_ink(), 256U, 130) + 16;
}

static void lb_hints(int level) {
    const char *action = selected_action();
    int x = 28;
    lb_round(16, 446, 688, 30, 12, lb_paper(), 190U);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = lb_hint(x, "A", menu_word[WORD_REPLACE]);
        (void)lb_hint(x, "B", menu_word[WORD_KEEP]);
        return;
    }
    if (lb_open && lb_row_open == LB_SETTINGS) {
        (void)lb_hint(x, "A", "ask to use these from the start");
        return;
    }
    if (lb_open) {
        x = lb_hint(x, "< >", "change");
        (void)lb_hint(x, "A", "done");
        return;
    }
    if (!level) {
        x = lb_hint(x, "A", lb_shelf >= 0 ? "open" : action ? action : "open");
        if (!menu_lock) x = lb_hint(x, "START", "make it yours");
        if (lb_shelf >= 0) (void)lb_hint(x, "UP", "menu");
        else if (lb.layout != LB_WALL && lb_pins.count) (void)lb_hint(x, "RIGHT", "favorites");
        return;
    }
    if (action) x = lb_hint(x, "A", action);
    x = lb_hint(x, "B", menu_word[WORD_BACK]);
    if (selected_can_be_favorite() && x + 100 <= 620)
        x = lb_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
    if (random_scope() != RANDOM_NONE && x + 100 <= 690)
        (void)lb_hint(x, "X", menu_word[WORD_RANDOM]);
}

/* A launch that waits for the card, or asks to replace one. */
static void lb_waiting(int x, int y, int limit) {
    char low[48];
    int end;
    if (pending_launch.kind == PENDING_LAUNCH_NONE) return;
    end = lb_text(&lb_small, x, y,
                  lb_low(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                     : WORD_QUEUED],
                         low, sizeof(low)),
                  lb_mark(), 256U, 110);
    (void)lb_text(&lb_small, end + 8, y, pending_launch_name(&pending_launch), lb_ink(), 256U,
                  x + limit - end - 8);
}

static void lb_search_keys(void) {
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 300 + (int)search_key_row(key) * 34;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0}, low[24];
        const char *label = !wide ? letter
            : lb_low(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE], low, sizeof(low));
        if (lit) lb_round(x + 4, y - 15, width - 8, 30, 8, lb_accent(), 150U);
        lb_centred(&lb_mid, x + width / 2, y, label, lit ? lb_ink() : lb_faint(), 256U, width);
    }
}

/* The lit game's art, or its sleeve. */
static void lb_side(u32 item) {
    char low[96];
    u32 w, h;
    const char *name;
    if (item == ITEM_NONE || !item_exists(item)) return;
    name = item_name(item);
    if (!name) return;
    name = lb_name(item, name, low, sizeof(low));
    if (item < ITEM_MEDIA && lb_apps_ready && lb_art_item != item) {
        lb_art_item = item;
        lb_art_w = lb_art_h = 0U;
        if (look_read_picture(item, 0, lb_art, &w, &h) && w && h && w <= PICTURE_MAX_WIDTH &&
            h <= PICTURE_MAX_HEIGHT) {
            art_draw(lb_art_pixels, w, lb_art, w, h);
            lb_art_w = w, lb_art_h = h;
        }
    }
    if (item < ITEM_MEDIA && lb_art_item == item && lb_art_w) {
        int x = 552 - (int)lb_art_w / 2, y = 210 - (int)lb_art_h / 2;
        lb_round(x - 8, y - 8, (int)lb_art_w + 16, (int)lb_art_h + 16, 10, lb_paper(), 256U);
        lb_blit(x, y, lb_art_pixels, (int)lb_art_w, (int)lb_art_h, (int)lb_art_w);
    } else {
        lb_sleeve(432, 90, 240, 240, item, name);
    }
    struct look_lines told;
    if (item < ITEM_MEDIA && look_lines(&told, in_small)) {
        int y = item == lb_art_item && lb_art_w ? 210 + (int)lb_art_h / 2 + 30 : 360;
        if (y > 372) y = 372;
        lb_centred(&lb_mid, 552, y, told.who, lb_ink(), 256U, 270);
        lb_centred(&lb_mid, 552, y + 22, told.what, lb_faint(), 256U, 270);
    }
}

/* The rows of a root or of anything in it. */
static void lb_list(void) {
    u32 count = current_count(), chosen = selection, first;
    u32 shown = view == VIEW_SEARCH ? 4U : LB_ROWS;
    char words[96], low[96];
    const char *place = view == VIEW_CHOICES ? item_name(choices.item)
                        : view == VIEW_ADD ? item_name(add_item) : lb_place();
    const char *note;
    int side, width, top = 90;
    if (view == VIEW_CHOICES) count = current_count();
    if (view == VIEW_ADD) count = add_rows();
    if (view == VIEW_SEARCH) {
        u32 length = 0U;
        count = search_count;
        if (chosen == SEARCH_KEYS) chosen = 99999U;
        while (length < search_length) words[length] = search_query[length], length++;
        words[length] = 0;
        place = length ? words : menu_word[WORD_SEARCH_HINT];
        top = 100;
    }
    side = view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
           view == VIEW_COLLECTION || view == VIEW_MEDIA_ENTRIES;
    width = side ? 380 : 672;
    if (view == VIEW_MENU || (view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD &&
                              view != VIEW_GAMES))
        place = lb_low(place, low, sizeof(low));
    lb_round(16, 12, width + 16, 426, 12, lb_paper(), 186U);
    (void)lb_text(lb_width(&lb_huge, place) <= width - 24 ? &lb_huge : &lb_big, 36, 44, place,
                  lb_mark(), 256U, width - 24);
    if (!count && view != VIEW_SEARCH)
        (void)lb_text(&lb_mid, 44, top + 40, menu_word[WORD_LOADING], lb_faint(), 256U, 300);
    first = chosen < count && chosen >= shown ? chosen - shown / 2U : 0U;
    if (first + shown > count) first = count > shown ? count - shown : 0U;
    if (chosen < count) lb_highlight(&lb_hl, 0);
    for (u32 i = first; i < count && i < first + shown; i++) {
        int y = top + 19 + (int)(i - first) * (view == VIEW_SEARCH ? 34 : LB_ROW);
        u32 item = ITEM_NONE, lit = i == chosen, alpha = 256U;
        const char *name, *value;
        char row_low[96], value_low[64];
        if (view == VIEW_CHOICES) {
            name = lb_low(menu_word[i ? WORD_POWER : WORD_EMULATOR], row_low, sizeof(row_low));
            value = i ? choices_power_text() : choices_core_text();
        } else {
            item = item_on_row(i);
            name = item_name(item);
            if (!name) continue;
            value = lb_row_value(item, &name);
            if (!value && view == VIEW_ADD && add_row_is_member(i)) value = "*";
            name = lb_name(item, name, row_low, sizeof(row_low));
        }
        if (view == VIEW_MENU && row_is_muted(i)) alpha = 100U;
        int room = width - 32;
        if (value) {
            const char *shown_value = lb_low(value, value_low, sizeof(value_low));
            int w = lb_width(&lb_mid, shown_value);
            if (w > 180) w = 180;
            (void)lb_text(&lb_mid, 16 + width - 20 - w, y, shown_value, lit ? lb_mark() : lb_faint(), alpha, 180);
            if (lit && (view == VIEW_CHOICES || (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING))) {
                (void)lb_text(&lb_mid, 16 + width - 20 - w - 20, y, "<", lb_mark(), 256U, 20);
                (void)lb_text(&lb_mid, 16 + width - 12, y, ">", lb_mark(), 256U, 20);
            }
            room -= w + 48;
        }
        (void)lb_text(lit ? &lb_big : &lb_mid, 44, y, name, lb_ink(), alpha, room);
    }
    if (view == VIEW_SEARCH) {
        if (search_length && !search_count)
            (void)lb_text(&lb_mid, 44, top + 16, menu_word[WORD_NO_MATCH], lb_faint(), 256U, 500);
        lb_search_keys();
    }
    note = view == VIEW_CHOICES ? choices_note() : view == VIEW_SEARCH ? 0 : selected_note();
    {
        u32 item = view == VIEW_CHOICES || view == VIEW_ADD || chosen >= count ? ITEM_NONE
                                                                              : item_on_row(chosen);
        if (!note && item < ITEM_MEDIA && view != VIEW_GAMES && view != VIEW_SEARCH)
            note = catalog_system_name(catalog_entry_system(item));
        if (side) lb_side(item);
    }
    if (view != VIEW_SEARCH) {
        if (pending_launch.kind != PENDING_LAUNCH_NONE) lb_waiting(36, 418, width - 90);
        else if (note) (void)lb_text(&lb_small, 36, 418, note, lb_faint(), 256U, width - 90);
        if (chosen < count) {
            u32 length = append_number(words, 0U, chosen + 1U);
            words[length++] = '/';
            length = append_number(words, length, count);
            words[length] = 0;
            (void)lb_text(&lb_small, 12 + width - lb_width(&lb_small, words), 418, words, lb_faint(), 256U, 90);
        }
    }
}

BAR_PUT(lyrebird_mark_put, lb_fill(x, y, 1, 1, colour, share))

static void lb_status(void) {
    char text[8];
    u32 length = 0U;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
    }
    text[length] = 0;
    int number = length ? lb_width(&lb_small, text) : 0;
    int marks = bar_marks_wide();
    if (!number && !marks) return;
    int x = 704 - number - (number && marks ? 6 : 0) - marks;
    lb_round(x - 14, 12, 704 - x + 22, 26, 12, lb_paper(), 200U);
    (void)draw_bar_smooth(lyrebird_mark_put, x - 4 + marks, 16, lb_ink(), BAR_REGULAR);
    if (number)
        (void)lb_text(&lb_small, 700 - number, 25, text, charging_state == 1 ? lb_mark() : lb_ink(), 256U, 60);
}

/* ---- the frame ---- */

static void lb_show(struct lb_box box) {
    u32 none = 0U;
    box.x0 &= ~3, box.x1 = (box.x1 + 3) & ~3;
    (void)sys_ioctl(fb_fd, LB_VSYNC, &none);
    BIRD_PROFILE_RECTANGLE(box.x0, box.y0, box.x1 - box.x0, box.y1 - box.y0);
    for (int y = box.y0; y < box.y1; y++) {
        const xrgb_quad *from = (const xrgb_quad *)(const void *)(lb_frame + y * LW + box.x0);
        volatile xrgb_quad *to =
            (volatile xrgb_quad *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE + (u64)(u32)box.x0 * 4U);
        for (int n = (box.x1 - box.x0) / 4; n; n--) *to++ = *from++;
    }
    framebuffer_barrier();
}

static int lb_at_home(void) { return view == VIEW_MENU && !menu_page; }

/* The whole scene, as far as it is inside box. */
static void lb_compose(struct lb_box box) {
    volatile u8 *display = fb;
#ifdef LYREBIRD_WHOLE
    box = lb_full; /* the check of the rectangles: the same film (test-lyrebird.sh) */
#endif
    lb_clip = box;
    if (lb_dirty_back) lb_draw_back();
    for (int y = box.y0; y < box.y1; y++)
        for (int x = box.x0; x < box.x1; x++) lb_frame[y * LW + x] = lb_back[y * LW + x];
    fb = (volatile u8 *)lb_frame;
    if (lb_at_home()) {
        lb_home();
        if (lb_open) lb_studio();
        (void)lb_text(&lb_small, 28, 25, "lyrebird", lb_ink(), 200U, 100);
    } else {
        lb_list();
    }
    lb_status();
    if (lb_at_home()) lb_waiting(130, 25, 460);
    lb_hints(!lb_at_home());
    fb = display;
    lb_show(box);
}

/* ---- movement ---- */

/* Where the highlight belongs now. */
static struct lb_box lb_target(void) {
    struct lb_box none = {0, 0, 0, 0};
    if (lb_at_home()) {
        u8 row[MENU_ROWS_MAX];
        u32 muted, count = lb_roots(row, &muted), chosen = selection < count ? selection : 0U;
        if (count > LB_ROOTS) count = LB_ROOTS;
        if (lb_shelf >= 0) return lb_tile_box((u32)lb_shelf);
        if (!count) return none;
        return lb_root_box(chosen, count);
    }
    u32 count = view == VIEW_CHOICES ? current_count() : view == VIEW_ADD ? add_rows()
                : view == VIEW_SEARCH ? search_count : current_count();
    u32 shown = view == VIEW_SEARCH ? 4U : LB_ROWS, chosen = selection, first;
    if (chosen >= count) return none;
    first = chosen >= shown ? chosen - shown / 2U : 0U;
    if (first + shown > count) first = count > shown ? count - shown : 0U;
    int top = view == VIEW_SEARCH ? 100 : 90;
    int step = view == VIEW_SEARCH ? 34 : LB_ROW;
    int y = top + (int)(chosen - first) * step;
    int side = view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
               view == VIEW_COLLECTION || view == VIEW_MEDIA_ENTRIES;
    return (struct lb_box){28, y + 1, 28 + (side ? 372 : 664), y + step - 1};
}

static void lb_union(struct lb_box *box, const struct lb_box *r) {
    if (r->x1 <= r->x0) return;
    int x0 = r->x0 - 8, y0 = r->y0 - 8, x1 = r->x1 + 8, y1 = r->y1 + 8;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > LW) x1 = LW;
    if (y1 > LH) y1 = LH;
    if (x0 < box->x0) box->x0 = x0;
    if (y0 < box->y0) box->y0 = y0;
    if (x1 > box->x1) box->x1 = x1;
    if (y1 > box->y1) box->y1 = y1;
}

/* Puts the highlight where it is now; returns what that changed. */
static struct lb_box lb_step(u64 now) {
    struct lb_box box = {LW, LH, 0, 0}, r = lb_hl_to;
    u32 done = (u32)(now - lb_started);
    if (!LYREBIRD_MS || done >= LYREBIRD_MS) {
        lb_moving = 0;
    } else {
        int left = 256 - (int)(done * 256U / (LYREBIRD_MS + !LYREBIRD_MS));
        int share = 256 - (int)(((u32)(left * left) >> 8) * (u32)left >> 8); /* eases out */
        r.x0 = lb_hl_from.x0 + (lb_hl_to.x0 - lb_hl_from.x0) * share / 256;
        r.y0 = lb_hl_from.y0 + (lb_hl_to.y0 - lb_hl_from.y0) * share / 256;
        r.x1 = lb_hl_from.x1 + (lb_hl_to.x1 - lb_hl_from.x1) * share / 256;
        r.y1 = lb_hl_from.y1 + (lb_hl_to.y1 - lb_hl_from.y1) * share / 256;
    }
    lb_union(&box, &lb_hl);
    lb_union(&box, &r);
    lb_hl = r;
    return box;
}

/* A whole new frame, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    u64 now = boot_ms();
    struct lb_box to;
    if (!look_screen()) return 0;
    if (storage_ready) {
        (void)lb_ready_now(now);
        lb_load();
    } else if (!lb_from_cache) {
        lb_read_early();
    }
    if (!lb_at_home()) lb_open = 0, lb_shelf = -1;
    lb_find_pins();
    to = lb_target();
    u32 place = view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    int same = lb_shown && view == lb_was.view && menu_page == lb_was.page && place == lb_was.place;
    if (to.x0 != lb_hl_to.x0 || to.y0 != lb_hl_to.y0 || to.x1 != lb_hl_to.x1 || to.y1 != lb_hl_to.y1) {
        lb_hl_from = lb_hl;
        lb_hl_to = to;
        lb_moving = same && LYREBIRD_MS != 0U && lb_hl.x1 > lb_hl.x0 && to.x1 > to.x0 &&
                    look_may_animate() && !saver && !menu_dim_level;
        /* One step already, so the first frame shows the press. */
        lb_started = lb_moving ? now - LB_FRAME_MS : now - LYREBIRD_MS;
    } else if (!same) {
        lb_moving = 0;
        lb_started = now - LYREBIRD_MS;
    }
    if (!same) lb_moving = 0, lb_hl = to;
    (void)lb_step(now);
    lb_was.view = view, lb_was.page = menu_page, lb_was.place = place;
    lb_was.pins = lb_pins_tag();
    lb_compose(lb_full);
    lb_shown = 1;
    lb_next_ms = boot_ms() + LB_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the picture. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd < 0) {
        lb_read_early();
        lb_clip = lb_full;
        lb_draw_back();
        for (u32 i = 0U; i < LW * LH; i++) lb_frame[i] = lb_back[i];
        lb_show(lb_full);
    }
    pending_render_invalid = 0U;
    return 1;
}

/* Nothing waits for a glide to end. */
static void look_input(void) {}

/* ---- buttons ---- */

/* The next or last value of the lit setting. */
static __attribute__((noinline, minsize)) void lb_change(int way) {
    if (lb_row_open == LB_SET_LAYOUT) {
        lb.layout = (u8)((lb.layout + LB_LAYOUTS + (u32)way) % LB_LAYOUTS);
    } else if (lb_row_open == LB_SET_COLOUR) {
        lb.colour = (u8)((lb.colour + LB_COLOURS + (u32)way) % LB_COLOURS);
        lb_dirty_back |= lb.picture < LB_BUILT_IN;
    } else if (lb_row_open == LB_SET_SHADE) {
        lb.shade ^= 1U;
        lb_dirty_back = 1;
    } else {
        /* Built-in pictures, the photo, then the art of each favorite game
         * that has any. */
        u32 rows = favorite_rows(), covers = LB_BUILT_IN + 1U, total = covers + rows;
        u32 at = lb.picture < LB_COVER ? lb.picture : covers;
        if (lb.picture == LB_COVER) {
            u32 item = lb_cover_item();
            for (u32 row = 0U; row < rows; row++)
                if (favorite_item(row) == item) at = covers + row;
        }
        for (u32 tries = 0U; tries < total; tries++) {
            at = (at + total + (u32)way) % total;
            if (at < LB_BUILT_IN) {
                lb.picture = (u8)at;
                break;
            }
            if (at == LB_MY_PHOTO) {
                if (!lb_has_photo) continue;
                lb.picture = LB_MY_PHOTO;
                break;
            }
            if (at < covers) continue;
            u32 item = favorite_item(at - covers), w, h;
            if (item >= ITEM_MEDIA || !lb_apps_ready || !look_read_picture(item, 1, lb_art, &w, &h))
                continue;
            lb_art_item = ITEM_NONE;
            u32 length = item_line(item, lb.cover);
            if (!length) continue;
            lb.cover[length] = 0;
            lb.picture = LB_COVER;
            break;
        }
        lb_dirty_back = 1;
    }
}

/* The panel closes; then the choices are written, after the screen shows it. */
static __attribute__((noinline, minsize)) void lb_close(void) {
    lb_open = 0;
    (void)look_frame();
    lb_write(person_path(LB_STATE_TEMP), person_path(LB_STATE), &lb_kept);
    lb_cache();
    const u8 now[LB_SETTINGS] = {lb.layout, lb.colour, lb.picture, lb.shade};
    char choice[LB_SETTINGS + 2U];
    lb_digits_text(now, choice);
    if (store_setting(LB_CHOICE_TEMP, LB_CHOICE, choice)) log_text("lyrebird_save result=failed\n");
    if (!lb_from_card) lb_from_card = 1;
}

/* Leaves for the theme updater's question, as the theme's own row would: it
 * asks before it writes to the boot drive. 0: the request could not be left. */
static __attribute__((noinline, minsize)) int lb_show_from_start(void) {
    lb_close();
    if (write_app_request("lyrebird") < 0 || save_ui_resume() != 0) return 0;
    /* Asked once: the row is back when the choices differ from these. */
    lb_built[0] = lb.layout, lb_built[1] = lb.colour, lb_built[2] = lb.picture, lb_built[3] = lb.shade;
    lb_keep_built();
    selected_status = "OPENING";
    return 1;
}

/* A step among the roots, in the direction pressed. 1: it moved. */
static int lb_walk(u32 code) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = lb_roots(row, &muted), next;
    if (count > LB_ROOTS) count = LB_ROOTS;
    if (!count || selection >= count) return 0;
    next = selection;
    if (lb.layout == LB_WALL) {
        u32 columns = count > 9U ? 4U : 3U;
        if (code == BTN_DPAD_LEFT) next = selection ? selection - 1U : count - 1U;
        else if (code == BTN_DPAD_RIGHT) next = (selection + 1U) % count;
        else if (code == BTN_DPAD_UP) next = selection >= columns ? selection - columns : selection;
        else if (selection + columns < count) next = selection + columns;
        else if (lb_pins.count) {
            /* Down past the last line: the shelf. */
            u32 slot = (selection % columns) * LB_SHELF / columns;
            lb_shelf = (int)(slot < lb_pins.count ? slot : lb_pins.count - 1U);
            return 1;
        }
    } else {
        if (code == BTN_DPAD_UP) next = selection ? selection - 1U : count - 1U;
        else if (code == BTN_DPAD_DOWN) next = (selection + 1U) % count;
        else if (lb_pins.count) { /* left and right: the shelf */
            lb_shelf = code == BTN_DPAD_RIGHT ? 0 : (int)lb_pins.count - 1;
            return 1;
        }
    }
    if (next == selection) return 0;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, row[next]);
    return 1;
}

/* Menu closes this first, so the panel is not drawn before it is let go. */
#define LOOK_MENU_FIRST (lb_open && lb_at_home())
static int look_press(u32 code, int *redraw) {
    int way = code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT || code == BTN_DPAD_UP ||
              code == BTN_DPAD_DOWN;
    *redraw = 0;
    if (!lb_at_home() || code_state) return 0;
    lb_find_pins();
    if (lb_open) {
        if (code == BTN_MODE || code == BTN_SELECT) { /* the menu's own, after it */
            lb_close();
            return 0;
        }
        if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
            u32 rows = lb_panel_rows();
            lb_row_open = (int)(((u32)lb_row_open + (code == BTN_DPAD_UP ? rows - 1U : 1U)) % rows);
            chime(CHIME_MOVE);
        } else if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
            if (lb_row_open == LB_SETTINGS) return 1;
            lb_change(code == BTN_DPAD_LEFT ? -1 : 1);
            chime(CHIME_VALUE);
        } else if (code == BTN_EAST || code == BTN_SOUTH || code == BTN_START) {
            chime(code == BTN_EAST ? CHIME_SELECT : CHIME_BACK);
            if (code == BTN_EAST && lb_row_open == LB_SETTINGS && lb_show_from_start())
                return ACTION_OPEN_APP;
            lb_close();
            return 1;
        }
        *redraw = 1;
        return 1;
    }
    if (code == BTN_START) {
        if (menu_lock || !storage_ready) return 1;
        lb_open = 1;
        lb_row_open = 0;
        chime(CHIME_SELECT);
        *redraw = 1;
        return 1;
    }
    if (lb_shelf >= 0) {
        if (code == BTN_DPAD_LEFT)
            lb_shelf = lb_shelf ? lb_shelf - 1 : (int)lb_pins.count - 1;
        else if (code == BTN_DPAD_RIGHT)
            lb_shelf = (lb_shelf + 1) % (int)lb_pins.count;
        else if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN || code == BTN_SOUTH)
            lb_shelf = -1;
        else if (code == BTN_EAST && (u32)lb_shelf < lb_pins.count) {
            /* Its row of Favorites or of Recent; the menu's own A does the rest. */
            u32 row = lb_pins.row[lb_shelf];
            if (lb_pins.recent[lb_shelf]) open_recent();
            else open_place(ITEM_NODE | MENU_NODE_FAVORITES);
            selection = row;
            lb_shelf = -1;
            return 0;
        } else {
            return code == BTN_NORTH || code == BTN_WEST; /* nothing to add here */
        }
        chime(CHIME_MOVE);
        *redraw = 1;
        return 1;
    }
    if (!way) return 0;
    if (lb_walk(code)) {
        chime(CHIME_MOVE);
        *redraw = 1;
    }
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (storage_ready && !lb_apps_ready) {
        wait = lb_check_ms > now ? lb_check_ms - now : 0U;
        if (wait < timeout_ms) timeout_ms = wait;
    }
    if (lb_shown && lb_apps_ready && look_about_due()) return 0U;
    if (!lb_moving) return timeout_ms;
    wait = lb_next_ms > now ? lb_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* The pictures, once they may be read; one frame of a glide, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    struct lb_box box;
    (void)look_hold_over(now);
    if (lb_shown && lb_apps_ready && look_about_due()) {
        look_read_about();
        (void)look_frame();
        return;
    }
    if (lb_shown && (lb_ready_now(now) || (lb_at_home() && lb_was.pins != lb_pins_tag()))) {
        (void)look_frame();
        return;
    }
    if (!lb_moving || now < lb_next_ms) return;
    lb_next_ms = now + LB_FRAME_MS;
    box = lb_step(now);
    if (box.x1 > box.x0) lb_compose(box);
}

/* ---- the quick panel (bird-quick-style.h) ---- */

static void look_panel(struct quick_style *s) {
    u32 paper = lb_paper(), accent = lb_accent();
    s->back = s->title_bar = s->line = paper;
    s->edge_px = 0;
    s->radius = 14;
    s->row_radius = 8;
    s->row_h = 36;
    s->title = lb_mark();
    s->text = s->lit_ink = lb_ink();
    s->lit = lb_mix(paper, accent, 90U);
    s->lit_bar = accent;
    s->quiet = lb_faint();
    s->badge = accent;
    s->badge_ink = paper;
    s->badge_radius = 10;
    s->button = 20;
    s->letters = 2;
}

static int look_panel_glyph(int small, u8 c, struct quick_glyph *g) {
    const struct lb_font *font = small ? &lb_small : &lb_mid;
    QUICK_XMB_GLYPH(g, font->glyphs, font->bits, font->ascent, c);
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(lb_back);
    lb_centred(&lb_big, 360, 200, goodbye_title(), 0xffffffU, 256U, 600);
    goodbye_give(lb_back);
}
#endif
