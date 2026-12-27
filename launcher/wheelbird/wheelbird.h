/* SPDX-License-Identifier: GPL-2.0-or-later */
/* wheelbird: a theme for the menu (apps/wheelbird/README.md). Plain lists that
 * slide left and right, a split screen with pictures beside the short ones, and
 * a shelf of covers for games. Built only with its own flag; without it the
 * launcher is byte for byte what it was.
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches. This file decides what they look like and what left,
 * right and B mean. Part of bird-launcher.c, which includes it after
 * bird-menu-extras.h.
 *
 * The screen is kept in memory. A change redraws only the rows, title, bar or
 * panel that look different than what is there, and copies only those. */

#include "assets.generated.h"

#define WW 720
#define WH 480
#define WB_TITLE 48
#define WB_ROW 48
#define WB_ROWS 9
#define WB_HALF 360
#define WB_SLIDE_FRAME_MS 16U
#ifndef WB_SLIDE_MS
#define WB_SLIDE_MS 220U
#endif
#ifndef WB_PAN_MS
#define WB_PAN_MS 60000U    /* the pictures drift this long after a press; 0: still */
#endif
#ifndef WB_PAN_FRAME_MS
#define WB_PAN_FRAME_MS 66U
#endif
#define WB_REST_MS 120U     /* a list being scrolled loads nothing */
#define WB_LETTER_MS 700U
#define WB_COVER 240        /* the middle cover's longer side */
#define WB_FLOOR 316        /* where the covers stand */
#define WB_SIDE 5           /* covers shown at each side */
#define WB_SLOTS (2 * WB_SIDE + 3)
#define WB_COVER_MS 260U
#define WB_FBIO_WAIT_VSYNC 0x40044620UL

#define WB_INK 0x000000U
#define WB_WHITE 0xffffffU
#define WB_LIT 0xfffffeU /* white letters on the chosen bar, in every theme */
#define WB_GREY 0x7a7a7aU

static u32 wb_back[WW * WH] __attribute__((aligned(4096)));
static u32 wb_old[WW * WH] __attribute__((aligned(4096)));
static int wb_left, wb_right = WW, wb_top, wb_bottom = WH; /* what may be drawn */
static u32 *wb_to = wb_back;
static int wb_stride = WW;

/* What the screen holds, part by part, so that only a changed part is drawn. */
static struct {
    u32 place;               /* which list and how it is laid out */
    int depth;
    u64 rows[WB_ROWS], title, bar, panel;
} wb_shown;
static u8 wb_drawn;          /* there is a frame on the screen */
static u32 wb_first;         /* the top row of the list */
static u64 wb_input_ms, wb_slide_started, wb_next_ms, wb_rest_ms, wb_letter_until;
static int wb_slide_direction;
static u32 wb_pan_ms;        /* the panel's own clock, which stops with it */
static u64 wb_pan_last, wb_pan_next;
static char wb_letter;
static u32 wb_selected;
static char wb_shelf_title[128];

/* The panel's picture. */
static u32 wb_panel_want = ITEM_NONE, wb_panel_item = ITEM_NONE;
static u32 wb_panel_w, wb_panel_h;
static u32 wb_panel_pixels[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];

