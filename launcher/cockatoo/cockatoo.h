/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Cockatoo: three big cards, a picture and one small word on each, and a bird
 * that answers every button (apps/cockatoo/README.md). Built only as a look
 * (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: its tree, lists, settings, kids lock,
 * players, search and launches. This file only draws. A frame is composed in a
 * buffer of the screen's size and only the bands that changed go out. Cards
 * slide for a few frames after a press and the bird goes back to rest a moment
 * later; both are over within two seconds and nothing wakes the processor
 * afterwards. Part of bird-launcher.c. */

#include "assets.generated.h"

#define CKT_WIDE 720
#define CKT_HIGH 480
#define CKT_BAND 8
#define CKT_BANDS (CKT_HIGH / CKT_BAND)

#define CKT_INK 0x3a284eU
#define CKT_PAPER 0xfffaf0U
#define CKT_SHADE 0x00000030U
#define CKT_SOFT 0x8a7c9cU
#define CKT_GOLD 0xffce2eU
#define CKT_CORAL 0xff6b6bU
#define CKT_GREEN 0x4fb548U
#define CKT_BLUE 0x3c86e8U

#define CKT_BIRD_X 14
#define CKT_BIRD_Y 296
#define CKT_BIRD_W 150
#define CKT_BIRD_H 180

#define CKT_STEP_MS 40U
#define CKT_REST_MS 1400U

struct ckt_rect { int x0, y0, x1, y1; };

static u32 ckt_back[CKT_WIDE * CKT_HIGH] __attribute__((aligned(16)));
static struct ckt_rect ckt_clip = {0, 0, CKT_WIDE, CKT_HIGH};
static u32 ckt_shown[CKT_BANDS]; /* what each band held, 0: unknown */

static u8 ckt_pose;        /* what the bird does now */
static int ckt_slide;      /* how far the cards still are from their places */
static u64 ckt_step_ms;    /* when the next step of a slide is due */
static u64 ckt_rest_at;    /* when the bird goes back to rest, 0: it stays */
static u8 ckt_said;        /* a press has said what the bird does */
static u32 ckt_code;       /* the last press */
static struct { u32 view, page, selection, place; u8 known; } ckt_was;

/* ---- filling ---- */

static void ckt_span(int y, int x0, int x1, u32 colour) {
    if (y < ckt_clip.y0 || y >= ckt_clip.y1) return;
    if (x0 < ckt_clip.x0) x0 = ckt_clip.x0;
    if (x1 > ckt_clip.x1) x1 = ckt_clip.x1;
    u32 *to = ckt_back + y * CKT_WIDE;
    for (int x = x0; x < x1; x++) to[x] = colour;
}

/* colour over what is there, a of 256 parts of it. */
static void ckt_blend(int x, int y, u32 colour, u32 a) {
    if (x < ckt_clip.x0 || x >= ckt_clip.x1 || y < ckt_clip.y0 || y >= ckt_clip.y1) return;
    u32 *to = ckt_back + y * CKT_WIDE, old = to[x], out = 0U;
    for (u32 shift = 0U; shift < 24U; shift += 8U)
        out |= (((old >> shift & 255U) * (256U - a) + (colour >> shift & 255U) * a) >> 8) << shift;
    to[x] = out;
}

static void ckt_box(int x, int y, int w, int h, u32 colour) {
    for (int row = y; row < y + h; row++) ckt_span(row, x, x + w, colour);
}

static u32 ckt_root_of(u32 value) {
#if defined(__clang__)
    if (value <= 0xffffffU) {
        u32 q = (u32)__builtin_elementwise_sqrt((float)value);
        if (q * q > value) q--;
        if ((q + 1U) * (q + 1U) <= value) q++;
        return q;
    }
#endif
    u32 root = 0U;
    for (u32 bit = 1U << 30; bit; bit >>= 2) {
        if (value >= root + bit) value -= root + bit, root = (root >> 1) + bit;
        else root >>= 1;
    }
    return root;
}

/* A row of a shape from left to right in 256ths of a pixel, soft at both ends. */
static void ckt_soft_span(int y, int from, int to, u32 colour) {
    int first = from >> 8, last = to >> 8;
    if (to <= from) return;
    if (first == last) {
        ckt_blend(first, y, colour, (u32)(to - from));
        return;
    }
    ckt_blend(first, y, colour, (u32)(256 - (from & 255)));
    ckt_span(y, first + 1, last, colour);
    if (to & 255) ckt_blend(last, y, colour, (u32)(to & 255));
}

static void ckt_ellipse(int cx, int cy, int rx, int ry, u32 colour) {
    if (rx < 1 || ry < 1 || cy + ry <= ckt_clip.y0 || cy - ry >= ckt_clip.y1) return;
    for (int row = -ry; row < ry; row++) {
        int dy = row * 2 + 1; /* twice the distance to the middle of the row */
        u32 left = (u32)(4 * ry * ry - dy * dy);
        int half = (int)ckt_root_of(left * 1024U) * rx / ry * 4; /* 256ths */
        ckt_soft_span(cy + row, (cx << 8) - half, (cx << 8) + half, colour);
    }
}

static void ckt_round(int x, int y, int w, int h, int r, u32 colour) {
    if (y + h <= ckt_clip.y0 || y >= ckt_clip.y1) return;
    if (r * 2 > w) r = w / 2;
    if (r * 2 > h) r = h / 2;
    for (int row = 0; row < h; row++) {
        int edge = row < r ? r - row : row >= h - r ? row - (h - r) + 1 : 0;
        int cut = 0;
        if (edge) {
            int dy = edge * 2 - 1;
            cut = (r << 8) - (int)ckt_root_of((u32)(4 * r * r - dy * dy) * 1024U) * 4;
        }
        ckt_soft_span(y + row, (x << 8) + cut, ((x + w) << 8) - cut, colour);
    }
}

/* A rounded box with the dark outline everything has. */
static void ckt_panel(int x, int y, int w, int h, int r, int line, u32 fill, u32 ink) {
    ckt_round(x, y, w, h, r, ink);
    ckt_round(x + line, y + line, w - line * 2, h - line * 2, r > line ? r - line : 1, fill);
}

/* ---- pictures ---- */

static void ckt_sprite_draw(u32 index, int x, int y) {
    const struct ckt_sprite *sprite = &ckt_sprites[index];
    const u8 *run = ckt_runs + sprite->data;
    const u32 *palette = ckt_palette + sprite->palette;
    int column = 0, row = 0;
    if (y + sprite->h <= ckt_clip.y0 || y >= ckt_clip.y1 || x + sprite->w <= ckt_clip.x0 ||
        x >= ckt_clip.x1)
        return;
    while (row < sprite->h && y + row < ckt_clip.y1) {
        u32 value = palette[run[0]], alpha = value >> 24, count = run[1];
        run += 2;
        while (count) {
            u32 here = (u32)(sprite->w - column) < count ? (u32)(sprite->w - column) : count;
            if (alpha >= 250U) ckt_span(y + row, x + column, x + column + (int)here, value & 0xffffffU);
            else if (alpha)
                for (u32 i = 0U; i < here; i++)
                    ckt_blend(x + column + (int)i, y + row, value, alpha + (alpha >> 7));
            count -= here;
            column += (int)here;
            if (column == sprite->w) column = 0, row++;
        }
    }
}

#define CKT_ICON(icon, big) ((icon) * 2U + ((big) ? 0U : 1U))
#define CKT_BIRD(pose) (CKT_ICONS * 2U + (pose))

/* ---- letters ---- */

/* The menu writes capitals, and a small letter where a capital has a mark. An
 * early reader knows the small letters best, so that is what is shown. */
static u32 ckt_small(u8 c) {
    if (c >= 'A' && c <= 'Z') return (u32)c + 32U;
    if (c >= 'a' && c <= 'x') return 128U + (u32)(c - 'a');
    return c;
}

/* The code to draw for each byte of a word: small letters, and for a name a
 * capital at the start of each word. Roman numbers and words with digits in
 * them stay as they are. */
static void ckt_case(char *out, u32 room, const char *text, int name) {
    u32 i = 0U;
    /* A word in another alphabet keeps its capitals: the letters it shares with
     * ours are written as ours, and small they would be other letters. */
    int other = 0;
    for (const char *at = text; *at; at++) other |= language_byte(*at);
    while (text[i] && i + 1U < room) {
        u32 end = i;
        int roman = 1, digit = 0;
        while (text[end] && text[end] != ' ' && text[end] != '-' && text[end] != '/') {
            if (text[end] != 'I' && text[end] != 'V' && text[end] != 'X') roman = 0;
            if (text[end] >= '0' && text[end] <= '9') digit = 1;
            end++;
        }
        if (end == i) end++;
        for (u32 n = i; n < end && n + 1U < room; n++) {
            u8 c = (u8)text[n];
            int keep = name && (n == i || (end - i > 1U && (roman || digit)));
            /* A marked capital at the start of a name stays as it is drawn. */
            out[n] = (char)(keep || language_byte((char)c) || (other && c <= 'Z') ? c : ckt_small(c));
        }
        i = end;
    }
    /* The last word may have been cut. */
    out[i < room ? i : room - 1U] = 0;
}

/* Whether the byte at i is the second of a wide glyph. Its values overlap this
 * font's marked letters, so only the byte before it can tell. */
static int ckt_trail(const char *text, u32 i) {
    return i && menu_glyphs && (u8)text[i - 1U] < 0x20U && (u8)text[i - 1U] > menu_glyphs[0];
}

static int ckt_advance(u32 size, u8 c, int trail) {
    if (trail || (language_byte((char)c) && (c < 128U || c >= 128U + sizeof(font_mark)))) {
        if (c < 0x20U) return c > menu_glyphs[0] ? 0 : (int)(ckt_cap[size] / 7U) * 6;
        return (int)(ckt_cap[size] / 7U) * 11;
    }
    if (c < 32U || c >= 128U + sizeof(font_mark) || c == 127U) return (int)ckt_cap[size] / 3;
    return ckt_glyphs[size][c < 127U ? c - 32U : c - 33U].advance;
}

static int ckt_width(u32 size, const char *text, u32 length) {
    int width = 0;
    for (u32 i = 0U; i < length; i++) width += ckt_advance(size, (u8)text[i], ckt_trail(text, i));
    return width;
}

/* A letter of another alphabet, from the dots its language file brought. */
static void ckt_dots(u32 size, int x, int y, u8 c, u32 colour) {
    static u32 lead;
    int dot = (int)ckt_cap[size] / 7, wide = 0, tall = 8, first = -1;
    const u8 *dots = 0;
    if (c < 0x20U && c > menu_glyphs[0]) {
        lead = c - menu_glyphs[0];
    } else if (c < 0x20U) {
        dots = menu_glyphs + 1U + (c - 1U) * 8U, wide = 5;
    } else if (lead) {
        u32 glyph = (lead - 1U) * 128U + (c - 0x80U);
        lead = 0U;
        if (glyph < menu_wide_glyphs)
            dots = menu_glyphs + 1U + menu_glyphs[0] * 8U + glyph * 24U,
            wide = 12, tall = 12, first = 0, dot = (int)ckt_cap[size] / 10;
    }
    for (int row = 0; dots && row < tall; row++) {
        u32 bits = wide == 5 ? dots[row] : (u32)(dots[row * 2] | dots[row * 2 + 1] << 8);
        for (int column = 0; column < wide; column++)
            if (bits >> (wide - 1 - column) & 1U)
                ckt_box(x + column * dot, y + (row + first) * dot, dot, dot, colour);
    }
}

/* y is the top of the capitals. Returns where the next letter goes. */
static int ckt_text(u32 size, int x, int y, const char *text, u32 length, u32 colour) {
    for (u32 i = 0U; i < length; i++) {
        u8 c = (u8)text[i];
        int trail = ckt_trail(text, i);
        if (trail || (language_byte((char)c) && (c < 128U || c >= 128U + sizeof(font_mark)))) {
            ckt_dots(size, x, y, c, colour);
        } else if (c >= 32U && c != 127U && c < 128U + sizeof(font_mark)) {
            const struct ckt_glyph *glyph = &ckt_glyphs[size][c < 127U ? c - 32U : c - 33U];
            int left = x + glyph->left, top = y + ckt_cap[size] + glyph->top;
            if (glyph->width && top < ckt_clip.y1 && top + glyph->height > ckt_clip.y0 &&
                left < ckt_clip.x1 && left + glyph->width > ckt_clip.x0) {
                const u8 *ink = ckt_ink + glyph->at;
                u32 count = (u32)glyph->width * glyph->height, column = 0U;
                int row = top;
                for (u32 done = 0U; done < count; ink++) {
                    u32 run = (u32)(*ink >> 4) + 1U, level = *ink & 15U;
                    done += run;
                    while (run--) {
                        if (level == 15U) ckt_span(row, left + (int)column, left + (int)column + 1, colour);
                        else if (level) ckt_blend(left + (int)column, row, colour, level * 17U);
                        if (++column == glyph->width) column = 0U, row++;
                    }
                }
            }
        }
        x += ckt_advance(size, c, trail);
    }
    return x;
}

/* One line no wider than room; a long one loses its end. */
static void ckt_line(u32 size, int centre, int y, const char *text, u32 length, int room, u32 colour) {
    int width = ckt_width(size, text, length);
    int dots = ckt_width(size, "..", 2U);
    if (width > room) {
        while (length && width + dots > room) --length, width -= ckt_advance(size, (u8)text[length], ckt_trail(text, length));
        while (length && text[length - 1U] == ' ') width -= ckt_advance(size, ' ', 0), length--;
        int x = ckt_text(size, centre - (width + dots) / 2, y, text, length, colour);
        (void)ckt_text(size, x, y, "..", 2U, colour);
        return;
    }
    (void)ckt_text(size, centre - width / 2, y, text, length, colour);
}

/* A word or a name, as large as it fits in a box room wide and high: one line
 * at one of the sizes, else two lines broken between words, else one line at the
 * smallest with its end lost. middle is the height the text is centred on. */
static __attribute__((noinline)) void ckt_words(const char *text, int centre, int middle, int room,
                                                int high, u32 largest, u32 smallest, u32 colour) {
    u32 length = (u32)string_length(text);
    for (u32 size = largest; size <= smallest; size++) {
        if (ckt_width(size, text, length) <= room) {
            ckt_line(size, centre, middle - ckt_cap[size] / 2, text, length, room, colour);
            return;
        }
        /* Two lines: broken where the longer of them is shortest. */
        u32 cut = 0U;
        int best = 0x7fff;
        for (u32 i = 1U; i + 1U < length; i++) {
            if (text[i] != ' ') continue;
            int first = ckt_width(size, text, i);
            int second = ckt_width(size, text + i + 1U, length - i - 1U);
            int longer = first > second ? first : second;
            if (longer < best) best = longer, cut = i;
        }
        int step = ckt_cap[size] * 3 / 2;
        if (cut && step + ckt_cap[size] <= high && (best <= room || size == smallest)) {
            int y = middle - (step + ckt_cap[size]) / 2;
            ckt_line(size, centre, y, text, cut, room, colour);
            ckt_line(size, centre, y + step, text + cut + 1U, length - cut - 1U, room, colour);
            return;
        }
    }
    ckt_line(smallest, centre, middle - ckt_cap[smallest] / 2, text, length, room, colour);
}

/* ---- what a row is ---- */

static int ckt_is(const char *a, const char *b) {
    while (*a && *a == *b) a++, b++;
    return *a == *b;
}

/* The word on a card. Two of the menu's are hard for a beginner, so these have
 * an easier one where the menu is in English, Spanish or Portuguese. */
static const char *ckt_easy(u32 node, const char *label) {
    if (node == MENU_NODE_FAVORITES) {
        if (ckt_is(label, "FAVORITES")) return "STARS";
        if (ckt_is(menu_node[MENU_NODE_QUIT].label, "SALIR")) return "MgOS"; /* MÍOS */
        if (ckt_is(menu_node[MENU_NODE_QUIT].label, "SAIR")) return "MEUS";
    }
    if (node == MENU_NODE_QUIT) {
        if (ckt_is(label, "QUIT")) return "BYE";
        if (ckt_is(label, "SALIR")) return "ADIhS"; /* ADIÓS */
        if (ckt_is(label, "SAIR")) return "TCHAU";
    }
    return label;
}

static const u8 ckt_node_icon[MENU_NODE_COUNT] = {
    [MENU_NODE_PLAY] = CKT_I_PLAY, [MENU_NODE_LISTEN] = CKT_I_LISTEN, [MENU_NODE_READ] = CKT_I_READ,
    [MENU_NODE_WATCH] = CKT_I_WATCH, [MENU_NODE_CREATE] = CKT_I_CREATE, [MENU_NODE_TOOLS] = CKT_I_TOOLS,
    [MENU_NODE_RECENT] = CKT_I_RECENT, [MENU_NODE_MANAGE] = CKT_I_MANAGE, [MENU_NODE_QUIT] = CKT_I_QUIT,
    [MENU_NODE_FAVORITES] = CKT_I_STAR, [MENU_NODE_COLLECTIONS] = CKT_I_BASKET,
    [MENU_NODE_PLAY_SEARCH] = CKT_I_SEARCH, [MENU_NODE_PLAY_SYSTEMS] = CKT_I_SYSTEMS,
    [MENU_NODE_PLAY_PORTS] = CKT_I_PORTS, [MENU_NODE_PLAY_TOGETHER] = CKT_I_TOGETHER,
    [MENU_NODE_CREATE_ART] = CKT_I_ART, [MENU_NODE_CREATE_MUSIC] = CKT_I_NOTE,
    [MENU_NODE_CREATE_WRITING] = CKT_I_PENCIL, [MENU_NODE_QUIT_SLEEP] = CKT_I_SLEEP,
    [MENU_NODE_QUIT_RESTART] = CKT_I_RESTART, [MENU_NODE_QUIT_SHUTDOWN] = CKT_I_POWER,
    [MENU_NODE_MANAGE_GAMES] = CKT_I_BASKET, [MENU_NODE_MANAGE_SYSTEM_STORAGE] = CKT_I_CARD,
    [MENU_NODE_MANAGE_APPLICATIONS] = CKT_I_PUZZLE, [MENU_NODE_MANAGE_APPEARANCE] = CKT_I_ART,
    [MENU_NODE_MANAGE_CONTROLS] = CKT_I_TOOLS, [MENU_NODE_MANAGE_NETWORK] = CKT_I_WIFI,
    [MENU_NODE_MANAGE_PLAYERS] = CKT_I_TOGETHER, [MENU_NODE_MANAGE_SYSTEM] = CKT_I_MANAGE,
    [MENU_NODE_MANAGE_SCREEN] = CKT_I_SUN, [MENU_NODE_MANAGE_BATTERY] = CKT_I_BATTERY,
    [MENU_NODE_MANAGE_SYSTEM_ABOUT] = CKT_I_INFO,
    [MENU_NODE_MANAGE_NETWORK_WIFI] = CKT_I_WIFI,
};

/* The picture of a row that is not a game. */
static u32 ckt_icon_of(u32 item) {
    u32 kind = item >> 24, index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return CKT_ICONS; /* a game has a friend of its own */
    if (item < ITEM_NODE)
        return view == VIEW_MEDIA_ENTRIES && media_section == CATALOG_MEDIA_SECTION_LISTEN ? CKT_I_NOTE
               : string_starts_with(catalog_media_entry_path(index), CATALOG_MEDIA_ROOT "/READ") ? CKT_I_READ
               : string_starts_with(catalog_media_entry_path(index), CATALOG_MEDIA_ROOT "/LISTEN") ? CKT_I_NOTE
               : CKT_I_FILM;
    if (item < ITEM_SYSTEM) {
        if (index >= MENU_NODE_COUNT) return CKT_I_PUZZLE; /* an app's row */
        if (ckt_node_icon[index] || index == MENU_NODE_PLAY) return ckt_node_icon[index];
        if (menu_node[index].kind == MENU_KIND_SETTING) return CKT_I_SLIDERS;
        if (menu_node[index].kind == MENU_KIND_INFO) return CKT_I_INFO;
        return CKT_I_PUZZLE;
    }
    if (kind == ITEM_SYSTEM >> 24) return CKT_I_CARTRIDGE;
    if (kind == ITEM_CATEGORY >> 24) return CKT_I_FOLDER;
    if (kind == ITEM_COLLECTION >> 24) return CKT_I_BASKET;
    return CKT_I_PLUS;
}

/* A game without a picture gets a little friend, made from its name: always the
 * same one for the same game, with the game's first letter on its front. */
static __attribute__((noinline)) void ckt_friend(const char *name, int cx, int cy, int size) {
    static const u32 bodies[] = {0xff8e3cU, 0x2fb6aaU, 0x6f9df5U, 0xa87be8U, 0xff6b8bU,
                                 0x6cc653U, 0xf2b63cU, 0x58c4ddU};
    u32 hash = 2166136261U;
    for (const char *at = name; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    u32 body = bodies[hash % 8U], shape = (hash >> 3) % 4U, top = (hash >> 5) % 4U;
    u32 eyes = (hash >> 7) % 3U;
    int r = size * 2 / 5, line = size / 28 + 1;
    int rx = shape == 1U ? r * 7 / 8 : shape == 2U ? r * 9 / 8 : r;
    int ry = shape == 1U ? r * 9 / 8 : shape == 2U ? r * 7 / 8 : r;
    int top_y = cy - ry;
    /* ears, a tuft or a feeler */
    for (int side = -1; side <= 1; side += 2) {
        if (top == 0U) {
            ckt_ellipse(cx + side * rx * 2 / 3, top_y + ry / 5, r / 4 + line, r / 4 + line, CKT_INK);
            ckt_ellipse(cx + side * rx * 2 / 3, top_y + ry / 5, r / 4, r / 4, body);
        } else if (top == 1U) {
            ckt_ellipse(cx + side * rx / 2, top_y, r / 7 + line, r / 2 + line, CKT_INK);
            ckt_ellipse(cx + side * rx / 2, top_y, r / 7, r / 2, body);
        }
    }
    if (top == 2U) {
        ckt_box(cx - line / 2, top_y - r / 3, line, r / 2, CKT_INK);
        ckt_ellipse(cx, top_y - r / 3, r / 7 + line, r / 7 + line, CKT_INK);
        ckt_ellipse(cx, top_y - r / 3, r / 7, r / 7, CKT_GOLD);
    } else if (top == 3U) {
        for (int i = -1; i <= 1; i++) {
            ckt_ellipse(cx + i * r / 4, top_y - (i ? 0 : r / 8), r / 9 + line, r / 4 + line, CKT_INK);
            ckt_ellipse(cx + i * r / 4, top_y - (i ? 0 : r / 8), r / 9, r / 4, body);
        }
    }
    /* feet, then the body */
    for (int side = -1; side <= 1; side += 2)
        ckt_ellipse(cx + side * rx / 2, cy + ry, r / 4, r / 7, CKT_INK);
    if (shape == 3U) {
        ckt_panel(cx - rx - line, cy - ry - line, (rx + line) * 2, (ry + line) * 2, r / 2, line, body, CKT_INK);
    } else {
        ckt_ellipse(cx, cy, rx + line, ry + line, CKT_INK);
        ckt_ellipse(cx, cy, rx, ry, body);
    }
    int eye_y = cy - ry * 2 / 5, gap = r / 3;
    if (eyes == 2U) { /* one big one */
        ckt_ellipse(cx, eye_y, r / 4 + line, r / 4 + line, CKT_INK);
        ckt_ellipse(cx, eye_y, r / 4, r / 4, 0xffffffU);
        ckt_ellipse(cx, eye_y + 1, r / 9, r / 9, CKT_INK);
    } else {
        for (int side = -1; side <= 1; side += 2) {
            int big = eyes ? r / 6 : r / 9;
            if (eyes) {
                ckt_ellipse(cx + side * gap, eye_y, big + line / 2 + 1, big + line / 2 + 1, CKT_INK);
                ckt_ellipse(cx + side * gap, eye_y, big, big, 0xffffffU);
                ckt_ellipse(cx + side * gap, eye_y + 1, big / 2 + 1, big / 2 + 1, CKT_INK);
            } else {
                ckt_ellipse(cx + side * gap, eye_y, big, big, CKT_INK);
                ckt_ellipse(cx + side * gap + 1, eye_y - big / 3, big / 3 + 1, big / 3 + 1, 0xffffffU);
            }
        }
    }
    /* The letter on a pale patch. */
    u8 letter = (u8)name[0];
    for (const char *at = name; *at; at++) {
        u8 c = (u8)*at;
        if ((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9')) { letter = c; break; }
    }
    ckt_ellipse(cx, cy + ry * 2 / 5, r / 2, r / 2 - line, CKT_PAPER);
    if (letter >= 33U && letter < 127U) {
        char one = (char)letter;
        u32 which = size >= 140 ? CKT_L : CKT_S;
        ckt_line(which, cx, cy + ry * 2 / 5 - ckt_cap[which] / 2, &one, 1U, r, CKT_INK);
    }
}

/* ---- game pictures ---- */

#define CKT_SLOTS 4U /* the three on the screen and the one just left */
static struct ckt_art {
    u32 item, width, height, used;
    u8 known;
    u8 blocks[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT / 2U];
} ckt_art[CKT_SLOTS];
static u32 ckt_art_clock;
static u32 ckt_art_pixels[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];

/* The picture of a game, read once while it is on the screen or near it. */
static const struct ckt_art *ckt_picture(u32 item) {
    struct ckt_art *slot = &ckt_art[0];
    if (item >= ITEM_MEDIA || !look_may_animate() || !pictures_installed || pictures_mode >= PICTURES_OFF)
        return 0;
    for (u32 i = 0U; i < CKT_SLOTS; i++) {
        struct ckt_art *at = &ckt_art[i];
        if (at->known && at->item == item) {
            at->used = ++ckt_art_clock;
            return at->width ? at : 0;
        }
        if (at->used < slot->used) slot = at;
    }
    slot->item = item;
    slot->known = 1U;
    slot->used = ++ckt_art_clock;
    if (!look_read_picture(item, 0, slot->blocks, &slot->width, &slot->height))
        slot->width = slot->height = 0U;
    return slot->width ? slot : 0;
}

/* The mean of two colours, without one byte spilling into the next. */
static u32 ckt_mean(u32 a, u32 b) { return (a & b) + ((a ^ b) >> 1 & 0x7f7f7fU); }

/* Scaled to fit the box, each pixel the mean of four places of the source. */
static void ckt_picture_draw(const struct ckt_art *art, int x, int y, int w, int h) {
    u32 aw = art->width, ah = art->height;
    art_draw(ckt_art_pixels, aw, art->blocks, aw, ah);
    int out_w = w, out_h = (int)(ah * (u32)w / aw);
    if (out_h > h) out_h = h, out_w = (int)(aw * (u32)h / ah);
    if (out_w < 1 || out_h < 1) return;
    int left = x + (w - out_w) / 2, top = y + (h - out_h) / 2;
    ckt_round(left - 5, top - 5, out_w + 10, out_h + 10, 9, CKT_INK);
    u32 step_x = (aw << 8) / (u32)out_w, step_y = (ah << 8) / (u32)out_h;
    for (int row = 0; row < out_h; row++) {
        int to_y = top + row;
        if (to_y < ckt_clip.y0 || to_y >= ckt_clip.y1) continue;
        const u32 *upper = ckt_art_pixels + ((u32)row * step_y >> 8) * aw;
        const u32 *lower = ckt_art_pixels + (((u32)row * step_y + step_y / 2U) >> 8) * aw;
        for (int column = 0; column < out_w; column++) {
            int to_x = left + column;
            u32 first = (u32)column * step_x, one = first >> 8, two = (first + step_x / 2U) >> 8;
            if (to_x >= ckt_clip.x0 && to_x < ckt_clip.x1)
                ckt_back[to_y * CKT_WIDE + to_x] =
                    ckt_mean(ckt_mean(upper[one], upper[two]), ckt_mean(lower[one], lower[two]));
        }
    }
}

/* ---- the background ---- */

/* The root that is open, or on Home the one that is chosen: its sky. */
static u32 ckt_root(void) {
    u32 node = view_node();
    if (node == MENU_NODE_HOME && view == VIEW_MENU && selection < current_count()) {
        u32 item = item_on_row(selection);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = item & ITEM_INDEX;
    }
    while (node && node < MENU_NODE_COUNT && menu_parent(node)) node = menu_parent(node);
    return node < MENU_NODE_COUNT ? node : 0U;
}

static void ckt_sky(u32 root) {
    static const u32 sky[MENU_ROOTS + 1U][2] = {
        {0x9fdcffU, 0xc9ecffU}, {0x9fdcffU, 0xc9ecffU} /* Play */, {0xc9b6ffU, 0xe4d9ffU},
        {0xffd79aU, 0xffe9c4U}, {0xffb9aeU, 0xffd9d2U}, {0xbdeea6U, 0xdbf7ccU},
        {0xa5ddd6U, 0xcdeee9U}, {0xc4d2eeU, 0xdfe7f8U}, {0xcfcfddU, 0xe6e6efU},
        {0x3a3f7aU, 0x565c99U} /* Quit: evening */, {0x9fdcffU, 0xc9ecffU}, {0xffd79aU, 0xffe9c4U},
    };
    u32 at = root <= MENU_ROOTS ? root : 0U; /* a console or a game tile */
    u32 high = sky[at][0], low = sky[at][1];
    ckt_box(0, 0, CKT_WIDE, 220, high);
    ckt_box(0, 220, CKT_WIDE, CKT_HIGH - 220, low);
    int night = root == MENU_NODE_QUIT;
    if (night) {
        static const short stars[][2] = {{60, 92}, {178, 44}, {205, 330}, {560, 50}, {668, 330},
                                         {702, 96}, {524, 392}, {242, 404}};
        for (u32 i = 0U; i < sizeof(stars) / sizeof(stars[0]); i++) {
            ckt_ellipse(stars[i][0], stars[i][1], 4, 4, 0xfff3b0U);
            ckt_ellipse(stars[i][0] + 26, stars[i][1] + 17, 2, 2, 0xffffffU);
        }
    } else {
        static const short clouds[][3] = {{92, 74, 1}, {636, 66, 1}, {430, 36, 0}};
        for (u32 i = 0U; i < 3U; i++) {
            int x = clouds[i][0], y = clouds[i][1], k = clouds[i][2] ? 3 : 2;
            ckt_ellipse(x, y, 16 * k, 8 * k, 0xffffffU);
            ckt_ellipse(x - 6 * k, y - 5 * k, 8 * k, 7 * k, 0xffffffU);
            ckt_ellipse(x + 5 * k, y - 6 * k, 9 * k, 8 * k, 0xffffffU);
        }
    }
    /* Two hills and the grass in front of them. */
    u32 far = night ? 0x2f6b62U : 0x9bd86fU, near = night ? 0x245850U : 0x7fc95aU;
    ckt_ellipse(150, 500, 300, 135, far);
    ckt_ellipse(610, 510, 330, 120, far);
    ckt_ellipse(380, 560, 520, 130, near);
}

/* ---- the bar at the top ---- */

static void ckt_title(u32 node, char *out, u32 room) {
    const char *text = 0;
    int name = 0;
    switch (view) {
    case VIEW_MENU:
        if (menu_page) text = ckt_easy(menu_page, menu_node[menu_page].label);
        break;
    case VIEW_GAMES: text = catalog_system_name(active_system), name = 1; break;
    case VIEW_MEDIA_ENTRIES: text = catalog_media_category_name(active_media_category), name = 1; break;
    case VIEW_COLLECTION: text = open_name, name = 1; break;
    default:
        if (node) text = ckt_easy(node, menu_node[node].label);
    }
    out[0] = 0;
    if (!text) return;
    /* A system's short name, such as SNES, is not a word. */
    int word = 0;
    for (const char *at = text; *at; at++) word |= *at == ' ';
    if (view == VIEW_GAMES && !word) {
        u32 i = 0U;
        while (text[i] && i + 1U < room) out[i] = text[i], i++;
        out[i] = 0;
        return;
    }
    ckt_case(out, room, text, name);
}

BAR_PUT(cockatoo_mark_put, ckt_blend(x, y, colour, share))

static void ckt_battery(void) {
    int x = 648, y = 18;
    (void)draw_bar_smooth(cockatoo_mark_put, x - 12, y + 3, CKT_INK, BAR_BOLD);
    if (battery_percent < 0 || battery_percent > 100 || !bar_battery()) return;
    ckt_panel(x - 4, y - 6, 66, 36, 18, 3, CKT_PAPER, CKT_INK);
    ckt_panel(x + 6, y + 3, 40, 18, 4, 3, 0xffffffU, CKT_INK);
    ckt_box(x + 46, y + 8, 4, 8, CKT_INK);
    int fill = 34 * battery_percent / 100;
    u32 colour = charging_state == 1 ? CKT_BLUE : battery_percent <= 15 ? CKT_CORAL
                 : battery_percent <= 35 ? 0xf2a02cU : CKT_GREEN;
    ckt_box(x + 9, y + 6, fill, 12, colour);
    if (charging_state == 1) /* a little bolt */
        for (int row = 0; row < 12; row++)
            ckt_box(x + 26 - row / 2 + (row >= 6 ? 4 : 0), y + 6 + row, 5, 1, CKT_GOLD);
}

/* A button as it is on the handheld: a round key with its letter. */
static void ckt_key(int cx, int cy, const char *letter, u32 colour) {
    ckt_ellipse(cx, cy, 19, 19, CKT_INK);
    ckt_ellipse(cx, cy, 15, 15, bird_key_fill(letter, colour));
    const char *mark = bird_key_mark(letter);
    ckt_line(CKT_S, cx, cy - ckt_cap[CKT_S] / 2, mark, (u32)string_length(mark), 34,
             bird_key_ink(letter, 0xffffffU));
    bird_key_over(letter, cx, cy, 24, bird_key_ink(letter, 0xffffffU), ckt_box);
}

/* The way back, always in the same place: the B key, an arrow and the word. */
static void ckt_back_sign(void) {
    char word[24];
    ckt_case(word, sizeof(word), menu_word[WORD_BACK], 0);
    int wide = ckt_width(CKT_S, word, (u32)string_length(word));
    if (wide > 110) wide = 110;
    ckt_panel(8, 8, wide + 100, 46, 23, 4, CKT_PAPER, CKT_INK);
    ckt_key(31, 31, "B", CKT_CORAL);
    for (int i = 0; i < 9; i++) ckt_box(56 + i, 31 - i, 2, i * 2 + 1, CKT_INK);
    ckt_box(64, 27, 14, 9, CKT_INK);
    ckt_line(CKT_S, 90 + wide / 2, 31 - ckt_cap[CKT_S] / 2, word, (u32)string_length(word), 110, CKT_INK);
}

static void ckt_top(void) {
    char title[COLLECTION_NAME_MAX + 1U];
    int home = view == VIEW_MENU && !menu_page;
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char name[96];
        ckt_case(name, sizeof(name), pending_launch_name(&pending_launch), 1);
        ckt_panel(8, 8, 620, 46, 23, 4, CKT_GOLD, CKT_INK);
        char head[24];
        ckt_case(head, sizeof(head),
                 menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE : WORD_QUEUED], 0);
        int x = ckt_text(CKT_S, 26, 31 - ckt_cap[CKT_S] / 2, head, (u32)string_length(head), CKT_INK) + 16;
        ckt_line(CKT_S, (x + 612) / 2, 31 - ckt_cap[CKT_S] / 2, name, (u32)string_length(name),
                 612 - x, CKT_INK);
    } else {
        if (!home) ckt_back_sign();
        ckt_title(view_node(), title, sizeof(title));
        if (title[0]) {
            u32 length = (u32)string_length(title);
            u32 size = ckt_width(CKT_M, title, length) <= 340 ? CKT_M : CKT_S;
            int wide = ckt_width(size, title, length);
            if (wide > 340) wide = 340;
            ckt_panel(384 - wide / 2 - 20, 8, wide + 40, 46, 23, 4, CKT_PAPER, CKT_INK);
            ckt_line(size, 384, 31 - ckt_cap[size] / 2, title, length, 340, CKT_INK);
        }
    }
    ckt_battery();
}

/* ---- the cards ---- */

struct ckt_place { short x, y, w, h; };
static const struct ckt_place ckt_places[3] = {
    {16, 100, 172, 190}, {204, 68, 312, 304}, {532, 100, 172, 190}};

static int ckt_favorite(u32 index) {
    if (view == VIEW_ADD) return add_row_is_member(index);
    return view != VIEW_FAVORITES && is_item_favorite(item_on_row(index));
}

/* A setting's or a fact's row is "LABEL VALUE" in one string. */
static const char *ckt_value(u32 item, int *changes) {
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    const struct menu_node *node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                       : info_text[node->target];
    u64 size = string_length(node->label);
    if (!text[0] || size >= string_length(text)) return 0;
    *changes = node->kind == MENU_KIND_SETTING;
    text += size;
    while (*text == ' ') text++;
    return text;
}

static void ckt_card_word(u32 item, char *out, u32 room) {
    u32 node = item >= ITEM_NODE && item < ITEM_SYSTEM ? item & ITEM_INDEX : 0U;
    const char *name = node ? ckt_easy(node, menu_node[node].label) : item_name(item);
    out[0] = 0;
    if (!name) return;
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        int word = 0;
        for (const char *at = name; *at; at++) word |= *at == ' ';
        if (!word) { /* SNES, GBA */
            u32 i = 0U;
            while (name[i] && i + 1U < room) out[i] = name[i], i++;
            out[i] = 0;
            return;
        }
    }
    ckt_case(out, room, name, node == 0U && item < ITEM_NEW_COLLECTION);
}

/* Which of the three places, with the row that goes there. */
static __attribute__((noinline)) void ckt_card(u32 slot, u32 index) {
    const struct ckt_place *at = &ckt_places[slot];
    int big = slot == 1U, x = at->x + ckt_slide, y = at->y, w = at->w, h = at->h;
    u32 item = item_on_row(index);
    char word[128];
    int changes = 0;
    int quiet = view == VIEW_MENU && row_is_muted(index);
    int node_row = item >= ITEM_NODE && item < ITEM_SYSTEM;
    const char *value = big ? ckt_value(item, &changes) : 0;
    int r = big ? 34 : 24, line = big ? 6 : 4;
    if (!item_name(item)) return;
    /* A part of the screen is being drawn and this card isn't in it. */
    if (x + w + 8 <= ckt_clip.x0 || x - 8 >= ckt_clip.x1 || y + h + 10 <= ckt_clip.y0 ||
        y - 34 >= ckt_clip.y1)
        return;
    ckt_round(x + 3, y + 8, w, h, r, 0x6a5a86U);
    ckt_panel(x, y, w, h, r, line, quiet ? 0xe4e0eaU : CKT_PAPER, CKT_INK);
    if (value) {
        char label[64], shown[96];
        u64 length = string_length(menu_node[item & ITEM_INDEX].label);
        u64 i = 0U;
        for (; i < length && i + 1U < sizeof(label); i++) label[i] = menu_node[item & ITEM_INDEX].label[i];
        label[i] = 0;
        ckt_sprite_draw(CKT_ICON(ckt_icon_of(item), 0), x + (w - CKT_ICON_SMALL) / 2, y + 16);
        ckt_case(shown, sizeof(shown), label, 0);
        ckt_words(shown, x + w / 2, y + 140, w - 36, 60, CKT_M, CKT_XS, CKT_INK);
        ckt_case(shown, sizeof(shown), value, 0);
        ckt_round(x + 16, y + 188, w - 32, 90, 24, 0xffeab0U);
        ckt_words(shown, x + w / 2, y + 233, w - (changes ? 112 : 56), 84, CKT_L, CKT_XS, CKT_INK);
        if (changes)
            for (int k = 0; k < 14; k++) {
                ckt_box(x + 26 + k, y + 233 - k, 1, k * 2 + 1, CKT_INK);
                ckt_box(x + w - 27 - k, y + 233 - k, 1, k * 2 + 1, CKT_INK);
            }
        return;
    }
    ckt_card_word(item, word, sizeof(word));
    int word_h = big ? 124 : 76, art_h = h - word_h - line;
    const struct ckt_art *art = ckt_picture(item);
    if (art) {
        ckt_picture_draw(art, x + 16, y + 16, w - 32, art_h - 18);
    } else if (item < ITEM_MEDIA) {
        ckt_friend(item_name(item), x + w / 2, y + art_h / 2 + (big ? 22 : 11), big ? 146 : 90);
    } else {
        u32 size = big ? CKT_ICON_BIG : CKT_ICON_SMALL;
        ckt_sprite_draw(CKT_ICON(ckt_icon_of(item), big), x + (w - (int)size) / 2,
                        y + 8 + (art_h - 8 - (int)size) / 2);
    }
    /* A menu word may be the largest; a name starts a size down. */
    ckt_words(word, x + w / 2, y + h - word_h / 2 - 6, w - (big ? 34 : 18), word_h - 10,
              big ? (node_row ? CKT_XL : CKT_L) : CKT_M, big ? CKT_S : CKT_XS,
              quiet ? CKT_SOFT : CKT_INK);
    if (ckt_favorite(index))
        ckt_sprite_draw(CKT_ICON(CKT_I_STAR, 0), x + w - (big ? 74 : 64), y - (big ? 26 : 30));
}

/* Where you are in the list: a dot for each row, or a bar and two numbers. */
static void ckt_where(u32 count) {
    if (count < 2U) return;
    if (count <= 11U) {
        int gap = 26, x = 360 - (int)(count - 1U) * gap / 2;
        for (u32 i = 0U; i < count; i++, x += gap) {
            int r = i == selection ? 11 : 7;
            ckt_ellipse(x, 392, r, r, CKT_INK);
            ckt_ellipse(x, 392, r - 3, r - 3, i == selection ? CKT_GOLD : CKT_PAPER);
        }
        return;
    }
    char text[24];
    u32 length = append_number(text, 0U, selection + 1U);
    text[length++] = '/';
    length = append_number(text, length, count);
    ckt_panel(230, 382, 260, 20, 10, 3, CKT_PAPER, CKT_INK);
    int at = (int)((u64)(260U - 40U) * selection / (count - 1U));
    ckt_round(230 + at, 382, 40, 20, 10, CKT_INK);
    ckt_round(233 + at, 385, 34, 14, 7, CKT_GOLD);
    ckt_panel(500, 378, ckt_width(CKT_XS, text, length) + 20, 28, 14, 3, CKT_PAPER, CKT_INK);
    (void)ckt_text(CKT_XS, 510, 392 - ckt_cap[CKT_XS] / 2, text, length, CKT_INK);
}

/* A sentence under the cards, for a grown-up to read. */
static void ckt_note(void) {
    const char *note = selected_note();
    struct look_lines told;
    char text[120];
    if (note) ckt_case(text, sizeof(text), note, 0);
    else if (view != VIEW_ADD && view != VIEW_SEARCH && view != VIEW_CHOICES &&
             look_lines(&told, in_small))
        /* Short, for a small reader: what kind of game and for how many. */
        (void)join_facts(text, sizeof(text), told.what[0] ? told.what : told.who, "", "");
    else return;
    u32 length = (u32)string_length(text);
    int wide = ckt_width(CKT_XS, text, length);
    if (wide > 500) wide = 500;
    ckt_panel(444 - wide / 2 - 14, 406, wide + 28, 28, 14, 3, CKT_PAPER, CKT_INK);
    ckt_line(CKT_XS, 444, 420 - ckt_cap[CKT_XS] / 2, text, length, 500, CKT_INK);
}

/* What the keys do, right of the bird: the key, then the word. */
static void ckt_keys(void) {
    const char *key[3], *word[3];
    u32 colour[3], count = 0U;
    const char *action = selected_action();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        key[0] = "A", word[0] = menu_word[WORD_REPLACE], colour[0] = CKT_GREEN;
        key[1] = "B", word[1] = menu_word[WORD_KEEP], colour[1] = CKT_CORAL;
        count = 2U;
    } else {
        if (action) key[count] = "A", word[count] = action, colour[count++] = CKT_GREEN;
        if (selected_can_be_favorite())
            key[count] = "Y", word[count] = menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO],
            colour[count++] = CKT_BLUE;
        if (random_scope() != RANDOM_NONE)
            key[count] = "X", word[count] = menu_word[WORD_RANDOM], colour[count++] = 0xa26be0U;
    }
    /* Smaller letters where the words would not all fit. */
    u32 size = CKT_S, total = 0U;
    char text[3][24];
    for (u32 i = 0U; i < count; i++) ckt_case(text[i], sizeof(text[i]), word[i], 0);
    for (u32 i = 0U; i < count; i++)
        total += (u32)ckt_width(CKT_S, text[i], (u32)string_length(text[i])) + 68U;
    if (total > 540U) size = CKT_XS;
    int x = 174;
    for (u32 i = 0U; i < count; i++) {
        u32 length = (u32)string_length(text[i]);
        int wide = ckt_width(size, text[i], length);
        if (wide > 200) wide = 200;
        if (x + wide + 60 > 716) break;
        ckt_panel(x, 438, wide + 58, 38, 19, 3, CKT_PAPER, CKT_INK);
        ckt_key(x + 19, 457, key[i], colour[i]);
        ckt_line(size, x + 43 + wide / 2, 457 - ckt_cap[size] / 2, text[i], length, 200, CKT_INK);
        x += wide + 66;
    }
}

