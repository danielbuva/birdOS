/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roost: a theme for the menu (apps/roost/README.md). The list stands on the
 * left of an evening sky and a flock of starlings takes the shape of what is
 * lit. A press moves the words at once; the birds follow. After a minute with
 * no press they land and nothing wakes up.
 *
 * The menu itself is the launcher's: its tree, lists, buttons, saved places
 * and launches. This file only decides what they look like. */

#include "flock-assets.generated.h"
#include "scene.h"
#include "flock.h"
#include "font.generated.h"

#ifndef ROOST_BIRDS
#define ROOST_BIRDS 1500U
#endif
#ifndef ROOST_REST_MS
#define ROOST_REST_MS 60000U    /* after the last press, then they land */
#endif
#ifndef ROOST_MOVE_FRAME_MS
#define ROOST_MOVE_FRAME_MS 16U
#endif
#ifndef ROOST_IDLE_FRAME_MS
#define ROOST_IDLE_FRAME_MS 33U
#endif
#define ROOST_MOVING_MS 1200U
#define ROOST_WAIT_VSYNC 0x40044620UL
#define RW 720
#define RH 480
#define ROOST_ROWS 9U
#define ROOST_ROW_STEP 37
#define ROOST_ROW_TOP 74
#define ROOST_LIST_END 356      /* the right edge of the words in a list */

static u32 roost_base[RW * RH] __attribute__((aligned(16)));   /* sky and words */
static u32 roost_canvas[RW * RH + 8] __attribute__((aligned(16))); /* with birds */
static u32 *roost_to = roost_base; /* what text and boxes are drawn into */
static int roost_shown, roost_built;
static u64 roost_input_ms, roost_change_ms, roost_next_ms;
static struct { u32 shape, place; int x, y, size; u32 selection; } roost_at = {
    .shape = 999U};

/* ---- pixels and letters ---- */

static void roost_shade(int x, int y, int w, int h, u32 tone, u32 share) {
    for (int row = y < 0 ? 0 : y; row < y + h && row < RH; row++)
        for (int column = x < 0 ? 0 : x; column < x + w && column < RW; column++)
            roost_to[row * RW + column] = scene_mix(roost_to[row * RW + column], tone, share);
}

/* A box with rounded ends. */
static void roost_pill(int x, int y, int w, int h, u32 tone, u32 share) {
    int r = h / 2;
    for (int row = 0; row < h; row++) {
        int dy = row * 2 + 1 - h, dx = r;
        while (dx > 0 && (r * 2 - dx * 2) * (r * 2 - dx * 2) + dy * dy > h * h) dx--;
        roost_shade(x + r - dx, y + row, w - 2 * (r - dx), 1, tone, share);
    }
}

struct roost_font {
    const struct roost_glyph *glyphs;
    const u8 *bits;
    int ascent, old_scale;
};
static const struct roost_font roost_big = {roost_big_glyphs, roost_big_bits, ROOST_BIG_ASCENT, 3};
static const struct roost_font roost_small = {roost_small_glyphs, roost_small_bits, ROOST_SMALL_ASCENT, 2};

/* A text in another language than English is in the menu's own codes. */
static int roost_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

static const struct roost_glyph *roost_next(const struct roost_font *font, const char **text) {
    const u8 *s = (const u8 *)*text;
    u32 code = s[0];
    if ((code == 0xc2U || code == 0xc3U) && (s[1] & 0xc0U) == 0x80U) {
        code = (code & 3U) << 6 | (s[1] & 0x3fU);
        *text += 2;
    } else {
        *text += 1;
        while (code >= 0x80U && (**(const u8 **)text & 0xc0U) == 0x80U) *text += 1;
    }
    if (code >= 32U && code < 127U) return &font->glyphs[code - 32U];
    if (code >= 160U && code < 256U) return &font->glyphs[code - 160U + 95U];
    return &font->glyphs['?' - 32];
}