/* The shelf of covers. */
static u8 wb_covers;         /* games are shown as covers */
static u32 wb_cover_at_view; /* the list the covers belong to */
static struct wb_slot {
    u32 item;
    u16 width, height;
    u8 loaded;               /* the card has been asked */
    u32 pixels[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
} __attribute__((aligned(4096))) wb_slot[WB_SLOTS]; /* whole pages, given back after use */
static u8 wb_slots_used;
static int wb_cover_from, wb_cover_to; /* rows, in 1/256 */
static u64 wb_cover_started, wb_flip_started;

static void move_selection(int direction, u32 steps);
static const char *item_name(u32 item);
static u32 item_on_row(u32 row);
static u32 current_count(void);
static const char *selected_note(void);

/* ---- pixels ---- */

static inline u32 wb_mix(u32 under, u32 over, u32 share) {
    u32 keep = 256U - share;
    u32 rb = ((under & 0xff00ffU) * keep + (over & 0xff00ffU) * share) >> 8;
    u32 g = ((under & 0x00ff00U) * keep + (over & 0x00ff00U) * share) >> 8;
    return (rb & 0xff00ffU) | (g & 0x00ff00U);
}

/* The colors the person chose (Settings > Appearance > Theme): 0 the player in
 * silver as drawn, 1 the same in black, 2 black with a red bar. Greys change
 * places, light for dark; blues stay or turn red; covers keep their own. */
static u32 wb_toned(u32 c) {
    u32 r = c >> 16 & 255U, g = c >> 8 & 255U, b = c & 255U;
    u32 high = r > g ? r : g, low = r < g ? r : g;
    if (!look_theme || c == WB_LIT) return c;
    high = b > high ? b : high, low = b < low ? b : low;
    if (high - low < 32U)
        return (236U - r * 216U / 255U) << 16 | (236U - g * 216U / 255U) << 8 |
               (236U - b * 216U / 255U);
    if (look_theme == 2U && b == high && high - low >= 64U) return b << 16 | (g / 3U) << 8 | (r + b) / 4U;
    return c;
}

static int wb_clip(int *x, int *y, int *x2, int *y2) {
    if (*x < wb_left) *x = wb_left;
    if (*y < wb_top) *y = wb_top;
    if (*x2 > wb_right) *x2 = wb_right;
    if (*y2 > wb_bottom) *y2 = wb_bottom;
    return *x < *x2 && *y < *y2;
}

static void wb_fill(int x, int y, int width, int height, u32 tone) {
    int x2 = x + width, y2 = y + height;
    if (!wb_clip(&x, &y, &x2, &y2)) return;
    tone = wb_toned(tone);
    for (int row = y; row < y2; row++)
        for (int column = x; column < x2; column++) wb_to[row * wb_stride + column] = tone;
}

/* Top to bottom from one tone to another. */
static void wb_shade(int x, int y, int width, int height, u32 top, u32 bottom) {
    for (int row = 0; row < height; row++)
        wb_fill(x, y + row, width, 1, wb_mix(top, bottom, (u32)row * 256U / (u32)height));
}

static void wb_mask(int x, int y, const u8 *mask, int width, int height, int stride,
                    u32 tone, u32 alpha) {
    int left = x, top = y, x2 = x + width, y2 = y + height;
    if (!wb_clip(&left, &top, &x2, &y2)) return;
    tone = wb_toned(tone);
    for (int row = top; row < y2; row++) {
        const u8 *in = mask + (row - y) * stride - x;
        u32 *out = wb_to + row * wb_stride;
        for (int column = left; column < x2; column++) {
            u32 a = in[column];
            if (a) out[column] = wb_mix(out[column], tone, (a + (a >> 7)) * alpha >> 8);
        }
    }
}

/* One of the big icons at any size. */
static void wb_icon(int cx, int cy, u32 icon, int size, u32 tone) {
    const u8 *mask = wb_icons + icon * (WB_ICON * WB_ICON);
    int x = cx - size / 2, y = cy - size / 2;
    int left = x, top = y, x2 = x + size, y2 = y + size;
    u32 step = ((u32)WB_ICON << 16) / (u32)size;
    if (!wb_clip(&left, &top, &x2, &y2)) return;
    tone = wb_toned(tone);
    for (int row = top; row < y2; row++) {
        u32 v = (u32)(row - y) * step, fy = v >> 8 & 255U;
        const u8 *upper = mask + (v >> 16) * WB_ICON;
        const u8 *lower = (v >> 16) + 1U < WB_ICON ? upper + WB_ICON : upper;
        for (int column = left; column < x2; column++) {
            u32 u = (u32)(column - x) * step, fx = u >> 8 & 255U, x0 = u >> 16;
            u32 x1 = x0 + 1U < WB_ICON ? x0 + 1U : x0;
            u32 a = ((upper[x0] * (256U - fx) + upper[x1] * fx) * (256U - fy) +
                     (lower[x0] * (256U - fx) + lower[x1] * fx) * fy) >> 16;
            if (a) wb_to[row * wb_stride + column] = wb_mix(wb_to[row * wb_stride + column], tone, a);
        }
    }
}

static void wb_triangle(int x, int y, int height, u32 tone) { /* points right */
    for (int i = 0; i < height; i++) {
        int half = height / 2, far = i < half ? i : height - 1 - i;
        wb_fill(x, y + i, far + 1, 1, tone);
    }
}

static void wb_chevron(int x, int y, u32 tone, int back) {
    for (int i = 0; i < 16; i++) {
        int step = i < 8 ? i : 15 - i;
        wb_fill(x + (back ? 7 - step : step), y - 8 + i, 4, 1, tone);
    }
}

/* ---- letters ---- */

struct wb_font {
    const struct wb_glyph *glyphs;
    const u8 *bits;
    int middle, old_scale;
};
static const struct wb_font wb_big = {wb_big_glyphs, wb_big_bits, WB_BIG_MIDDLE, 3};
static const struct wb_font wb_small = {wb_small_glyphs, wb_small_bits, WB_SMALL_MIDDLE, 2};

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know. */
static int wb_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static u32 wb_utf8(const char **text) {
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

static const struct wb_glyph *wb_next_glyph(const struct wb_font *font, const char **text) {
    u32 code = wb_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int wb_width(const struct wb_font *font, const char *text) {
    int width = 0;
    if (wb_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += wb_next_glyph(font, &text)->advance;
    return width;
}

/* Draws from x, the middle of the letters at y; cuts with three dots what would
 * pass limit. Returns where it ended. */
static int wb_text(const struct wb_font *font, int x, int y, const char *text, u32 tone,
                   int limit) {
    int top = y - font->middle, end = x + limit, pen = x, cut;
    if (wb_coded(text)) {
        /* The menu's own letters, drawn into the kept screen. */
        volatile u8 *display = fb;
        if (wb_to != wb_back || y - 4 * font->old_scale < wb_top || y + 4 * font->old_scale >= wb_bottom ||
            x < wb_left || x >= wb_right)
            return x;
        fb = (volatile u8 *)wb_back;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, wb_toned(tone),
                          (u32)(limit / (6 * font->old_scale)));
        fb = display;
        return x + wb_width(font, text);
    }
    text = look_said(text);
    cut = wb_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct wb_glyph *g = wb_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        wb_mask(pen + g->left, top + g->top, font->bits + g->at, g->width, g->height, g->width,
                tone, 256U);
        pen += g->advance;
    }
    if (cut) pen = wb_text(font, pen, y, "...", tone, limit);
    return pen;
}

static void wb_centred(const struct wb_font *font, int cx, int y, const char *text, u32 tone,
                       int limit) {
    int width = wb_width(font, text);
    if (width > limit) width = limit;
    (void)wb_text(font, cx - width / 2, y, text, tone, limit);
}

/* The menu's words are capitals; here they are written as a title is, or as a
 * sentence for a note. */
static const char *wb_case(const char *label, char *out, u32 size, int sentence) {
    static const char kept[][2][12] = {
        {"Ram", "RAM"}, {"Wi-fi", "Wi-Fi"}, {"Portmaster", "PortMaster"}, {"Usb", "USB"},
        {"Hdmi", "HDMI"}, {"Rgb", "RGB"}, {"Sd", "SD"},
    };
    u32 length = 0U;
    int first = 1;
    if (wb_coded(label)) return label;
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
            if (kept[i][0][n] || (at && out[at - 1U] != ' ') || (out[at + n] && out[at + n] != ' '))
                continue;
            for (u32 j = 0U; j < n; j++) out[at + j] = kept[i][1][j];
        }
    return out;
}

/* A game's or a song's name. The library keeps names in capitals; names that
 * already have small letters are left as they are. */
static const char *wb_name(const char *name, char *out, u32 size) {
    u32 length = 0U, word = 0U;
    if (wb_coded(name)) return name;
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

static const char *wb_title_of(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    if (!name) return "";
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return wb_case(name, out, size, 0);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        for (const char *at = name; *at; at++) /* "GAME BOY" is words, "SNES" is not */
            if (*at == ' ') return wb_name(name, out, size);
        return name;
    }
    return wb_name(name, out, size);
}

/* ---- pictures ---- */

static int wb_has_pictures(void) {
    /* look_may_animate(): the card is open (and, in the other build, the apps are). */
    return look_may_animate() && pictures_installed && pictures_mode < PICTURES_OFF;
}

/* A game's large picture into `to`. 0: it has none. */
static int wb_load(u32 item, u32 *to, u32 *width, u32 *height) {
    u32 w, h;
    if (!wb_has_pictures() || item >= ITEM_MEDIA ||
        !look_read_picture(item, 0, picture_blocks, &w, &h))
        return 0;
    art_draw(to, w, picture_blocks, w, h);
    *width = w;
    *height = h;
    return 1;
}

/* A game that stands for this row: itself, or a system's first one. */
static u32 wb_game_of(u32 item) {
    u32 system;
    if (item < ITEM_MEDIA) return item;
    /* Beside Play and Recent: the game played last. */
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const char *key = menu_node[item & ITEM_INDEX].key;
        if (key && recent_shown() && recent_items[0] < ITEM_MEDIA &&
            (string_starts_with(key, "menu-recent") || (string_starts_with(key, "menu-play") && !key[9])))
            return recent_items[0];
    }
    if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) return ITEM_NONE;
    system = item & ITEM_INDEX;
    if (system >= catalog.system_count || !catalog_system_entry_count(system)) return ITEM_NONE;
    return catalog_system_first(system);
}

/* ---- what stands where ---- */

static u32 wb_key_icon(const char *key) {
    static const struct { const char *start; u8 icon; } table[] = {
        {"menu-play-search", WI_SEARCH}, {"menu-play", WI_PLAY}, {"menu-listen", WI_LISTEN},
        {"menu-read", WI_READ}, {"menu-watch", WI_WATCH}, {"menu-create", WI_CREATE},
        {"menu-tools", WI_TOOLS}, {"menu-recent", WI_RECENT}, {"menu-manage", WI_MANAGE},
        {"menu-quit", WI_QUIT}, {"menu-favorites", WI_STAR},
    };
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].start)) return table[i].icon;
    return WI_STAR;
}

static u32 wb_item_icon(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return WI_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? WI_LISTEN
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? WI_READ : WI_WATCH;
    }
    if (item < ITEM_SYSTEM) return wb_key_icon(menu_node[index].key);
    if (item < ITEM_CATEGORY) return WI_CARD;
    return WI_STAR;
}

static int wb_game_view(void) {
    return view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
           view == VIEW_COLLECTION;
}

/* A setting's or a fact's value, and the row's name without it. */
static const char *wb_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    text += string_length(node->label) < string_length(text) ? string_length(node->label) : 0U;
    while (*text == ' ') text++;
    *name = node->label;
    return text;
}

/* Short menus share the screen with pictures; a page of settings and every
 * list of games or files has all of it. */
static int wb_split(void) {
    if (view == VIEW_SYSTEMS || view == VIEW_MEDIA_CATEGORIES) return 1;
    if (view != VIEW_MENU) return 0;
    for (u32 row = 0U; row < menu_row_count; row++) {
        u32 kind = menu_node[menu_row[row]].kind;
        if (kind == MENU_KIND_SETTING || kind == MENU_KIND_INFO) return 0;
    }
    return 1;
}