/* ---- the screens ---- */

static void ckt_cards(void) {
    u32 count = current_count();
    if (!count) {
        ckt_panel(204, 68, 312, 304, 34, 6, CKT_PAPER, CKT_INK);
        ckt_sprite_draw(CKT_ICON(view == VIEW_FAVORITES ? CKT_I_STAR : CKT_I_BASKET, 1), 282, 110);
        if (!storage_ready) {
            char word[24];
            ckt_case(word, sizeof(word), menu_word[WORD_LOADING], 0);
            ckt_words(word, 360, 322, 270, 80, CKT_L, CKT_S, CKT_INK);
        }
        return;
    }
    if (selection >= count) return;
    /* With two rows the other one is where it is in the list. */
    if (count > 2U || selection == 1U) ckt_card(0U, selection ? selection - 1U : count - 1U);
    if (count > 2U || (count == 2U && !selection)) ckt_card(2U, selection + 1U < count ? selection + 1U : 0U);
    ckt_card(1U, selection);
    ckt_where(count);
}

/* Typing, for a child who spells: the word, the first match, big keys. */
static void ckt_typing(void) {
    char text[SEARCH_MAX + 2U], shown[96];
    u32 length = 0U;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    ckt_case(shown, sizeof(shown), text, 0);
    ckt_panel(100, 64, 520, 66, 24, 4, CKT_PAPER, CKT_INK);
    ckt_line(CKT_L, 360, 97 - ckt_cap[CKT_L] / 2, shown, (u32)string_length(shown), 480, CKT_INK);
    const char *found = search_count ? item_name(item_on_row(0U))
                        : menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT];
    if (found) {
        ckt_case(shown, sizeof(shown), found, search_count != 0U);
        ckt_panel(100, 136, 520, 40, 20, 3, search_count && selection != SEARCH_KEYS ? CKT_GOLD : 0xffeab0U, CKT_INK);
        ckt_line(CKT_S, 360, 156 - ckt_cap[CKT_S] / 2, shown, (u32)string_length(shown), 490, CKT_INK);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key && selection == SEARCH_KEYS;
        int x = 152 + (int)search_key_column(key) * 56, y = 182 + (int)search_key_row(key) * 50;
        int width = wide ? 110 : 54;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        ckt_case(shown, sizeof(shown),
                 wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE] : letter, 0);
        ckt_panel(x, y, width, 48, 14, lit ? 5 : 3, lit ? CKT_GOLD : CKT_PAPER, CKT_INK);
        ckt_line(wide ? CKT_S : CKT_M, x + width / 2, y + 24 - ckt_cap[wide ? CKT_S : CKT_M] / 2,
                 shown, (u32)string_length(shown), width - 8, CKT_INK);
    }
}