static int roost_width(const struct roost_font *font, const char *text) {
    int width = 0;
    if (roost_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    text = look_said(text);
    while (*text) width += roost_next(font, &text)->advance;
    return width;
}

static void roost_glyph_draw(const struct roost_font *font, const struct roost_glyph *g, int x,
                             int y, u32 tone, u32 alpha) {
    const u8 *bits = font->bits + ((u32)g->at_high << 16 | g->at_low);
    for (int row = 0; row < g->height; row++) {
        u32 *out = roost_to + (y + row) * RW + x;
        if (y + row < 0 || y + row >= RH) continue;
        for (int column = 0; column < g->width; column++) {
            u32 a = bits[row * g->width + column];
            if (a && x + column >= 0 && x + column < RW)
                out[column] = scene_mix(out[column], tone, (a + (a >> 7)) * alpha >> 8);
        }
    }
}

/* From x, the middle of the letters at y. Cuts with three dots what would pass
 * limit. Returns where it ended. */
static int roost_text(const struct roost_font *font, int x, int y, const char *text, u32 tone,
                      u32 alpha, int limit) {
    int top = y - font->ascent * 55 / 100 - 2, end = x + limit, cut;
    if (roost_coded(text)) {
        volatile u8 *display = fb;
        fb = (volatile u8 *)roost_to;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone,
                          (u32)(limit / (6 * font->old_scale)));
        fb = display;
        return x + roost_width(font, text);
    }
    text = look_said(text);
    cut = roost_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct roost_glyph *g = roost_next(font, &text);
        if (x + g->advance > end) break;
        roost_glyph_draw(font, g, x + g->left + 1, top + g->top + 2, 0x100a18U, alpha * 130U >> 8);
        roost_glyph_draw(font, g, x + g->left, top + g->top, tone, alpha);
        x += g->advance;
    }
    if (cut) x = roost_text(font, x, y, "...", tone, alpha, limit);
    return x;
}

/* The menu's words are capitals; here they read as a title does. A game's or a
 * song's name that already has small letters is left as it is. */
static const char *roost_case(const char *label, char *out, u32 size) {
    u32 length = 0U;
    int first = 1;
    if (roost_coded(label)) return label;
    if (look_marked(label)) {
        for (u32 at = 0U; label[at] && length + 2U < size; at++) {
            char c = label[at];
            if (look_accented(c, first, out + length)) length += 2U;
            else out[length++] = !first && c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
            first = c == ' ' || c == '-' || c == '/';
        }
        out[length] = 0;
        return out;
    }
    for (const char *at = label; *at; at++)
        if (*at >= 'a' && *at <= 'z') return label;
    for (; label[length] && length + 1U < size; length++) out[length] = label[length];
    out[length] = 0;
    for (u32 word = 0U; word < length;) {
        u32 end = word;
        int keep = 1; /* a roman number stays */
        while (end < length && out[end] != ' ' && out[end] != '-' && out[end] != '/') {
            if (out[end] != 'I' && out[end] != 'V' && out[end] != 'X') keep = 0;
            end++;
        }
        if (end - word <= 1U) keep = 1;
        for (u32 i = word + (first || word ? 1U : 0U); !keep && i < end; i++)
            if (out[i] >= 'A' && out[i] <= 'Z') out[i] = (char)(out[i] + 32);
        word = end + 1U;
    }
    return out;
}

/* ---- what shape ---- */