static u32 wb_place(void) {
    u32 place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
                : view == VIEW_MEDIA_ENTRIES ? active_media_category
                : view == VIEW_MEDIA_CATEGORIES ? media_section : 0U;
    return view << 24 | place << 2 | (u32)wb_covers << 1 | (u32)wb_split();
}

/* How deep the list is, to know which way to slide. */
static int wb_depth(void) {
    u32 at = view == VIEW_MENU ? menu_page : view_node();
    int depth = 0;
    while (at) at = menu_parent(at), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    if (view == VIEW_ADD || view == VIEW_CHOICES) depth += 8;
    return depth;
}

static const char *wb_header(char *out, u32 size) {
    u32 node;
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return wb_title_of(ITEM_SYSTEM | active_system, out, size);
    if (view == VIEW_MEDIA_ENTRIES)
        return wb_title_of(ITEM_CATEGORY | active_media_category, out, size);
    if (view == VIEW_COLLECTION) return wb_name(open_name, out, size);
    if (view == VIEW_ADD) return "Add to";
    node = view == VIEW_MENU ? menu_page : view_node();
    return wb_case(menu_node[node].label, out, size, 0);
}

/* What the bottom bar says: a question, a note or what is queued. */
static int wb_bar(char *out, u32 size) {
    char words[96];
    const char *note;
    u32 length = 0U;
    out[0] = 0;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        length = append_text(out, 0U, "A ");
        length = append_text(out, length, wb_case(menu_word[WORD_REPLACE], words, sizeof(words), 1));
        length = append_text(out, length, "    B ");
        (void)append_text(out, length, wb_case(menu_word[WORD_KEEP], words, sizeof(words), 1));
        return 1;
    }
    note = selected_note();
    if (note) {
        note = wb_case(note, words, sizeof(words), 1);
        while (note[length] && length + 1U < size) out[length] = note[length], length++;
        out[length] = 0;
        return 1;
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *name = pending_launch_name(&pending_launch);
        length = append_text(out, 0U, wb_case(menu_word[WORD_QUEUED], words, sizeof(words), 1));
        out[length++] = ' ';
        while (*name && length + 1U < size) out[length++] = *name++;
        out[length] = 0;
        return 1;
    }
    return 0;
}

/* ---- the title bar, the list and the panel ---- */

BAR_PUT(wheelbird_mark_put, { if (x >= wb_left && x < wb_right && y >= wb_top && y < wb_bottom) wb_to[y * wb_stride + x] = wb_mix(wb_to[y * wb_stride + x], colour, share); })

static void wb_title_bar(void) {
    char title[64];
    int right = WW - 12;
    wb_shade(0, 0, WW, WB_TITLE - 1, 0xfbfbfbU, 0xb9bcc0U);
    wb_fill(0, WB_TITLE - 1, WW, 1, 0x7c7f83U);
    const char *head = wb_header(title, sizeof(title));
    if (wb_covers && view == VIEW_CHOICES) head = wb_shelf_title; /* the list is still behind */
    else if (wb_covers) (void)append_text(wb_shelf_title, 0U, head);
    wb_centred(&wb_big, WW / 2, WB_TITLE / 2, head, WB_INK, 440);
    if (pending_launch.kind != PENDING_LAUNCH_NONE) wb_triangle(16, 14, 20, 0x2378d8U);
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery_percent() && !bar_battery_icon()) {
        char percent[8];
        u32 n = append_number(percent, 0U, (u32)battery_percent);
        percent[n++] = '%';
        percent[n] = 0;
        right -= 72;
        wb_centred(&wb_big, right + 36, WB_TITLE / 2, percent, WB_INK, 72);
    } else if (battery_percent >= 0 && battery_percent <= 100 && bar_battery_icon()) {
        u32 fill = charging_state == 1 || battery_percent > 20 ? 0x5cc43cU : 0xd8402cU;
        right -= 44;
        wb_fill(right, 14, 38, 20, 0x55585cU);
        wb_fill(right + 38, 19, 4, 10, 0x55585cU);
        wb_fill(right + 2, 16, 34, 16, WB_WHITE);
        wb_fill(right + 3, 17, battery_percent * 32 / 100, 14, fill);
        if (charging_state == 1) /* a bolt */
            for (int i = 0; i < 7; i++) {
                wb_fill(right + 21 - i, 16 + i, 4, 1, WB_INK);
                wb_fill(right + 18 - i + 3, 24 + i, 4, 1, WB_INK);
            }
        /* wheelbird shows no percent beside its battery: "both" adds it. */
        if (bar_battery_percent()) {
            char percent[8];
            u32 n = append_number(percent, 0U, (u32)battery_percent);
            percent[n++] = '%';
            percent[n] = 0;
            right -= 74;
            wb_centred(&wb_big, right + 36, WB_TITLE / 2, percent, WB_INK, 72);
        }
    }
    right = draw_bar_smooth(wheelbird_mark_put, right - 8, 15, 0x55585cU, BAR_LARGE);
    if (wb_game_view() && !wb_covers && current_count()) { /* covers are at the right */
        right -= 40;
        wb_fill(right, 18, 6, 13, 0x6a6d72U);
        wb_fill(right + 8, 14, 14, 20, 0x3a3d42U);
        wb_fill(right + 24, 18, 6, 13, 0x6a6d72U);
    }
}

static void wb_scrollbar(int width, u32 count) {
    int track = WB_ROWS * WB_ROW, thumb, at;
    if (count <= WB_ROWS) return;
    thumb = (int)((u64)track * WB_ROWS / count);
    if (thumb < 24) thumb = 24;
    at = (int)((u64)(track - thumb) * wb_first / (count - WB_ROWS));
    wb_fill(width - 10, WB_TITLE, 10, track, 0xe2e2e4U);
    wb_fill(width - 10, WB_TITLE, 1, track, 0xbcbcc0U);
    wb_fill(width - 8, WB_TITLE + at + 2, 6, thumb - 4, 0x6d7076U);
}