/* A game's or a system's emulator and power. A grown-up's page. */
static void ckt_choices(void) {
    for (u32 row = 0U; row < current_count(); row++) {
        int y = 76 + (int)row * 146, lit = row == selection;
        char head[32], value[64];
        ckt_case(head, sizeof(head), menu_word[row ? WORD_POWER : WORD_EMULATOR], 0);
        ckt_case(value, sizeof(value), row ? choices_power_text() : choices_core_text(), 0);
        ckt_panel(110, y, 500, 132, 30, lit ? 7 : 4, lit ? 0xffeab0U : CKT_PAPER, CKT_INK);
        ckt_line(CKT_S, 360, y + 18, head, (u32)string_length(head), 440, CKT_SOFT);
        ckt_words(value, 360, y + 82, 380, 80, CKT_L, CKT_XS, CKT_INK);
        if (row || choices.emulators)
            for (int k = 0; k < 14; k++) {
                ckt_box(134 + k, y + 82 - k, 1, k * 2 + 1, CKT_INK);
                ckt_box(586 - k, y + 82 - k, 1, k * 2 + 1, CKT_INK);
            }
    }
}

static void ckt_compose(void) {
    ckt_sky(ckt_root());
    ckt_top();
    if (view == VIEW_SEARCH) ckt_typing();
    else if (view == VIEW_CHOICES) ckt_choices();
    else ckt_cards();
    ckt_note();
    if (view != VIEW_SEARCH) ckt_keys();
    else if (selected_action()) {
        char word[24];
        ckt_case(word, sizeof(word), selected_action(), 0);
        ckt_key(203, 457, "A", CKT_GREEN);
        (void)ckt_text(CKT_S, 230, 457 - ckt_cap[CKT_S] / 2, word, (u32)string_length(word), CKT_INK);
    }
    /* Last, in front of everything. */
    if (view != VIEW_SEARCH) ckt_sprite_draw(CKT_BIRD(ckt_pose), CKT_BIRD_X, CKT_BIRD_Y);
}