static u32 roost_key_shape(const char *key) {
    static const struct { const char *start; u8 shape; } table[] = {
        {"menu-play-search", FLOCK_SHAPE_SEARCH}, {"menu-play-systems", FLOCK_SHAPE_GAME},
        {"menu-play-ports-portmaster", FLOCK_SHAPE_DOWNLOAD}, {"menu-play-ports", FLOCK_SHAPE_FOLDER},
        {"menu-play-together", FLOCK_SHAPE_USERS}, {"menu-play", FLOCK_SHAPE_PLAY},
        {"menu-listen", FLOCK_SHAPE_LISTEN}, {"menu-read", FLOCK_SHAPE_READ},
        {"menu-watch", FLOCK_SHAPE_WATCH}, {"menu-create", FLOCK_SHAPE_CREATE},
        {"menu-tools", FLOCK_SHAPE_TOOLS}, {"menu-recent", FLOCK_SHAPE_CLOCK},
        {"menu-manage-games-saves", FLOCK_SHAPE_CARD}, {"menu-manage-games", FLOCK_SHAPE_FOLDER},
        {"menu-manage-system-storage", FLOCK_SHAPE_CARD}, {"menu-manage-system-updates", FLOCK_SHAPE_DOWNLOAD},
        {"menu-manage-applications", FLOCK_SHAPE_APP}, {"menu-manage-appearance-tiles", FLOCK_SHAPE_APP},
        {"menu-manage-appearance", FLOCK_SHAPE_PALETTE},
        {"menu-manage-screen", FLOCK_SHAPE_SCREEN},
        {"menu-manage-battery", FLOCK_SHAPE_BATTERY},
        {"menu-manage-network-wifi", FLOCK_SHAPE_WIFI},
        {"menu-manage-network-bluetooth", FLOCK_SHAPE_BLUETOOTH},
        {"menu-manage-network", FLOCK_SHAPE_GLOBE}, {"menu-manage-players", FLOCK_SHAPE_USERS},
        {"menu-manage-system-language", FLOCK_SHAPE_GLOBE},
        {"menu-manage-system-menulock-mode", FLOCK_SHAPE_LOCK}, {"menu-manage-system-menulock-code", FLOCK_SHAPE_LOCK},
        {"menu-manage-system-about", FLOCK_SHAPE_INFO}, {"menu-manage", FLOCK_SHAPE_SLIDERS},
        {"menu-quit-sleep", FLOCK_SHAPE_MOON}, {"menu-quit-restart", FLOCK_SHAPE_RESTART},
        {"menu-quit", FLOCK_SHAPE_POWER}, {"menu-favorites", FLOCK_SHAPE_STAR},
        {"menu-collections", FLOCK_SHAPE_STACK},
    };
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].start)) return table[i].shape;
    return FLOCK_SHAPE_BIRD;
}

static u32 roost_item_shape(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item == ITEM_NONE) return FLOCK_SHAPE_BIRD;
    if (item < ITEM_MEDIA) return FLOCK_SHAPE_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? FLOCK_SHAPE_LISTEN
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? FLOCK_SHAPE_PAGE : FLOCK_SHAPE_WATCH;
    }
    if (item < ITEM_SYSTEM) {
        const struct menu_node *at = &menu_node[index];
        return at->app && !at->key ? FLOCK_SHAPE_APP : roost_key_shape(at->key);
    }
    if (item < ITEM_CATEGORY) return FLOCK_SHAPE_GAME;
    if (item < ITEM_COLLECTION) return FLOCK_SHAPE_FOLDER;
    return FLOCK_SHAPE_STACK;
}

/* ---- the words ---- */

/* A note or a hint reads as a sentence. */
static const char *roost_sentence(const char *label, char *out, u32 size) {
    u32 length = 0U;
    if (roost_coded(label)) return label;
    int marked = look_marked(label);
    for (u32 at = 0U; label[at] && length + 2U < size; at++) {
        char c = label[at];
        if (marked && look_accented(c, !length, out + length)) {
            length += 2U;
            continue;
        }
        out[length] = length && c >= 'A' && c <= 'Z' ? (char)(c + 32) : c;
        length++;
    }
    out[length] = 0;
    return out;
}

/* "GAME BOY" is words and "SNES" is not. */
static const char *roost_system(const char *name, char *out, u32 size) {
    for (const char *at = name; *at; at++)
        if (*at == ' ') return roost_case(name, out, size);
    return name;
}

static const char *roost_label(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return roost_system(name, out, size);
    return roost_case(name, out, size);
}

static const char *roost_item_name(u32 item, char *out, u32 size) {
    const char *name = item_name(item);
    return name ? roost_label(item, name, out, size) : "";
}