static void wb_row(int slot, int width) {
    int y = WB_TITLE + slot * WB_ROW, mid = y + WB_ROW / 2;
    u32 count = current_count(), row = wb_first + (u32)slot, item;
    int lit = row == selection, x = 16, end, muted, leads;
    char title[96];
    const char *name, *value;
    u32 ink = lit ? WB_LIT : WB_INK, faint = lit ? WB_LIT : WB_GREY;
    wb_fill(0, y, width, WB_ROW, WB_WHITE);
    if (row >= count) {
        if (!count && !slot && view != VIEW_MENU)
            (void)wb_text(&wb_big, x, mid, menu_word[WORD_LOADING], WB_GREY, width - 32);
        return;
    }
    if (lit) look_chosen(y, y + WB_ROW);
    if (lit) wb_shade(0, y, width, WB_ROW, 0x68b4f8U, 0x1560ccU);
    end = width - (count > WB_ROWS ? 22 : 12);
    item = item_on_row(row);
    name = item_name(item);
    if (!name) return;
    muted = view == VIEW_MENU && row_is_muted(row);
    if (muted) ink = faint = lit ? 0xd4e6fbU : 0xb4b4b4U;
    value = wb_value(item, &name);
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = wb_case(name, title, sizeof(title), 0);
    else name = wb_title_of(item, title, sizeof(title));
    leads = item >= ITEM_SYSTEM ||
            (item >= ITEM_NODE && (menu_node[item & ITEM_INDEX].kind == MENU_KIND_PAGE ||
                                   menu_node[item & ITEM_INDEX].kind == MENU_KIND_LIST));
    if (value) {
        char words[64];
        const char *shown = wb_case(value, words, sizeof(words), 0);
        int setting = view == VIEW_MENU && menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING;
        int room = wb_width(&wb_big, shown);
        if (room > width / 2) room = width / 2;
        end -= setting && lit ? 20 : 0;
        end -= room;
        (void)wb_text(&wb_big, end, mid, shown, faint, room + 4);
        if (setting && lit) {
            wb_chevron(end - 18, mid, faint, 1);
            wb_chevron(end + room + 10, mid, faint, 0);
            end -= 22;
        }
        end -= 16;
    } else if (leads) {
        end -= 14;
        wb_chevron(end, mid, faint, 0);
        end -= 10;
    } else if (view != VIEW_FAVORITES && is_item_favorite(item)) {
        end -= 26;
        wb_icon(end + 13, mid, WI_STAR, 22, faint);
    } else if (view == VIEW_ADD && add_row_is_member(row)) {
        end -= 26;
        wb_icon(end + 13, mid, WI_STAR, 22, faint);
    }
    /* The lit game's details, small, where its name leaves room. */
    struct look_lines told;
    if (lit && !value && !leads && view != VIEW_ADD && look_lines(&told, in_small)) {
        char line[120];
        int free = end - x - wb_width(&wb_big, name) - 32;
        const char *fits = join_facts(line, sizeof(line), told.who, " - ", told.what);
        if (wb_width(&wb_small, fits) > free) fits = told.who;
        int wide = wb_width(&wb_small, fits);
        if (wide <= free) {
            end -= wide;
            (void)wb_text(&wb_small, end, mid, fits, faint, wide + 4);
            end -= 24;
        }
    }
    (void)wb_text(&wb_big, x, mid, name, ink, end - x);
}

static void wb_note_bar(const char *text, int width) {
    int y = WH - 40;
    wb_shade(0, y, width, 40, 0x4a4d52U, 0x26282bU);
    (void)wb_text(&wb_small, 16, y + 20, text, WB_WHITE, width - 32);
}

/* The right half: the picture of what is lit drifting slowly, or its icon. */
static void wb_panel(u32 item) {
    int x0 = WB_HALF, y0 = WB_TITLE, width = WW - WB_HALF, height = WH - WB_TITLE;
    if (wb_panel_item != ITEM_NONE && wb_panel_item == wb_game_of(item) && wb_panel_w) {
        /* Cover the panel with a fifth to spare, and drift across the spare. */
        u32 across = ((u32)(width * 6 / 5) << 16) / wb_panel_w;
        u32 down = ((u32)(height * 6 / 5) << 16) / wb_panel_h;
        u32 scale = across > down ? across : down;
        u32 step = (u32)(((u64)1 << 32) / scale);
        u32 spare_x = (wb_panel_w << 16) - (u32)width * step;
        u32 spare_y = (wb_panel_h << 16) - (u32)height * step;
        u32 turn = wb_pan_ms % 24000U;
        u32 share = turn < 12000U ? turn * 65536U / 12000U : (24000U - turn) * 65536U / 12000U;
        u32 sx = (u32)((u64)spare_x * share >> 16);
        u32 sy = (u32)((u64)spare_y * share >> 16);
        for (int y = y0; y < y0 + height; y++) {
            u32 v = sy + (u32)(y - y0) * step, u = sx;
            u32 fy = v >> 8 & 255U, row = v >> 16;
            const u32 *upper = wb_panel_pixels + row * wb_panel_w;
            const u32 *lower = row + 1U < wb_panel_h ? upper + wb_panel_w : upper;
            u32 *out = wb_back + y * WW + x0;
            for (int x = 0; x < width; x++, u += step) {
                u32 c = u >> 16, n = c + 1U < wb_panel_w ? c + 1U : c, fx = u >> 8 & 255U;
                out[x] = wb_mix(wb_mix(upper[c], upper[n], fx), wb_mix(lower[c], lower[n], fx), fy);
            }
        }
    } else {
        wb_shade(x0, y0, width, height, 0xf2f3f5U, 0xbfc4ccU);
        if (item != ITEM_NONE) wb_icon(x0 + width / 2, y0 + height / 2 - 8, wb_item_icon(item), 168,
                                       0x5a6472U);
    }
    for (int i = 0; i < 10; i++) /* the list's shadow on it */
        for (int y = y0; y < y0 + height; y++)
            wb_back[y * WW + x0 + i] = wb_mix(wb_back[y * WW + x0 + i], 0U, 90U - (u32)i * 9U);
}

/* ---- the shelf of covers ---- */

/* The sine of a quarter turn or less, and of its cosine. */
static float wb_sin(float a) {
    float s = a * a;
    return a * (1.0f - s / 6.0f * (1.0f - s / 20.0f * (1.0f - s / 42.0f * (1.0f - s / 72.0f))));
}