/* ---- on to the screen ---- */

/* Only the bands of the rectangle that differ from what the screen shows. */
static __attribute__((noinline)) void ckt_flush(int y0, int y1) {
    for (int band = y0 / CKT_BAND; band * CKT_BAND < y1; band++) {
        const u64 *from = (const u64 *)(ckt_back + band * CKT_BAND * CKT_WIDE);
        u64 sum = 1469598103934665603ULL;
        /* Exactly the same ordered FNV recurrence, four words per loop. */
        for (u32 i = 0U; i < CKT_BAND * CKT_WIDE / 2U; i += 4U) {
            sum = (sum ^ from[i]) * 1099511628211ULL;
            sum = (sum ^ from[i + 1U]) * 1099511628211ULL;
            sum = (sum ^ from[i + 2U]) * 1099511628211ULL;
            sum = (sum ^ from[i + 3U]) * 1099511628211ULL;
        }
        u32 short_sum = (u32)(sum ^ sum >> 32) | 1U;
        if (short_sum == ckt_shown[band]) continue;
        ckt_shown[band] = short_sum;
        volatile xrgb_quad *to = (volatile xrgb_quad *)(fb + (u64)(band * CKT_BAND) * RG34XX_FB_STRIDE);
        const xrgb_quad *quads = (const xrgb_quad *)from;
        for (u32 i = 0U; i < CKT_BAND * CKT_WIDE / 4U; i += 2U) {
            to[i] = quads[i];
            to[i + 1U] = quads[i + 1U];
        }
        BIRD_PROFILE_RECTANGLE(0, band * CKT_BAND, CKT_WIDE, CKT_BAND);
    }
    framebuffer_barrier();
}