/* A setting's or a fact's value, and in name the label without it. */
static const char *roost_value(u32 item, const char **name) {
    const struct menu_node *node;
    const char *label, *text;
    if (item == ITEM_NONE || item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0]) return 0;
    label = node->label;
    text += string_length(label) < string_length(text) ? string_length(label) : 0U;
    while (*text == ' ' || *text == ':') text++;
    *name = label;
    return text;
}

/* Where we are, in words, top left. */
static void roost_trail(void) {
    char words[64];
    u32 node = view == VIEW_MENU ? menu_page : view_node(), root = node;
    int x = 28;
    const char *here = 0;
    while (root && menu_parent(root)) root = menu_parent(root);
    if (!root) {
#ifdef BIRD_GOODBYE
        (void)roost_text(&roost_small, x, 30, LOOK_SAYS("Home"), 0xffd9a8U, 256U, 200);
#else
        (void)roost_text(&roost_small, x, 30, roost_case(menu_node[MENU_NODE_HOME].label, words, sizeof(words)), 0xffd9a8U, 256U, 200);
#endif
        return;
    }
    x = roost_text(&roost_small, x, 30, roost_case(menu_node[root].label, words, sizeof(words)),
                   0xffd9a8U, 256U, 140);
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        here = catalog_system_name(active_system);
    else if (view == VIEW_SEARCH)
        here = menu_word[WORD_SEARCH_HINT];
    else if (node != root)
        here = menu_node[node].label;
    if (here) {
        x = roost_text(&roost_small, x + 10, 30, "/", 0xffd9a8U, 150U, 20);
        (void)roost_text(&roost_small, x + 10, 30,
                         view == VIEW_GAMES ? roost_system(here, words, sizeof(words))
                                            : roost_case(here, words, sizeof(words)),
                         0xffffffU, 230U, 240);
    }
}

BAR_PUT(roost_mark_put, roost_shade(x, y, 1, 1, colour, share))

static void roost_status(void) {
    char text[8];
    u32 length;
    int x = 694;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        x -= roost_width(&roost_small, text);
        (void)roost_text(&roost_small, x, 30, text,
                         charging_state == 1 ? 0xa8e8a0U : 0xffffffU, 220U, 60);
        x -= 8;
    }
    (void)draw_bar_smooth(roost_mark_put, x, 21, 0xffffffU, BAR_REGULAR);
}

/* The list, with the lit row marked. */
static void roost_list(u32 top, u32 rows, int right) {
    u32 count = view == VIEW_ADD ? add_rows() : current_count();
    u32 first = 0U;
    if (!count) {
        if (view != VIEW_MENU)
            (void)roost_text(&roost_small, 34, (int)top, menu_word[WORD_LOADING], 0xffffffU, 180U, 300);
        return;
    }
    if (count > rows) {
        first = selection > rows / 2U ? selection - rows / 2U : 0U;
        if (first > count - rows) first = count - rows;
    }
    for (u32 row = first; row < count && row < first + rows; row++) {
        char title[96], words[64];
        const char *name, *value;
        u32 item = item_on_row(row), alpha = row == selection ? 256U : 205U;
        int y = (int)top + (int)(row - first) * ROOST_ROW_STEP, lit = row == selection, x = 34;
        const struct roost_font *font = lit ? &roost_big : &roost_small;
        int limit;
        name = item_name(item);
        if (!name) continue;
        value = roost_value(item, &name);
        name = roost_label(item, name, title, sizeof(title));
        if (view == VIEW_MENU && row_is_muted(row)) alpha /= 3U;
        if (lit) roost_pill(18, y - 19, right - 6, 38, 0x120c20U, 150U);
        limit = right - x;
        if (value) {
            const char *shown = roost_case(value, words, sizeof(words));
            int width = roost_width(&roost_small, shown);
            if (width > 130) width = 130;
            int end = right - 4;
            if (lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
                (void)roost_text(&roost_small, end - 8, y, ">", 0xffc890U, 256U, 14);
                end -= 16;
                (void)roost_text(&roost_small, end - width - 14, y, "<", 0xffc890U, 256U, 14);
            }
            (void)roost_text(&roost_small, end - width, y, shown, 0xffd9a8U, alpha, width + 2);
            limit = end - width - 22 - x;
        }
        x = roost_text(font, x, y, name, 0xffffffU, alpha, limit);
        if (view != VIEW_FAVORITES && view != VIEW_ADD && is_item_favorite(item) && x < right - 12)
            (void)roost_text(&roost_small, x + 8, y, "*", 0xffd070U, alpha, 16);
        if (view == VIEW_ADD && add_row_is_member(row))
            (void)roost_text(&roost_small, right - 20, y, "*", 0xffd070U, 256U, 16);
    }
    if (first) (void)roost_text(&roost_small, 180, (int)top - 28, "...", 0xffffffU, 150U, 40);
    if (first + rows < count)
        (void)roost_text(&roost_small, 180, (int)(top + (rows - 1U) * ROOST_ROW_STEP) + 26, "...",
                         0xffffffU, 150U, 40);
}