/* A card of our own for a game without a picture. */
static void wb_plain_cover(struct wb_slot *slot, u32 item) {
    u32 hash = 2166136261U, tone;
    char title[96];
    const char *name = wb_title_of(item, title, sizeof(title));
    for (const char *at = name; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    tone = wb_mix(0x40485aU, hash & 0xffffffU, 64U);
    slot->width = slot->height = WB_COVER;
    for (int y = 0; y < WB_COVER; y++)
        for (int x = 0; x < WB_COVER; x++)
            slot->pixels[y * WB_COVER + x] =
                wb_mix(wb_mix(tone, WB_WHITE, 70U), wb_mix(tone, 0U, 60U),
                       (u32)(x + 2 * y) * 256U / (3U * WB_COVER));
    /* The icon and the name, with the screen's own drawing aimed at the card.
     * A cover is the same in every theme. */
    {
        int left = wb_left, right = wb_right, top = wb_top, bottom = wb_bottom;
        u32 theme = look_theme;
        look_theme = 0U;
        wb_to = slot->pixels, wb_stride = WB_COVER;
        wb_left = 0, wb_right = WB_COVER, wb_top = 0, wb_bottom = WB_COVER;
        wb_icon(WB_COVER / 2, 92, WI_GAME, 112, 0xf4f6faU);
        wb_centred(&wb_small, WB_COVER / 2, 186, name, WB_WHITE, WB_COVER - 24);
        wb_to = wb_back, wb_stride = WW;
        wb_left = left, wb_right = right, wb_top = top, wb_bottom = bottom;
        look_theme = theme;
    }
}

static struct wb_slot *wb_slot_of(u32 row) {
    struct wb_slot *slot = &wb_slot[row % WB_SLOTS];
    u32 item = item_on_row(row);
    wb_slots_used = 1;
    if (slot->item != item + 1U) { /* 0: an empty slot */
        slot->item = item + 1U;
        slot->loaded = 0;
        wb_plain_cover(slot, item);
    }
    return slot;
}

static int wb_eased(u64 now, u64 started, u32 length) {
    u32 t = (u32)(now - started), left;
    if (t >= length) return 256;
    left = 256U - t * 256U / length;
    return 256 - (int)(left * left * left >> 16);
}

static int wb_cover_now(u64 now) {
    return wb_cover_from + (wb_cover_to - wb_cover_from) * wb_eased(now, wb_cover_started,
                                                                    WB_COVER_MS) / 256;
}

/* One cover in space: turned by `angle` about its own upright middle, that
 * middle `across` from the screen's and `deep` behind the front. */
static void wb_cover(const struct wb_slot *slot, float across, float deep, float angle, int back) {
    const float focal = 700.0f, centre = 190.0f;
    float scale = (float)WB_COVER / (slot->width > slot->height ? slot->width : slot->height);
    float w = slot->width * scale, h = slot->height * scale;
    float size = angle < 0 ? -angle : angle;
    float s = angle < 0 ? -wb_sin(size) : wb_sin(size);
    float c = wb_sin(1.5707963f - size);
    float z = focal + deep, eye = (float)WB_FLOOR - centre;
    float ends[2];
    int from, to;
    for (int i = 0; i < 2; i++) {
        float u = i ? w / 2 : -w / 2;
        ends[i] = WW / 2 + focal * (across + u * c) / (z + u * s);
    }
    from = (int)(ends[0] < ends[1] ? ends[0] : ends[1]);
    to = (int)(ends[0] < ends[1] ? ends[1] : ends[0]) + 1;
    for (int x = from < 0 ? 0 : from; x < to && x < WW; x++) {
        float xs = (float)x - WW / 2, under = focal * c - xs * s;
        float u, at, near, top, bottom;
        u32 column;
        int first, last;
        if (under < 0.001f && under > -0.001f) continue;
        u = (xs * z - focal * across) / under;
        if (u < -w / 2 || u >= w / 2) continue;
        at = z + u * s;
        near = focal / at;
        bottom = centre + eye * near;
        top = bottom - h * near;
        column = (u32)((u + w / 2) / scale);
        if (column >= slot->width) column = slot->width - 1U;
        first = (int)top;
        last = (int)bottom;
        {
            u32 step = (u32)(65536.0f / (near * scale));
            float above = (float)first + 0.5f - top; /* up to half a pixel before the cover */
            u32 v = above > 0.0f ? (u32)(above * (float)step) : 0U;
            for (int y = first; y < last && y < WH; y++, v += step) {
                u32 row = v >> 16;
                if (row >= slot->height) row = slot->height - 1U;
                if (y >= WB_TITLE)
                    wb_back[y * WW + x] = back ? wb_toned(y - first < 2 || last - y <= 2 ? 0x8a8d92U
                                                                                 : 0xf4f4f6U)
                                               : slot->pixels[row * slot->width + column];
            }
            /* Its reflection in the floor, fading out. */
            v = (u32)(slot->height - 1U) << 16;
            for (int i = 0; i < 64 && last + i < WH && v >= step; i++, v -= step) {
                u32 tone = back ? wb_toned(0xf4f4f6U) : slot->pixels[(v >> 16) * slot->width + column];
                wb_back[(last + i) * WW + x] = wb_mix(wb_back[(last + i) * WW + x], tone,
                                                      (u32)(64 - i) * 110U / 64U);
            }
        }
    }
}

static void wb_shelf(void) {
    u64 now = boot_ms();
    u32 count = current_count(), lit;
    int position = wb_cover_now(now), middle = (position + 128) / 256;
    char title[96], system[64];
    wb_fill(0, WB_TITLE, WW, WH - WB_TITLE, WB_WHITE);
    if (!count) return;
    /* From the far ends inwards, so that the nearer ones lie on top. */
    for (int distance = WB_SIDE + 1; distance >= 0; distance--)
        for (int sign = -1; sign <= 1; sign += 2) {
            int row = middle + sign * distance;
            float share, rest, across, deep;
            if (row < 0 || row >= (int)count || (!distance && sign > 0)) continue;
            share = (float)(row * 256 - position) / 256.0f;
            rest = share < 0 ? -share : share;
            share = share < -1.0f ? -1.0f : share > 1.0f ? 1.0f : share;
            across = share * 196.0f;
            if (rest > 1.0f) across += share * share * (rest - 1.0f) * share * 46.0f;
            deep = (share < 0 ? -share : share) * 150.0f;
            wb_cover(wb_slot_of((u32)row), across, deep, -share * 1.15f, 0);
        }
    lit = (u32)(middle < 0 ? 0 : middle >= (int)count ? (int)count - 1 : middle);
    {
        u32 item = item_on_row(lit);
        wb_centred(&wb_big, WW / 2, 410, wb_title_of(item, title, sizeof(title)), WB_INK, 660);
        struct look_lines told;
        if (lit == selection && look_lines(&told, in_small))
            wb_centred(&wb_small, WW / 2, 442,
                       join_facts(system, sizeof(system), told.who, " - ", told.what),
                       WB_GREY, 660);
        else if (item < ITEM_MEDIA && catalog_entry_system(item) < catalog.system_count)
            wb_centred(&wb_small, WW / 2, 442,
                       wb_title_of(ITEM_SYSTEM | catalog_entry_system(item), system, sizeof(system)),
                       WB_GREY, 400);
    }
}

/* Start on the shelf: the middle cover turns over, and its back holds the
 * game's emulator and power. wb_old keeps the shelf as it was. */
static void wb_flip(void) {
    int done = wb_eased(boot_ms(), wb_flip_started, WB_COVER_MS);
    char title[96], value[64];
    for (u32 i = WW * WB_TITLE; i < WW * WH; i++) wb_back[i] = wb_old[i];
    wb_fill(236, WB_TITLE, 248, 380 - WB_TITLE, WB_WHITE);
    if (done < 256) {
        float turn = (float)done * 3.14159265f / 256.0f;
        int behind = turn > 1.5707963f;
        for (u32 i = 0U; i < WB_SLOTS; i++)
            if (wb_slot[i].item == choices.item + 1U) {
                wb_cover(&wb_slot[i], 0.0f, 0.0f, behind ? turn - 3.14159265f : turn, behind);
                break;
            }
        return;
    }
    const char *note = choices_note();
    wb_fill(178, 62, 364, 340, 0x8a8d92U);
    wb_fill(180, 64, 360, 336, 0xf4f4f6U);
    wb_centred(&wb_big, WW / 2, 92, wb_title_of(choices.item, title, sizeof(title)), WB_INK, 336);
    wb_fill(196, 118, 328, 1, 0xc4c6caU);
    for (u32 row = 0U; row < current_count(); row++) {
        const char *shown = wb_case(row ? choices_power_text() : choices_core_text(), value,
                                    sizeof(value), 0);
        int y = 184 + (int)row * 96, fixed = !row && !choices.emulators;
        char head[32];
        u32 ink = fixed ? 0xa8a8a8U : row == selection ? WB_LIT : WB_INK;
        wb_centred(&wb_small, WW / 2, y - 36,
                   wb_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                   WB_GREY, 320);
        if (row == selection) wb_shade(196, y - 22, 328, 44, 0x68b4f8U, 0x1560ccU);
        wb_centred(&wb_big, WW / 2, y, shown, ink, 270);
        if (!fixed) {
            wb_chevron(208, y, ink, 1);
            wb_chevron(504, y, ink, 0);
        }
    }
    if (note) {
        char words[96];
        wb_centred(&wb_small, WW / 2, 368, wb_case(note, words, sizeof(words), 1), WB_GREY, 340);
    }
}

/* ---- whole screens of their own ---- */

static void wb_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    wb_fill(0, WB_TITLE, WW, WH - WB_TITLE, WB_WHITE);
    wb_icon(40, 76, WI_SEARCH, 30, WB_GREY);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = wb_text(&wb_big, 68, 76, text, WB_INK, 500);
        wb_fill(end + 3, 64, 2, 24, 0x2378d8U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        (void)wb_text(&wb_small, 696 - wb_width(&wb_small, text), 76, text, WB_GREY, 80);
    } else {
        char hint[48];
        (void)wb_text(&wb_big, 68, 76,
                      wb_case(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint), 1), WB_GREY, 600);
    }
    wb_fill(16, 98, 688, 1, 0xc4c6caU);
    if (length && !search_count) {
        char words[48];
        (void)wb_text(&wb_big, 68, 130,
                      wb_case(menu_word[WORD_NO_MATCH], words, sizeof(words), 1), WB_GREY, 600);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 126 + (int)i * 36;
        u32 row = first + i;
        if (row == selection) wb_shade(0, y - 18, WW, 36, 0x68b4f8U, 0x1560ccU);
        (void)wb_text(&wb_big, 16, y, wb_title_of(item_on_row(row), title, sizeof(title)),
                      row == selection ? WB_LIT : WB_INK, 688);
    }
    wb_fill(0, 268, WW, WH - 268, 0xd4d7dcU);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 294 + (int)search_key_row(key) * 40;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : wb_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                      word, sizeof(word), 1);
        if (lit) wb_shade(x + 3, y - 18, width - 6, 36, 0x68b4f8U, 0x1560ccU);
        else wb_fill(x + 3, y - 18, width - 6, 36, WB_WHITE);
        wb_centred(wide ? &wb_small : &wb_big, x + width / 2, y, label, lit ? WB_LIT : WB_INK,
                   width - 4);
    }
}