/* Draws one part of the screen again, or all of it. */
static void ckt_draw(int x0, int y0, int x1, int y1) {
    ckt_clip = (struct ckt_rect){x0, y0, x1, y1};
    ckt_compose();
    ckt_flush(y0, y1);
    ckt_clip = (struct ckt_rect){0, 0, CKT_WIDE, CKT_HIGH};
}

static void ckt_redraw(void) { ckt_draw(0, 0, CKT_WIDE, CKT_HIGH); }

static void ckt_pose_for(u8 pose) {
    ckt_pose = pose;
    ckt_said = 1U;
    /* It goes back to rest by itself only where a look may move. */
    ckt_rest_at = pose != CKT_P_IDLE && look_may_animate() ? boot_ms() + CKT_REST_MS : 0U;
}

/* What the menu did since the last frame: the bird looks that way, and the
 * cards come in from there. */
static void ckt_moved(void) {
    u32 place = view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    u32 count = current_count();
    if (ckt_was.known) {
        if (view == ckt_was.view && menu_page == ckt_was.page && place == ckt_was.place) {
            if (selection != ckt_was.selection && view != VIEW_SEARCH && view != VIEW_CHOICES) {
                int forward = selection > ckt_was.selection;
                /* Over the end of the list to the other one. */
                if ((forward ? selection - ckt_was.selection : ckt_was.selection - selection) + 1U == count &&
                    count > 2U)
                    forward = !forward;
                if (!ckt_said) ckt_pose_for(forward ? CKT_P_RIGHT : CKT_P_LEFT);
                ckt_slide = look_may_animate() ? (forward ? 64 : -64) : 0;
            }
        } else if (ckt_code == BTN_SOUTH) {
            if (!ckt_said) ckt_pose_for(CKT_P_WAVE);
            ckt_slide = look_may_animate() ? -64 : 0;
        } else if (ckt_code == BTN_WEST) {
            ckt_slide = 0;
        } else {
            if (!ckt_said) ckt_pose_for(CKT_P_CHEER);
            ckt_slide = look_may_animate() ? 64 : 0;
        }
        if (ckt_slide) ckt_step_ms = boot_ms() + CKT_STEP_MS;
    }
    ckt_was.view = view;
    ckt_was.page = menu_page;
    ckt_was.selection = selection;
    ckt_was.place = place;
    ckt_was.known = 1U;
    ckt_said = 0U;
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    ckt_moved();
    ckt_redraw();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before the buttons work: the sky and the bird, and no card to press. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd < 0) {
        ckt_sky(MENU_NODE_PLAY);
        ckt_sprite_draw(CKT_BIRD(CKT_P_IDLE), CKT_BIRD_X, CKT_BIRD_Y);
        ckt_flush(0, CKT_HIGH);
    }
    pending_render_invalid = 0U;
    return 1;
}