static void roost_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    roost_pill(18, 50, 420, 40, 0x120c20U, 140U);
    if (length) {
        int end = roost_text(&roost_big, 34, 70, text, 0xffffffU, 256U, 380);
        roost_shade(end + 3, 58, 2, 24, 0xffc890U, 256U);
    } else {
        (void)roost_text(&roost_small, 34, 70,
                         roost_case(menu_word[WORD_SEARCH_HINT], text, sizeof(text)),
                         0xffffffU, 170U, 380);
    }
    if (search_length && !search_count) {
        char words[48];
        (void)roost_text(&roost_small, 34, 118,
                         roost_case(menu_word[WORD_NO_MATCH], words, sizeof(words)),
                         0xffffffU, 200U, 380);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        int y = 116 + (int)i * 34;
        u32 row = first + i;
        if (row == selection) roost_pill(18, y - 17, 420, 34, 0x120c20U, 150U);
        (void)roost_text(&roost_small, 34, y, roost_item_name(item_on_row(row), title, sizeof(title)),
                         0xffffffU, row == selection ? 256U : 190U, 390);
    }
    roost_shade(66, 258, 588, 176, 0x120c20U, 130U);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 80 + (int)search_key_column(key) * 56;
        int y = 278 + (int)search_key_row(key) * 40;
        int width = wide ? 112 : 56;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : roost_case(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                         word, sizeof(word));
        if (lit) roost_pill(x + 3, y - 18, width - 6, 36, 0xffc890U, 130U);
        (void)roost_text(&roost_small, x + (width - roost_width(&roost_small, label)) / 2, y, label,
                         0xffffffU, lit ? 256U : 210U, width);
    }
}

/* A game's or a system's emulator and power. */
static void roost_choices(void) {
    char title[96];
    (void)roost_text(&roost_big, 34, 90, roost_item_name(choices.item, title, sizeof(title)),
                     0xffffffU, 256U, 330);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = roost_case(row ? choices_power_text() : choices_core_text(), words,
                                       sizeof(words));
        int y = 190 + (int)row * 86;
        int fixed = !row && !choices.emulators;
        u32 alpha = fixed ? 110U : 256U;
        (void)roost_text(&roost_small, 34, y - 34,
                         roost_case(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                         0xffd9a8U, 230U, 300);
        if (row == selection) roost_pill(18, y - 19, 340, 38, 0x120c20U, 150U);
        (void)roost_text(&roost_small, 58, y, value, 0xffffffU, alpha, 270);
        if (!fixed) {
            (void)roost_text(&roost_small, 36, y, "<", 0xffc890U, alpha, 14);
            (void)roost_text(&roost_small, 338, y, ">", 0xffc890U, alpha, 14);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)roost_text(&roost_small, 34, 340, roost_sentence(note, words, sizeof(words)), 0xffffffU,
                         200U, 330);
    }
}