/* A game's emulator and power, outside the covers. */
static void wb_choices(void) {
    char title[96];
    wb_fill(0, WB_TITLE, WW, WH - WB_TITLE, WB_WHITE);
    wb_centred(&wb_big, WW / 2, 96, wb_title_of(choices.item, title, sizeof(title)), WB_INK, 660);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = wb_case(row ? choices_power_text() : choices_core_text(), words,
                                    sizeof(words), 0);
        int y = 160 + (int)row * WB_ROW, fixed = !row && !choices.emulators;
        u32 ink = fixed ? 0xa8a8a8U : row == selection ? WB_LIT : WB_INK;
        if (row == selection) wb_shade(0, y - 24, WW, WB_ROW, 0x68b4f8U, 0x1560ccU);
        (void)wb_text(&wb_big, 16, y,
                      wb_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head), 1),
                      ink, 260);
        (void)wb_text(&wb_big, 686 - wb_width(&wb_big, value), y, value, ink, 340);
        if (!fixed) {
            wb_chevron(662 - wb_width(&wb_big, value), y, ink, 1);
            wb_chevron(696, y, ink, 0);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        wb_centred(&wb_small, WW / 2, 288, wb_case(note, words, sizeof(words), 1), WB_GREY, 660);
    }
}

/* ---- putting it on the screen ---- */

/* Copies a part of the kept screen to the panel. */
static void wb_put(int x, int y, int width, int height) {
    BIRD_PROFILE_RECTANGLE(x, y, width, height);
    for (int row = y; row < y + height; row++) {
        const u64 *from = (const u64 *)(wb_back + row * WW + x);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)row * RG34XX_FB_STRIDE + (u32)x * 4U);
        for (int n = width / 2; n; n--) *to++ = *from++;
    }
}

static void wb_vsync(void) {
    u32 none = 0U;
    (void)sys_ioctl(fb_fd, WB_FBIO_WAIT_VSYNC, &none);
}

static u64 wb_hash(u64 hash, const char *text) {
    if (text)
        while (*text) hash = (hash ^ (u8)*text++) * 1099511628211UL;
    return (hash ^ 0xffU) * 1099511628211UL;
}

static u64 wb_row_sign(int slot, int width) {
    u32 count = current_count(), row = wb_first + (u32)slot, item;
    u64 hash = 14695981039346656037UL ^ (u64)(u32)width;
    const char *name, *value;
    if (row >= count) return (hash ^ (count ? 1U : 2U)) * 1099511628211UL;
    item = item_on_row(row);
    name = item_name(item);
    hash = wb_hash(hash, name);
    value = wb_value(item, &name);
    hash = wb_hash(hash, value);
    hash = (hash ^ item) * 1099511628211UL;
    hash = (hash ^ (row == selection) ^ (u64)(view == VIEW_MENU && row_is_muted(row)) << 1 ^
            (u64)is_item_favorite(item) << 2 ^
            (u64)(view == VIEW_ADD && add_row_is_member(row)) << 3 ^
            (u64)(count > WB_ROWS) << 4) * 1099511628211UL;
    if (row == selection && picture_has_about) hash = (hash ^ (picture_item + 1U)) * 1099511628211UL;
    return hash;
}

/* One frame of a slide: the old screen leaves as the new one comes. */
static void wb_slide_frame(int eased) {
    int moved = WW * eased / 256 & ~1;
    wb_vsync();
    BIRD_PROFILE_RECTANGLE(0, WB_TITLE, WW, WH - WB_TITLE);
    for (int y = WB_TITLE; y < WH; y++) {
        const u32 *old = wb_old + y * WW, *next = wb_back + y * WW;
        /* Going deeper the new one enters from the right, else from the left. */
        const u64 *a = (const u64 *)(wb_slide_direction > 0 ? old + moved : next + WW - moved);
        const u64 *b = (const u64 *)(wb_slide_direction > 0 ? next : old);
        int first = (wb_slide_direction > 0 ? WW - moved : moved) / 2;
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        for (int n = 0; n < first; n++) *to++ = *a++;
        for (int n = first; n < WW / 2; n++) *to++ = *b++;
    }
    framebuffer_barrier();
}