/* The bird alone: what a press shows before the menu has done anything, and its
 * going back to rest. */
static void ckt_bird_now(void) {
    ckt_draw(CKT_BIRD_X, CKT_BIRD_Y, CKT_BIRD_X + CKT_BIRD_W, CKT_BIRD_Y + CKT_BIRD_H);
}

/* Every press is seen by the bird first. The menu still does what it does; the
 * buttons that do nothing here are the bird's own tricks. */
static int look_press(u32 code, int *redraw) {
    u8 pose = CKT_P_IDLE;
    char sound = 0;
    *redraw = 0;
    ckt_code = code;
    ckt_said = 0U;
    switch (code) {
    case BTN_EAST:
        pose = selected_action() ? CKT_P_CHEER : CKT_P_PUZZLED;
        if (!selected_action()) sound = 'e';
        break;
    case BTN_SOUTH:
        pose = view == VIEW_MENU && !menu_page ? CKT_P_PEEK : CKT_P_WAVE;
        break;
    case BTN_NORTH:
        if (view == VIEW_ADD) pose = CKT_P_WAVE;
        else if (selected_can_be_favorite()) pose = CKT_P_LOVE, sound = '1';
        else pose = CKT_P_PUZZLED, sound = 'e';
        break;
    case BTN_WEST:
        if (random_scope() != RANDOM_NONE) pose = ckt_pose == CKT_P_SPIN ? CKT_P_SPIN2 : CKT_P_SPIN, sound = '2';
        else pose = CKT_P_PUZZLED, sound = 'e';
        break;
    case BTN_SELECT:
        pose = ckt_pose == CKT_P_PEEK ? CKT_P_BOO : CKT_P_PEEK;
        sound = '3';
        break;
    default:
        return 0;
    }
    ckt_pose_for(pose);
    if (sound) chime(sound);
    ckt_bird_now();
    return 0;
}