static void roost_dot(int x, int y, int w, int h, u32 tone) { roost_shade(x, y, w, h, tone, 256U); }
static int roost_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = roost_case(word, title, sizeof(title));
    int width = roost_width(&roost_small, name);
    x -= width;
    (void)roost_text(&roost_small, x, 467, name, 0xffffffU, 180U, width + 4);
    width = roost_width(&roost_small, button);
    x -= width + 6;
    (void)roost_text(&roost_small, x, 467, bird_key_mark(button), 0xffc890U, 256U, width + 4);
    bird_key_over(button, x + width / 2, 467, 14, 0xffc890U, roost_dot);
    return x - 18;
}

/* What the buttons do, bottom right, on the dark of the reeds; what is queued,
 * bottom left. */
static void roost_footer(void) {
    const char *action = selected_action();
    int x = 702;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = roost_hint(x, "B", menu_word[WORD_KEEP]);
        x = roost_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (random_scope() != RANDOM_NONE) x = roost_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = roost_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = roost_hint(x, "A", action);
        if (view != VIEW_MENU || menu_page)
            x = roost_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                               selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        char title[48];
        const char *head = roost_case(menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                    ? WORD_REPLACE : WORD_QUEUED], title, sizeof(title));
        int end = roost_text(&roost_small, 24, 440, head, 0xffd9a8U, 240U, 120);
        (void)roost_text(&roost_small, end + 10, 440, pending_launch_name(&pending_launch),
                         0xffffffU, 240U, 300);
    } else {
        const char *note = selected_note();
        if (note) {
            char words[96];
            (void)roost_text(&roost_small, 24, 467, roost_sentence(note, words, sizeof(words)),
                             0xffd9a8U, 220U, x - 40);
        }
    }
}

/* ---- the frame ---- */

/* The words onto the sky, and where the flock should be. */
static void roost_compose(u32 *shape, int *x, int *y, int *size) {
    int picture = view_takes_pictures() && picture_width && picture_item == selected_game();
    u32 item = view == VIEW_ADD ? add_item : view == VIEW_CHOICES ? choices.item
               : selection < current_count() ? item_on_row(selection) : ITEM_NONE;
    *x = 535, *y = 222, *size = 300;
    *shape = roost_item_shape(item);
    roost_to = roost_base;
    scene_fill(roost_base, 0, RH);
    if (view == VIEW_SEARCH) {
        roost_search();
        *shape = FLOCK_SHAPE_SEARCH, *x = 590, *y = 150, *size = 180;
    } else {
        roost_trail();
        if (view == VIEW_CHOICES) {
            roost_choices();
        } else if (view == VIEW_ADD) {
            char title[96];
            (void)roost_text(&roost_small, 34, 66, roost_item_name(add_item, title, sizeof(title)),
                             0xffd9a8U, 256U, 320);
            roost_list(108U, 7U, ROOST_LIST_END);
        } else {
            roost_list(ROOST_ROW_TOP, ROOST_ROWS, ROOST_LIST_END);
        }
    }
    struct look_lines told;
    int known = view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD &&
                look_lines(&told, in_small);
    if (known) {
        int cx = picture ? RW - 24 - (int)picture_width / 2 : 535;
        const char *word[2] = {told.who, told.what};
        for (int i = 0; i < 2; i++) {
            int w = roost_width(&roost_small, word[i]);
            if (w > 300) w = 300;
            if (word[i][0]) roost_shade(cx - w / 2 - 8, 367 + i * 24, w + 16, 22, 0x120c20U, 150U);
            (void)roost_text(&roost_small, cx - w / 2, 378 + i * 24, word[i], i ? 0xc8b8d8U : 0xffffffU,
                             256U, w);
        }
    }
    if (picture && view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD) {
        int px = RW - 24 - (int)picture_width, py = (known ? 358 : 400) - (int)picture_height;
        roost_shade(px - 4, py - 4, (int)picture_width + 8, (int)picture_height + 8, 0x120c20U, 200U);
        art_draw(roost_base + (u32)py * RW + (u32)px, RW, picture_blocks, picture_width,
                 picture_height);
        *x = 560, *y = 30 + (py - 30) / 2, *size = py - 50 < 200 ? py - 50 : 200;
        if (*size < 90) *size = 90;
    }
    roost_footer();
    roost_status();
}