/* Draws what changed. whole: everything, whatever was there. */
static void wb_draw(int whole) {
    u64 now = boot_ms();
    u32 count = current_count(), place, lit_item;
    int split, width, depth, slide = 0, special, fresh = !wb_drawn;
    char bar[128];
    int has_bar;
    u64 sign;
    int was_view = (int)(wb_shown.place >> 24), flip;

    if (wb_covers && !wb_game_view() && !(view == VIEW_CHOICES || view == VIEW_ADD))
        wb_covers = 0;
    /* A list of games opens as it was left with Select: names or covers. */
    static u32 games_were = ~0U;
    if (view != VIEW_CHOICES && view != VIEW_ADD) {
        u32 games = wb_game_view() && current_count() ? view << 24 | active_system : ~0U;
        if (games != games_were && games != ~0U) {
            wb_covers = (u8)look_view;
            wb_cover_from = wb_cover_to = (int)selection * 256;
        }
        games_were = games;
    }
    if (!wb_covers && wb_slots_used) { /* 4 MB back */
        discard_pages(wb_slot, sizeof(wb_slot));
        wb_slots_used = 0;
    }
    split = wb_split();
    width = split ? WB_HALF : WW;
    place = wb_place();
    depth = wb_depth();
    special = view == VIEW_SEARCH || view == VIEW_CHOICES || (wb_covers && wb_game_view());
    flip = wb_covers && view == VIEW_CHOICES;

    /* A jump in a long list shows the letter it lands on. */
    if (place == wb_shown.place && (view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES) &&
        !wb_covers) {
        u32 moved = selection > wb_selected ? selection - wb_selected : wb_selected - selection;
        const char *name = item_name(item_on_row(selection));
        if (moved > 1U && moved + 1U != count && name) {
            wb_letter = name[0] >= 'a' && name[0] <= 'z' ? (char)(name[0] - 32) : name[0];
            wb_letter_until = now + WB_LETTER_MS;
        }
    }
    wb_selected = selection;

    /* The top row: the list moves only when the lit row would leave it. */
    if (selection < wb_first) wb_first = selection;
    if (selection >= wb_first + WB_ROWS) wb_first = selection - WB_ROWS + 1U;
    if (count <= WB_ROWS) wb_first = 0U;
    else if (wb_first > count - WB_ROWS) wb_first = count - WB_ROWS;

    if (wb_slide_started) { /* a press lands a running slide at once */
        wb_slide_started = 0U;
        whole = 1;
    }
    if (flip && was_view != VIEW_CHOICES) {
        for (u32 i = 0U; i < WW * WH; i++) wb_old[i] = wb_back[i];
        wb_flip_started = now - WB_SLIDE_FRAME_MS;
        wb_next_ms = now + WB_SLIDE_FRAME_MS;
    }
    if (!fresh && place != wb_shown.place && WB_SLIDE_MS != 0U && !flip &&
        !(wb_covers && was_view == VIEW_CHOICES)) {
        slide = depth >= wb_shown.depth ? 1 : -1;
        for (u32 i = 0U; i < WW * WH; i++) wb_old[i] = wb_back[i];
    }
    whole |= fresh || place != wb_shown.place;
    wb_shown.place = place;
    wb_shown.depth = depth;

    lit_item = view == VIEW_MENU || view == VIEW_SYSTEMS || view == VIEW_MEDIA_CATEGORIES
                   ? item_on_row(selection) : ITEM_NONE;
    if (split) {
        u32 want = wb_game_of(lit_item);
        if (want != wb_panel_want) {
            wb_panel_want = want;
            wb_rest_ms = now + WB_REST_MS;
        }
    }

    if (special) {
        if (flip) wb_flip();
        else if (wb_covers) wb_shelf();
        else if (view == VIEW_SEARCH) wb_search();
        else wb_choices();
        wb_title_bar();
        has_bar = view != VIEW_CHOICES && wb_bar(bar, sizeof(bar));
        if (has_bar) wb_note_bar(bar, WW);
    } else {
        u32 drawn = 0U;
        has_bar = wb_bar(bar, sizeof(bar));
        sign = wb_hash(14695981039346656037UL ^ (u64)(u32)width ^ (u64)has_bar << 32,
                       has_bar ? bar : 0);
        /* The bar lies over the last row. */
        if (sign != wb_shown.bar) wb_shown.rows[WB_ROWS - 1] = 0;
        for (int slot = 0; slot < WB_ROWS; slot++) {
            u64 row = wb_row_sign(slot, width);
            if (!whole && row == wb_shown.rows[slot]) continue;
            wb_shown.rows[slot] = row;
            wb_right = width;
            wb_row(slot, width);
            wb_scrollbar(width, count);
            if (slot == WB_ROWS - 1 && has_bar) wb_note_bar(bar, width);
            wb_right = WW;
            drawn |= 1U << slot;
        }
        if (!whole && (drawn || count > WB_ROWS)) {
            wb_right = width;
            wb_scrollbar(width, count);
            if (has_bar) wb_note_bar(bar, width);
            wb_right = WW;
        }
        wb_shown.bar = sign;
        {
            char title[64];
            u64 top = wb_hash(14695981039346656037UL, wb_header(title, sizeof(title)));
            top = (top ^ (u64)(u32)(battery_percent + 1) << 8 ^ (u64)(u32)(charging_state + 1) << 20 ^ (u64)menu_marks << 32 ^
                   (u64)(pending_launch.kind != PENDING_LAUNCH_NONE) << 24 ^
                   (u64)(count != 0U) << 25) * 1099511628211UL;
            if (whole || top != wb_shown.title) {
                wb_shown.title = top;
                wb_title_bar();
                if (!whole) wb_put(0, 0, WW, WB_TITLE);
            }
        }
        if (split) {
            u64 panel = (u64)lit_item << 32 ^ (u64)(wb_panel_item + 1U);
            if (whole || panel != wb_shown.panel) {
                wb_shown.panel = panel;
                wb_panel(lit_item);
                if (!whole) wb_put(WB_HALF, WB_TITLE, WW - WB_HALF, WH - WB_TITLE);
            }
        }
        if (!whole) {
            /* Runs of changed rows, and the narrow strip the thumb moves in. */
            for (int slot = 0; slot < WB_ROWS; slot++) {
                int end = slot;
                if (!(drawn & 1U << slot)) continue;
                while (end + 1 < WB_ROWS && drawn & 1U << (end + 1)) end++;
                wb_put(0, WB_TITLE + slot * WB_ROW, width, (end - slot + 1) * WB_ROW);
                slot = end;
            }
            if (drawn && count > WB_ROWS) wb_put(width - 10, WB_TITLE, 10, WB_ROWS * WB_ROW);
        }
    }
    if (wb_letter && now < wb_letter_until && !special) {
        char letter[2] = {wb_letter, 0};
        int x = width / 2 - 44;
        wb_fill(x, 216, 88, 88, 0x3c3f44U);
        wb_centred(&wb_big, x + 44, 260, letter, WB_WHITE, 80);
        if (!whole) wb_put(x, 216, 88, 88);
        /* The rows under it are drawn again when it goes. */
        for (int slot = 3; slot < 6; slot++) wb_shown.rows[slot] = 0;
    }
    if (special) {
        wb_shown.title = wb_shown.bar = wb_shown.panel = 0;
        for (int slot = 0; slot < WB_ROWS; slot++) wb_shown.rows[slot] = 0;
    }
    wb_drawn = 1;
    if (slide) {
        wb_slide_direction = slide;
        wb_slide_started = now - WB_SLIDE_FRAME_MS; /* the first frame shows the press */
        wb_next_ms = now + WB_SLIDE_FRAME_MS;
        wb_put(0, 0, WW, WB_TITLE);
        wb_slide_frame(wb_eased(now, wb_slide_started, WB_SLIDE_MS));
    } else if (whole || special) {
        wb_vsync();
        wb_put(0, 0, WW, WH);
    }
    framebuffer_barrier();
}

/* Follows the selection on the shelf. */
static void wb_cover_follow(u64 now) {
    int to = (int)selection * 256;
    if (!wb_covers || !wb_game_view()) return;
    if (to != wb_cover_to) {
        int at = wb_cover_now(now);
        /* A far jump comes in from two rows away. */
        if (to - at > 768) at = to - 512;
        if (at - to > 768) at = to + 512;
        wb_cover_from = at;
        wb_cover_to = to;
        wb_cover_started = now - WB_SLIDE_FRAME_MS;
        wb_rest_ms = now + WB_REST_MS;
        wb_next_ms = now + WB_SLIDE_FRAME_MS;
    }
}

static int look_frame(void) {
    u64 now;
    if (!look_screen()) return 0;
    now = boot_ms();
    if (!wb_drawn) wb_input_ms = now;
    wb_cover_follow(now);
    static u32 of;
    wb_draw(of != look_theme); /* another theme: every pixel reads differently */
    of = look_theme;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the bar and the white page. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    wb_shade(0, 0, WW, WB_TITLE - 1, 0xfbfbfbU, 0xb9bcc0U);
    wb_fill(0, WB_TITLE - 1, WW, 1, 0x7c7f83U);
    wb_fill(0, WB_TITLE, WW, WH - WB_TITLE, WB_WHITE);
    wb_put(0, 0, WW, WH);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) { wb_input_ms = boot_ms(); }

/* Left, right and B where the launcher's own list would do something else.
 * 1: done here, 2: go back a folder. */