/* L1, R1, L2 and R2 where they move nothing are two more tricks. The launcher
 * hands such a press to no other hook, and every press keeps its own meaning. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u8 pose = CKT_P_IDLE;
    char sound = 0;
    (void)direction, (void)steps;
    if ((code == H700_BTN_TL || code == H700_BTN_TR) && !view_has_pages())
        pose = ckt_pose == CKT_P_SPIN ? CKT_P_SPIN2 : CKT_P_SPIN, sound = '2';
    else if ((code == H700_BTN_TL2 || code == H700_BTN_TR2) && view != VIEW_GAMES &&
             view != VIEW_MEDIA_ENTRIES)
        pose = CKT_P_SING, sound = '4';
    if (sound) {
        ckt_pose_for(pose);
        ckt_said = 0U; /* nothing follows that would read it */
        chime(sound);
        ckt_bird_now();
    }
    return 0;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due = ~(u64)0, wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (ckt_slide) due = ckt_step_ms;
    if (ckt_rest_at && ckt_rest_at < due) due = ckt_rest_at;
    if (!ckt_slide && ckt_was.known && look_about_due()) return 0U;
    if (due == ~(u64)0) return timeout_ms;
    wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int all = 0, bird = 0, cards = 0;
    if (look_hold_over(now)) all = 1; /* game pictures may be read now */
    if (ckt_slide && now >= ckt_step_ms) {
        ckt_slide = ckt_slide / 3;
        if (ckt_slide > -4 && ckt_slide < 4) ckt_slide = 0;
        ckt_step_ms = now + CKT_STEP_MS;
        cards = 1;
    }
    if (ckt_rest_at && now >= ckt_rest_at) {
        ckt_rest_at = 0U;
        ckt_pose = CKT_P_IDLE;
        bird = 1;
    }
    if (!ckt_was.known) return;
    /* A game's details, once the cards stand still. */
    if (!ckt_slide && look_about_due()) look_read_about(), all = 1;
    if (all) {
        ckt_redraw();
        return;
    }
    /* The cards' band, which the bird stands partly in. */
    if (cards) ckt_draw(0, 34, CKT_WIDE, 384);
    if (bird) ckt_bird_now();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A sun for brightness: there is no such icon among the sprites. */