static void roost_vsync(void) {
    u32 zero = 0U;
    (void)sys_ioctl(fb_fd, ROOST_WAIT_VSYNC, &zero);
}

/* Words and birds, all of it, to the screen. */
static void roost_whole(void) {
    for (u32 i = 0U; i < RW * RH; i += 4U)
        *(flock_four *)(roost_canvas + i) = *(const flock_four *)(roost_base + i);
    flock_drawn_count = 0U;
    flock_draw(roost_canvas);
    for (u32 i = 0U; i < FLOCK_TILES_Y; i++) flock_dirty[i] = 0U;
    roost_vsync();
    for (u32 i = 0U; i < RW * RH; i += 4U)
        *(volatile flock_four *)((volatile u32 *)fb + i) = *(const flock_four *)(roost_canvas + i);
    BIRD_PROFILE_RECTANGLE(0, 0, RW, RH);
    framebuffer_barrier();
}

static void roost_build(void) {
    if (roost_built) return;
    roost_built = 1;
    scene_build();
    flock_prepare();
}

/* A whole new frame, after anything changed. 0: not the handheld's screen, and
 * the plain menu draws itself. */
static int look_frame(void) {
    u32 shape, place;
    int x, y, size;
    u64 now = boot_ms();
    if (!look_screen()) return 0;
    roost_build();
    roost_compose(&shape, &x, &y, &size);
    place = view == VIEW_MENU ? menu_page : (u32)view << 16 | (view == VIEW_GAMES ? active_system : 0U);
    if (!roost_shown) {
        roost_input_ms = now;
        flock_begin(ROOST_BIRDS, flock_shape[shape], x, y, size);
        roost_next_ms = now + ROOST_IDLE_FRAME_MS;
    } else if (!look_may_animate()) {
        /* Before the birds may fly they are simply there, in the new shape. */
        if (shape != roost_at.shape || x != roost_at.x || y != roost_at.y || size != roost_at.size)
            flock_begin(ROOST_BIRDS, flock_shape[shape], x, y, size);
    } else if (shape != roost_at.shape || x != roost_at.x || y != roost_at.y ||
               size != roost_at.size || place != roost_at.place || flock_landing) {
        /* The way the press went: down or up a list, into or out of a place. */
        int dy = selection > roost_at.selection ? 1 : selection < roost_at.selection ? -1 : 0;
        int dx = place != roost_at.place ? (view == VIEW_MENU && !menu_page ? -1 : 1) : 0;
        flock_form(flock_shape[shape], x, y, size, dx, dx ? 0 : dy);
        roost_change_ms = now;
        roost_next_ms = now + ROOST_MOVE_FRAME_MS;
    } else if (selection != roost_at.selection) {
        /* The same shape: a wave runs through it, from the side pressed. */
        flock_ripple(x, y + (selection > roost_at.selection ? -size / 3 : size / 3), 700);
        roost_change_ms = now;
        roost_next_ms = now + ROOST_MOVE_FRAME_MS;
    }
    roost_at.shape = shape, roost_at.place = place, roost_at.selection = selection;
    roost_at.x = x, roost_at.y = y, roost_at.size = size;
    roost_shown = 1;
    roost_whole();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the sky. With the pad already open the whole
 * frame follows at once, so nothing is drawn twice. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    roost_build();
    scene_fill((u32 *)fb, 0, RH);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0; /* every button does what it does in the plain menu */
}

static void look_input(void) { roost_input_ms = boot_ms(); }

static int roost_flying(void) {
    return roost_shown && !flock_still && !menu_dim_level && !saver && look_may_animate();
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!roost_flying()) return timeout_ms;
    wait = roost_next_ms > now ? roost_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* One frame of flight. */