static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD || code_state) return 0;
    if (code == BTN_SELECT && wb_game_view() && current_count()) {
        u64 held[12] = {0};
        /* With the four shoulders, Select is the menu's lock. */
        if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 &&
            held[H700_BTN_TL / 64] & 15UL << (H700_BTN_TL % 64))
            return 0;
        wb_covers = !wb_covers;
        look_choose_view(wb_covers);
        wb_cover_from = wb_cover_to = (int)selection * 256;
        wb_rest_ms = 0U;
        *redraw = 1;
        return 1;
    }
    if (wb_covers && wb_game_view()) {
        if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
            move_selection(code == BTN_DPAD_LEFT ? -1 : 1, 1U);
            return 1;
        }
        if (code == BTN_SOUTH && pending_replacement != PENDING_REPLACEMENT_CONFIRM) {
            wb_covers = 0; /* back to the list, on the same game */
            *redraw = 1;
            return 1;
        }
        return 0;
    }
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT) return 0;
    if (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) return 0;
    if (code == BTN_DPAD_LEFT) return view == VIEW_MENU && !menu_page ? 1 : 2;
    if (wb_game_view() && current_count()) {
        wb_covers = 1;
        wb_cover_from = wb_cover_to = (int)selection * 256;
        wb_rest_ms = 0U;
        *redraw = 1;
        return 1;
    }
    return 1;
}

/* ---- what happens between presses ---- */

static int wb_awake(void) { return wb_drawn && !saver && !menu_dim_level; }

static int wb_sliding(void) { return wb_awake() && wb_slide_started != 0U; }

static int wb_turning(u64 now) {
    if (!wb_awake() || !wb_covers) return 0;
    if (view == VIEW_CHOICES) return now < wb_flip_started + WB_COVER_MS + WB_SLIDE_FRAME_MS;
    return wb_game_view() && now < wb_cover_started + WB_COVER_MS + WB_SLIDE_FRAME_MS;
}

/* The next cover the card has not been asked for, nearest first. */
static int wb_cover_wanted(u32 *row) {
    u32 count;
    if (!wb_awake() || !wb_covers || !wb_game_view() || !wb_has_pictures()) return 0;
    count = current_count();
    for (int distance = 0; distance <= WB_SIDE; distance++)
        for (int sign = 1; sign >= -1; sign -= 2) {
            int at = (int)selection + sign * distance;
            if (at < 0 || at >= (int)count) continue;
            if (!wb_slot_of((u32)at)->loaded) {
                *row = (u32)at;
                return 1;
            }
        }
    return 0;
}

static int wb_panel_wanted(void) {
    return wb_awake() && wb_split() && wb_panel_want != wb_panel_item && wb_has_pictures();
}

static int wb_panning(u64 now) {
    return WB_PAN_MS != 0U && wb_awake() && wb_split() && look_may_animate() && wb_panel_w &&
           wb_panel_item != ITEM_NONE && wb_panel_item == wb_panel_want &&
           now - wb_input_ms < WB_PAN_MS;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), due = (u64)-1, wait;
    u32 row;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (wb_sliding() || wb_turning(now)) due = wb_next_ms;
    else if (wb_panel_wanted() || wb_cover_wanted(&row)) due = wb_rest_ms;
    else if (wb_panning(now)) due = wb_pan_next;
    else wb_pan_last = 0U;
    if (wb_letter && wb_awake() && wb_letter_until < due) due = wb_letter_until;
    if (wb_awake() && !wb_sliding() && !wb_turning(now) && look_about_due()) return 0U;
    if (due == (u64)-1) return timeout_ms;
    wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame or one read, when it is due. */
static void look_service(void) {
    u64 now = boot_ms();
    u32 row;
    if (look_hold_over(now)) wb_rest_ms = now; /* the pictures may be read now */
    if (!wb_awake()) return;
    if (wb_letter && now >= wb_letter_until) {
        wb_letter = 0;
        wb_draw(0);
        return;
    }
    if (wb_sliding()) {
        if (now < wb_next_ms) return;
        wb_next_ms = now + WB_SLIDE_FRAME_MS;
        if (now - wb_slide_started >= WB_SLIDE_MS) wb_slide_started = 0U;
        wb_slide_frame(wb_eased(now, wb_slide_started ? wb_slide_started : now - WB_SLIDE_MS,
                                WB_SLIDE_MS));
        return;
    }
    if (wb_turning(now)) {
        if (now < wb_next_ms) return;
        wb_next_ms = now + WB_SLIDE_FRAME_MS;
        wb_draw(0);
        return;
    }
    if (look_about_due()) {
        look_read_about();
        wb_draw(0);
        return;
    }
    if (now >= wb_rest_ms && wb_panel_wanted()) {
        u32 width = 0U, height = 0U;
        wb_panel_item = wb_panel_want;
        wb_panel_w = wb_panel_h = 0U;
        if (wb_load(wb_panel_item, wb_panel_pixels, &width, &height))
            wb_panel_w = width, wb_panel_h = height;
        wb_pan_ms = 0U;
        wb_draw(0);
        return;
    }
    if (now >= wb_rest_ms && wb_cover_wanted(&row)) {
        struct wb_slot *slot = wb_slot_of(row);
        u32 width = 0U, height = 0U;
        slot->loaded = 1;
        if (wb_load(item_on_row(row), slot->pixels, &width, &height)) {
            slot->width = (u16)width, slot->height = (u16)height;
            wb_draw(0);
        }
        return;
    }
    if (wb_panning(now) && now >= wb_pan_next) {
        if (wb_pan_last)
            wb_pan_ms += (u32)(now - wb_pan_last < 200U ? now - wb_pan_last : 200U);
        wb_pan_last = now;
        wb_pan_next = now + WB_PAN_FRAME_MS;
        wb_panel(item_on_row(selection));
        wb_put(WB_HALF, WB_TITLE, WW - WB_HALF, WH - WB_TITLE);
        framebuffer_barrier();
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void wb_qfill(int x, int y, int w, int h, u32 tone) {
    tone = wb_toned(tone);
    for (int row = y; row < y + h; row++)
        for (int column = x; column < x + w; column++) wb_back[row * 720 + column] = tone;
}

static void wb_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        wb_qfill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* The player's list: a grey title bar and a blue bar on the chosen line. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 10;
    wb_to = wb_back, wb_top = 0, wb_bottom = WH;
    wb_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, 0x55585eU);
    wb_slab(x0, top, x1, bottom, r, WB_WHITE);
    wb_qfill(x0, top + 8, x1 - x0, 46, 0xd4d7dcU);
    wb_qfill(x0, top + 54, x1 - x0, 2, 0x8b9098U);
    (void)wb_text(&wb_big, x0 + 26, top + 30, v->title, WB_INK, 220);
    if (v->battery[0])
        (void)wb_text(&wb_small, x1 - 26 - wb_width(&wb_small, v->battery), top + 30, v->battery, 0x6a6e76U, 90);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? WB_LIT : WB_INK;
        if (lit) {
            wb_qfill(x0, mid - 22, x1 - x0, 22, 0x5a9af0U);
            wb_qfill(x0, mid, x1 - x0, 22, 0x2f6fd0U);
        }
        if (row == v->light) {
            (void)wb_text(&wb_big, end - 10, mid, ">", tone, 20), end -= 22;
            end -= wb_width(&wb_big, v->value);
            (void)wb_text(&wb_big, end, mid, v->value, tone, 90);
            (void)wb_text(&wb_big, end - 20, mid, "<", tone, 20), end -= 34;
        }
        (void)wb_text(&wb_big, x0 + 44, mid, v->label[row], tone, end - x0 - 44);
    }
    int x = x0 + 30, y = bottom - 24;
    x = wb_text(&wb_small, x, y, "A ", 0x2f6fd0U, 40) + 8;
    x = wb_text(&wb_small, x, y, v->open, 0x6a6e76U, 130) + 24;
    x = wb_text(&wb_small, x, y, "B ", 0x2f6fd0U, 40) + 8;
    (void)wb_text(&wb_small, x, y, v->back, 0x6a6e76U, 130);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    quick_swap(wb_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(wb_back);
    wb_centred(&wb_big, 360, 240, goodbye_title(), 0x202224U, 600);
    goodbye_give(wb_back);
}
#endif