static void ckt_sun(int x, int y, int r) {
    static const signed char ray[8][2] = {{10, 0}, {7, 7}, {0, 10}, {-7, 7},
                                          {-10, 0}, {-7, -7}, {0, -10}, {7, -7}};
    for (u32 i = 0U; i < 8U; i++)
        ckt_ellipse(x + ray[i][0] * r / 10, y + ray[i][1] * r / 10, r / 6, r / 6, CKT_GOLD);
    ckt_ellipse(x, y, r / 2 + 3, r / 2 + 3, CKT_INK);
    ckt_ellipse(x, y, r / 2, r / 2, CKT_GOLD);
}

/* One big card a row, each with a picture and a word. The chosen one is gold. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int row_h = v->count > 5U ? 66 : v->count > 3U ? 80 : 112, icon = row_h - 14;
    int h = v->count * row_h + 68, x0 = 176, x1 = 604, top = (CKT_HIGH - h) / 2;
    char text[48];
    ckt_panel(x0, top, x1 - x0, h, 30, 5, CKT_PAPER, CKT_INK);
    for (u32 row = 0U; row < v->count; row++) {
        int y = top + 14 + (int)row * row_h, cy = y + row_h / 2 - 3, cx = x0 + 70;
        int lit = row == v->at;
        ckt_panel(x0 + 14, y, x1 - x0 - 28, row_h - 6, 22, lit ? 6 : 3,
                  lit ? CKT_GOLD : 0xffeab0U, CKT_INK);
        u32 what = v->what[row];
        if (what == QUICK_BRIGHTNESS) {
            ckt_sun(cx, cy, icon / 2 - 4);
        } else if (what == QUICK_VOLUME) {
            /* A speaker: its box, its cone and two waves. */
            ckt_panel(cx - 18, cy - 9, 12, 18, 3, 3, CKT_GOLD, CKT_INK);
            ckt_panel(cx - 8, cy - 18, 12, 36, 4, 3, CKT_GOLD, CKT_INK);
            ckt_panel(cx + 9, cy - 9, 6, 18, 2, 2, CKT_INK, CKT_INK);
            ckt_panel(cx + 19, cy - 15, 6, 30, 2, 2, CKT_INK, CKT_INK);
        } else if (what == QUICK_RANDOM) {
            ckt_friend("?", cx, cy, icon);
        } else {
            u32 sprite = what == MENU_NODE_PLAY_SEARCH ? CKT_I_SEARCH
                         : what == MENU_NODE_MANAGE_NETWORK_WIFI ? CKT_I_WIFI
                         : what == MENU_NODE_MANAGE ? CKT_I_MANAGE : CKT_I_SLEEP;
            ckt_sprite_draw(CKT_ICON(sprite, 0), cx - CKT_ICON_SMALL / 2, cy - CKT_ICON_SMALL / 2);
        }
        ckt_case(text, sizeof(text), v->label[row], 0);
        int value = what == QUICK_BRIGHTNESS || what == QUICK_VOLUME;
        ckt_words(text, value ? x0 + 222 : x0 + 260, cy, value ? 160 : 270, row_h - 16,
                  row_h > 80 ? CKT_L : CKT_M, CKT_XS, CKT_INK);
        if (value) ckt_words(v->value, x1 - 66, cy, 90, row_h - 16, CKT_M, CKT_XS, CKT_INK);
    }
    int y = top + h - 30, x = x0 + 34;
    const char *word[2] = {v->open, v->back};
    for (u32 i = 0U; i < 2U; i++) {
        ckt_key(x, y, i ? "B" : "A", i ? CKT_CORAL : CKT_GREEN);
        ckt_case(text, sizeof(text), word[i], 0);
        u32 length = (u32)string_length(text);
        (void)ckt_text(CKT_S, x + 26, y - ckt_cap[CKT_S] / 2, text, length, CKT_INK);
        x += 66 + ckt_width(CKT_S, text, length);
    }
    struct quick_rect at = {x0, top, x1, top + h};
    quick_swap(ckt_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
/* Evening, the bird waving, one short word. */
static void look_goodbye(void) {
    ckt_clip = (struct ckt_rect){0, 0, CKT_WIDE, CKT_HIGH};
    ckt_sky(MENU_NODE_QUIT);
    ckt_sprite_draw(CKT_BIRD(CKT_P_WAVE), (CKT_WIDE - CKT_BIRD_W) / 2, 214);
    ckt_panel(230, 70, 260, 108, 40, 5, CKT_PAPER, CKT_INK);
    /* The word this look already says for Quit, in the person's language. */
    char word[24];
    ckt_case(word, sizeof(word) - 1U, ckt_easy(MENU_NODE_QUIT, menu_node[MENU_NODE_QUIT].label), 0);
    u32 length = (u32)string_length(word);
    word[length++] = '!';
    ckt_line(CKT_XL, 360, 114 - ckt_cap[CKT_XL] / 2, word, length, 230, CKT_INK);
    ckt_flush(0, CKT_HIGH);
}
#endif