static void roost_tick(void) {
    (void)flock_step();
    flock_erase(roost_canvas, roost_base);
    flock_draw(roost_canvas);
    roost_vsync();
    flock_present((volatile u32 *)fb, roost_canvas, RW);
    framebuffer_barrier();
}

static void look_service(void) {
    u64 now = boot_ms();
    int moving;
    if (look_hold_over(now)) roost_input_ms = now;
    if (!roost_flying() || now < roost_next_ms) return;
    moving = now - roost_change_ms < ROOST_MOVING_MS || flock_landing;
    roost_next_ms = now + (moving ? ROOST_MOVE_FRAME_MS : ROOST_IDLE_FRAME_MS);
    if (!flock_landing && now - roost_input_ms >= ROOST_REST_MS) flock_land();
    roost_tick();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A patch of evening sky with a few birds at its edge; the chosen line rests
 * on a lit pill. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u8 bird[8][2] = {{0, 9}, {16, 4}, {31, 12}, {44, 3}, {58, 15}, {72, 8}, {24, 20}, {50, 25}};
    int h = 116 + v->count * 44, x0 = 170, x1 = 550, top = (RH - h) / 2, bottom = top + h;
    roost_to = (u32 *)(void *)fb;
    roost_shade(x0 - 2, top - 2, x1 - x0 + 4, h + 4, 0x8a93b8U, 256U);
    for (int y = top; y < bottom; y++)
        roost_shade(x0, y, x1 - x0, 1, scene_mix(0x141a30U, 0x4a3350U, (u32)((y - top) * 256 / h)), 256U);
    (void)roost_text(&roost_big, x0 + 24, top + 30, v->title, 0xf4efe6U, 256U, 200);
    if (v->battery[0])
        (void)roost_text(&roost_small, x1 - 116, top + 56, v->battery, 0xb9b4c8U, 256U, 90);
    for (u32 i = 0U; i < 8U; i++) {
        int bx = x1 - 112 + bird[i][0], by = top + 14 + bird[i][1];
        for (int k = 0; k < 5; k++) {
            roost_shade(bx - k, by - k / 2, 2, 2, 0xf4efe6U, 220U);
            roost_shade(bx + k, by - k / 2, 2, 2, 0xf4efe6U, 220U);
        }
    }
    for (int row = 0; row < v->count; row++) {
        int y = top + 68 + row * 44, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? 0x221a30U : 0xf4efe6U;
        if (lit) roost_pill(x0 + 14, y + 2, x1 - x0 - 28, 40, 0xffc27aU, 256U);
        if (row == v->light) {
            (void)roost_text(&roost_small, end - 10, y + 22, ">", tone, 256U, 20), end -= 22;
            end -= roost_width(&roost_small, v->value);
            (void)roost_text(&roost_small, end, y + 22, v->value, tone, 256U, 90);
            (void)roost_text(&roost_small, end - 20, y + 22, "<", tone, 256U, 20), end -= 30;
        }
        (void)roost_text(&roost_big, x0 + 34, y + 22, v->label[row], tone, 256U, end - x0 - 34);
    }
    int x = x0 + 30, y = bottom - 22;
    x = roost_text(&roost_small, x, y, "A ", 0xffc27aU, 256U, 40) + 6;
    x = roost_text(&roost_small, x, y, v->open, 0xb9b4c8U, 256U, 130) + 24;
    x = roost_text(&roost_small, x, y, "B ", 0xffc27aU, 256U, 40) + 6;
    (void)roost_text(&roost_small, x, y, v->back, 0xb9b4c8U, 256U, 130);
    roost_to = roost_base;
    return (struct quick_rect){x0 - 2, top - 2, x1 + 2, bottom + 2};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    roost_to = (u32 *)fb;
    (void)roost_text(&roost_big, 290, 200, goodbye_title(), 0xffffffU, 256U, 500);
}
#endif
