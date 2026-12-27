/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Turnstone: the menu from a seat on an evening train (apps/turnstone/README.md).
 * On Home each root is a station, its name on the platform's sign, and each
 * press rides one stop: the city slides past in three layers and the next sign
 * comes in. Inside, the list is a card on the window and the ride goes on
 * behind it. The line above the window says how far along the list you are.
 * The idea of a menu seen from a train is SenpaiSensei's "Pixel Metro Train", a
 * 3DS theme on Theme Plaza. None of its art, sound or layout is here: the car,
 * the city and every line of this are our own, drawn by code.
 *
 * The menu itself is the launcher's: its tree, lists, buttons, saved places and
 * launches, and a press changes the names in the very frame that answers it.
 * This file only draws. Nothing moves once the ride has ended, a third of a
 * second after a press, and then nothing wakes. It draws 240x160 pixels, each
 * 3x3 on the screen, and writes only the spans that differ.
 * Part of bird-launcher.c.
 *
 * -DTURNSTONE_MOTION=0       the city jumps one stop, no ride
 * -DLOOK_ANIMATE_AFTER_APPS  jump until applications are ready, then ride
 * Both exist to be measured against the plain build. */

#include "scene.h"

#ifndef TURNSTONE_MOTION
#define TURNSTONE_MOTION 1
#endif
#define TS_FRAME_MS 33U
#define TS_ROWS 8U
#define TS_LIST_Y 33
#define TS_PITCH 12

#define TS_TEXT 0xf4ead8U
#define TS_QUIET 0x9fb8b8U
#define TS_WARM 0xffc872U
#define TS_BAR 0xffb84aU
#define TS_INK 0x1c1a24U
#define TS_PANEL 0x10242cU

static u32 ts_frame[TS_W * TS_H];  /* the picture being made */
static u32 ts_shown[TS_W * TS_H];  /* what the screen holds */
static u32 ts_known;               /* 0: the screen holds something else */

/* The game's picture, in screen pixels. */
static struct { u32 x, y, w, h, item; } ts_art, ts_art_drawn;

/* The ride: where the train is and where it is going, in 1/256 of a pixel. */
static struct {
    int pos, goal;
    u64 next;
    u32 key, selection, view, depth;
    int drawn, back;
} ts = {.key = 0xffffffffU};

/* ---- letters ---- */

/* The letter's eight rows of five points: the mark, then the seven. */
static void ts_letter_rows(u32 code, u8 *rows) {
    for (u32 i = 0U; i < 8U; i++) rows[i] = 0U;
    if (bird_key_rows(code, rows)) return;
    if (code == ' ') return;
    if (language_byte((char)code)) {
        if (code < 0x20U && code <= menu_glyphs[0])
            for (u32 i = 0U; i < 8U; i++) rows[i] = menu_glyphs[1U + (code - 1U) * 8U + i];
        return;
    }
    /* Two the launcher's font lacks. */
    if (code == '_') {
        rows[7] = 31U;
        return;
    }
    const struct glyph *glyph = find_glyph(code == '<' ? '>' : (char)code);
    for (u32 i = 0U; i < 7U; i++) {
        u32 row = glyph->row[i];
        if (code == '<')
            row = (row & 1U) << 4 | (row & 2U) << 2 | (row & 4U) | (row & 8U) >> 2 | (row & 16U) >> 4;
        rows[i + 1U] = (u8)row;
    }
    if (code - 'a' < sizeof(font_mark)) rows[0] = font_mark[code - 'a'];
}

/* How many letter places a text takes. A wide letter takes two. */
static int ts_length(const char *text) {
    int places = 0;
    for (; *text; text++, places++)
        if (language_byte(*text) && (u8)*text < 0x20U && (u8)*text > menu_glyphs[0] && text[1]) {
            text++;
            places++;
        }
    return places;
}

/* Text whose capitals begin at y + 1, at most limit places, ".." where it is
 * cut. Returns the x after it. */
static int ts_text(int x, int y, const char *text, u32 tone, int limit) {
    int cut, end;
    if (limit <= 0) return x;
    cut = ts_length(text) > limit;
    end = x + 6 * (cut ? (limit > 2 ? limit - 2 : 0) : limit);
    while (*text && x < end) {
        u32 code = (u8)*text++;
        if (language_byte((char)code) && code < 0x20U && code > menu_glyphs[0] &&
            (u8)*text >= 0x80U) {
            /* A wide glyph: 12x12 points over two places. */
            u32 glyph = (code - menu_glyphs[0] - 1U) * 128U + ((u8)*text++ - 0x80U);
            const u8 *wide = menu_glyphs + 1U + menu_glyphs[0] * 8U + glyph * 24U;
            for (int row = 0; glyph < menu_wide_glyphs && row < 12; row++) {
                u32 bits = (u32)wide[row * 2] | (u32)wide[row * 2 + 1] << 8;
                for (int i = 0; i < 12; i++)
                    if (bits >> (11 - i) & 1U) ts_put(ts_frame, x + i, y - 2 + row, tone);
            }
            x += 12;
            continue;
        }
        u8 rows[8];
        ts_letter_rows(code, rows);
        for (int row = 0; row < 8; row++)
            for (int i = 0; i < 5; i++)
                if (rows[row] >> (4 - i) & 1U) ts_put(ts_frame, x + i, y + row, tone);
        x += 6;
    }
    if (cut && limit > 2) x = ts_text(x, y, "..", tone, 2);
    return x;
}

/* Ends at end. Returns where it begins. */
static int ts_text_end(int end, int y, const char *text, u32 tone) {
    int x = end - 6 * ts_length(text);
    (void)ts_text(x < 0 ? 0 : x, y, text, tone, 39);
    return x;
}

/* ---- the screen ---- */

static void ts_forget(void) { ts_known = 0U; }

/* A run of one screen row. */
static void ts_span(u32 row, u32 from, u32 end, const u32 *line) {
    volatile u32 *to = (volatile u32 *)(fb + (u64)row * RG34XX_FB_STRIDE);
    if (from >= end) return;
    if (from & 1U) to[from] = line[from], from++;
    for (; from + 1U < end; from += 2U)
        *(volatile u64 *)(to + from) = *(const u64 *)(line + from);
    if (from < end) to[from] = line[from];
}

/* Writes what differs, three screen pixels to each of ours, around the game's
 * picture. */
static void ts_present(void) {
    static u32 line[RG34XX_FB_WIDTH] __attribute__((aligned(16)));
    for (u32 y = 0U; y < TS_H; y++) {
        const u32 *now = ts_frame + y * TS_W;
        u32 *was = ts_shown + y * TS_W;
        u32 a = 0U, b = TS_W;
        if (ts_known) {
            while (a < b && now[a] == was[a]) a++;
            while (b > a && now[b - 1U] == was[b - 1U]) b--;
        }
        if (a == b) continue;
        for (u32 x = a; x < b; x++) {
            u32 tone = now[x];
            was[x] = tone;
            line[3U * x] = line[3U * x + 1U] = line[3U * x + 2U] = tone;
        }
        for (u32 row = 3U * y; row < 3U * y + 3U; row++) {
            u32 from = 3U * a, end = 3U * b;
            if (ts_art_drawn.w && row - ts_art_drawn.y < ts_art_drawn.h) {
                u32 left = ts_art_drawn.x, right = left + ts_art_drawn.w;
                ts_span(row, from, end < left ? end : left, line);
                from = from > right ? from : right;
            }
            ts_span(row, from, end, line);
        }
        BIRD_PROFILE_RECTANGLE((int)(3U * a), (int)(3U * y), (int)(3U * (b - a)), 3);
    }
    ts_known = 1U;
    framebuffer_barrier();
}

static void ts_show(void) {
#ifdef TURNSTONE_ALWAYS_WHOLE /* the test's: nothing may differ */
    ts_known = 0U;
#endif
    int moved = ts_art.w != ts_art_drawn.w || ts_art.h != ts_art_drawn.h ||
                ts_art.item != ts_art_drawn.item;
    /* Another picture or none: what was under the old one is written again. */
    if (moved) ts_known = 0U;
    int draw = !ts_known;
    ts_art_drawn.x = ts_art.x, ts_art_drawn.y = ts_art.y;
    ts_art_drawn.w = ts_art.w, ts_art_drawn.h = ts_art.h;
    ts_art_drawn.item = ts_art.item;
    ts_present();
    if (draw && ts_art.w) {
        art_draw((u32 *)(fb + (u64)ts_art.y * RG34XX_FB_STRIDE) + ts_art.x, RG34XX_FB_WIDTH,
                 picture_blocks, ts_art.w, ts_art.h);
        framebuffer_barrier();
    }
}

/* ---- the list ---- */

/* A row's name, and its value if it is a setting or a figure. */
static const char *ts_row_name(u32 item, char *label, u32 size, const char **value) {
    const char *name = item_name(item);
    *value = 0;
    if (!name || item < ITEM_NODE || item >= ITEM_SYSTEM) return name;
    const struct menu_node *node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return name;
    const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                       : info_text[node->target];
    u64 length = string_length(node->label);
    if (!text[0] || length >= string_length(text) || length >= size) return name;
    for (u64 i = 0U; i < length; i++) label[i] = node->label[i];
    label[length] = 0;
    *value = text + length;
    while (**value == ':' || **value == ' ') (*value)++;
    return label;
}

/* One row. end: the right edge of the words. */
static void ts_entry(u32 index, int y, int end) {
    u32 item = item_on_row(index);
    const char *value;
    char label[64];
    const char *name = ts_row_name(item, label, sizeof(label), &value);
    int lit = index == selection;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 tone = lit ? TS_INK : muted ? 0x6f8a90U : TS_TEXT;
    if (!name) return;
    if (lit) {
        ts_box(ts_frame, 13, y - 2, end - 12, 11, TS_BAR, 256U);
        ts_box(ts_frame, 10, y + 1, 3, 5, TS_BAR, 256U);
    }
    if (value) {
        int changes = lit && item >= ITEM_NODE &&
                      menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING;
        u32 ink = lit ? TS_INK : TS_WARM;
        if (changes) {
            (void)ts_text(end - 5, y, ">", ink, 1);
            end -= 8;
        }
        end = ts_text_end(end, y, value, ink);
        if (changes) end = ts_text_end(end - 3, y, "<", ink);
        end -= 6;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        (void)ts_text(end - 5, y, "*", lit ? TS_INK : 0xff9aa8U, 1);
        end -= 9;
    }
    (void)ts_text(16, y, name, tone, (end - 16) / 6);
    /* A name too long for its row is told on under the window: nothing
     * scrolls, so nothing wakes for it. */
    if (lit && ts_length(name) > (end - 16) / 6 && !language_byte(name[0])) {
        const char *rest = name + ((end - 16) / 6 - 2);
        (void)ts_text(8, 139, "..", TS_WARM, 2);
        (void)ts_text(20, 139, rest, TS_WARM, 35);
    }
}

static void ts_list(int top, u32 rows, int end) {
    u32 count = current_count(), first;
    if (!count) {
        if (view != VIEW_MENU) (void)ts_text(16, top, menu_word[WORD_LOADING], TS_WARM, 22);
        return;
    }
    /* Fewer rows than the launcher's page fit: it is cut in two. */
    first = viewport_first(view, selection);
    if (selection - first >= rows) first += rows;
    for (u32 i = 0U; i < rows && first + i < count && first + i < viewport_first(view, selection) + MENU_PAGE_ROWS; i++)
        ts_entry(first + i, top + (int)i * TS_PITCH, end);
}

/* Where we are, at the top of the car. */
static const char *ts_title(void) {
    if (view == VIEW_SEARCH) return menu_word[WORD_SEARCH_HINT];
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    return menu_node[node].label;
}

/* The line over the window: a dot for each stop, or for a long list a train on
 * the line and the numbers. */
static void ts_route(void) {
    u32 count = view == VIEW_SEARCH || view == VIEW_CHOICES ? 0U : current_count();
    int left = 12, right = 228;
    char text[24];
    if (count > 24U) {
        u32 length = append_number(text, 0U, selection + 1U);
        text[length++] = '/';
        length = append_number(text, length, count);
        text[length] = 0;
        right = ts_text_end(232, 14, text, TS_QUIET) - 8;
    }
    ts_box(ts_frame, left, 17, right - left, 1, 0x5f8288U, 256U);
    if (!count) return;
    if (count <= 24U) {
        for (u32 i = 0U; i < count; i++) {
            int x = count > 1U ? left + (int)(i * (u32)(right - left - 3) / (count - 1U)) : 120;
            if (i == selection) ts_box(ts_frame, x - 1, 15, 5, 5, TS_BAR, 256U);
            else ts_box(ts_frame, x, 16, 3, 3, TS_QUIET, 256U);
        }
    } else {
        int x = left + (int)((u64)selection * (u32)(right - left - 9) / (count - 1U));
        ts_box(ts_frame, x, 14, 9, 6, TS_BAR, 256U);
        ts_box(ts_frame, x + 6, 15, 2, 2, TS_INK, 256U);
        ts_box(ts_frame, x + 1, 20, 2, 1, TS_BAR, 256U);
        ts_box(ts_frame, x + 6, 20, 2, 1, TS_BAR, 256U);
    }
}

static void ts_mark_fill(int x, int y, int w, int h, u32 colour) { ts_box(ts_frame, x / 2, y / 2, (w + 1) / 2, (h + 1) / 2, colour, 256U); }

static void ts_header(void) {
    char text[8];
    int end = 232;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        end = ts_text_end(end, 2, text, charging_state == 1 ? 0x9be08cU : TS_QUIET) - 6;
    }
    end = draw_bar_marks(ts_mark_fill, end * 2, 2, TS_QUIET) / 2;
    (void)ts_text(8, 2, ts_title(), TS_WARM, (end - 8) / 6);
    ts_route();
}

/* ---- the station sign ---- */

/* The mask of a letter, twice its size. */
static void ts_big(int x, int y, const char *text, u32 tone, int limit) {
    for (; *text && limit > 0; limit--) {
        u32 code = (u8)*text++;
        u8 rows[8];
        if (language_byte((char)code) && code < 0x20U && code > menu_glyphs[0] &&
            (u8)*text >= 0x80U) {
            text++; /* wide glyphs take the small letters instead (ts_name) */
            continue;
        }
        ts_letter_rows(code, rows);
        for (int row = 0; row < 8; row++)
            for (int i = 0; i < 5; i++)
                if (rows[row] >> (4 - i) & 1U)
                    ts_box(ts_frame, x + 2 * i, y + 2 * row, 2, 2, tone, 256U);
        x += 12;
    }
}

static int ts_has_wide(const char *text) {
    for (; *text; text++)
        if (language_byte(*text) && (u8)*text < 0x20U && (u8)*text > menu_glyphs[0]) return 1;
    return 0;
}

/* A name in the middle of the sign: large on one line or two, small if it is
 * still too long. Lines break between words. */
static void ts_name(int middle, int y, const char *name, u32 tone) {
    int length = ts_length(name);
    if (length <= 15 && !ts_has_wide(name)) {
        ts_big(middle - 6 * length + 1, y + 5, name, tone, 15);
        return;
    }
    int room = ts_has_wide(name) ? 29 : length <= 30 ? 15 : 29, big = room == 15;
    int cut = length;
    if (length > room) {
        cut = room;
        while (cut > room / 2 && name[cut] != ' ') cut--;
        if (name[cut] != ' ') cut = room;
    }
    char first[40];
    int n = 0;
    for (; n < cut && name[n] && n < 39; n++) first[n] = name[n];
    first[n] = 0;
    const char *rest = name + n;
    while (*rest == ' ') rest++;
    if (big) {
        ts_big(middle - 6 * ts_length(first) + 1, y, first, tone, 15);
        ts_big(middle - 6 * (ts_length(rest) > 15 ? 15 : ts_length(rest)) + 1, y + 17, rest, tone, 15);
    } else {
        (void)ts_text(middle - 3 * ts_length(first), y + 6, first, tone, 29);
        if (*rest)
            (void)ts_text(middle - 3 * (ts_length(rest) > 29 ? 29 : ts_length(rest)), y + 18, rest,
                          tone, 29);
    }
}

/* Home: the platform's sign. shift: how far it still has to come. */
static void ts_sign(int shift) {
    const char *value;
    char label[64];
    u32 count = current_count();
    const char *name = count ? ts_row_name(item_on_row(selection), label, sizeof(label), &value) : 0;
    int x = 32 + shift, y = 76, middle = x + 88;
    if (!name) return;
    ts_box(ts_frame, x + 22, y + 48, 3, TS_GY + TS_GH - y - 48, 0x2a2038U, 256U);
    ts_box(ts_frame, x + 151, y + 48, 3, TS_GY + TS_GH - y - 48, 0x2a2038U, 256U);
    ts_box(ts_frame, x - 1, y - 1, 178, 50, TS_INK, 256U);
    ts_box(ts_frame, x, y, 176, 48, 0xf6efdcU, 256U);
    ts_box(ts_frame, x, y + 34, 176, 3, 0xe06a4aU, 256U);
    ts_name(middle, y + (value ? 1 : 5), name, row_is_muted(selection) ? 0x8a8478U : TS_INK);
    if (value) (void)ts_text(middle - 3 * ts_length(value), y + 24, value, 0xb0482eU, 30);
    if (count > 1U) {
        const char *other = item_name(item_on_row((selection + count - 1U) % count));
        if (other) {
            (void)ts_text(x + 4, y + 39, "<", 0x6a6458U, 1);
            (void)ts_text(x + 12, y + 39, other, 0x6a6458U, 13);
        }
        other = item_name(item_on_row((selection + 1U) % count));
        if (other) {
            int wide = ts_length(other) > 13 ? 13 : ts_length(other);
            (void)ts_text(x + 163 - 6 * wide, y + 39, other, 0x6a6458U, 13);
            (void)ts_text(x + 167, y + 39, ">", 0x6a6458U, 1);
        }
    }
}

/* A game without a picture gets a poster on the platform: its first letters on
 * a colour of its own. */
static void ts_poster(int shift, u32 item) {
    static const u32 paint[] = {0x2f6f7a, 0xa8483c, 0x3f5a9a, 0x6a4a86, 0x8a6a2a, 0x3f7a4a};
    const char *name = item_name(item);
    char letters[3] = {0, 0, 0};
    u32 hash = 2166136261U, n = 0U;
    int x = 166 + shift, y = 46;
    if (!name) return;
    for (u32 i = 0U; name[i]; i++) {
        hash = (hash ^ (u8)name[i]) * 16777619U;
        if (n < 2U && (u8)name[i] > ' ' && !language_byte(name[i]) && name[i] != '(' &&
            (!i || name[i - 1U] == ' '))
            letters[n++] = name[i];
    }
    ts_box(ts_frame, x + 27, y + 66, 3, 54, 0x2a2038U, 256U);
    ts_box(ts_frame, x - 1, y - 1, 60, 70, TS_INK, 256U);
    ts_box(ts_frame, x, y, 58, 68, 0xf6efdcU, 256U);
    ts_box(ts_frame, x + 4, y + 4, 50, 60, paint[hash % 6U], 256U);
    ts_box(ts_frame, x + 4, y + 48, 50, 3, 0xf6efdcU, 180U);
    ts_box(ts_frame, x + 4, y + 54, 50, 3, 0xf6efdcU, 110U);
    ts_big(x + 30 - (int)n * 6, y + 18, letters, 0xf6efdcU, 2);
}

/* ---- search, choices and the hints ---- */

static void ts_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)ts_text(16, 31, text, TS_TEXT, 24);
    if (search_length) {
        if (search_count) {
            length = append_number(text, 0U, search_count);
            text[length] = 0;
            (void)ts_text_end(224, 31, text, TS_QUIET);
        } else {
            (void)ts_text(16, 45, menu_word[WORD_NO_MATCH], TS_WARM, 34);
        }
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        ts_entry(first + i, 43 + (int)i * 11, 224);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = 16 + (int)search_key_column(key) * 22;
        int y = 90 + (int)search_key_row(key) * 11;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = !wide ? letter
                           : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        if (lit) ts_box(ts_frame, x - 3, y - 2, wide ? 45 : 11, 11, TS_BAR, 256U);
        (void)ts_text(x, y, word, lit ? TS_INK : TS_TEXT, wide ? 7 : 1);
    }
}

/* A game's or a system's emulator and power. */
static void ts_choices(void) {
    const char *note = choices_note();
    (void)ts_text(16, 33, item_name(choices.item), TS_TEXT, 34);
    for (u32 row = 0U; row < current_count(); row++) {
        int y = 50 + (int)row * 30, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 tone = lit ? TS_INK : fixed ? TS_QUIET : TS_TEXT;
        (void)ts_text(16, y, menu_word[row ? WORD_POWER : WORD_EMULATOR], TS_WARM, 30);
        if (lit) ts_box(ts_frame, 13, y + 11, 214, 11, TS_BAR, 256U);
        (void)ts_text(30, y + 13, row ? choices_power_text() : choices_core_text(), tone, 30);
        if (!fixed) {
            (void)ts_text(18, y + 13, "<", tone, 1);
            (void)ts_text(218, y + 13, ">", tone, 1);
        }
    }
    if (note) (void)ts_text(16, 116, note, TS_WARM, 34);
}

/* What the buttons do, along the bottom, and what is queued above it. */
static int ts_key(int x, const char *button, const char *word) {
    if (x > 204) return x;
    x = ts_text(x, 150, bird_key_ascii(button), TS_BAR, 1) + 3;
    return ts_text(x, 150, word, TS_QUIET, (240 - x) / 6) + 9;
}

static void ts_footer(void) {
    const char *action = selected_action();
    int x = 8;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = ts_key(x, "B", menu_word[WORD_KEEP]);
        (void)ts_key(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (view != VIEW_MENU || menu_page)
            x = ts_key(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                         selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (action) x = ts_key(x, "A", action);
        if (selected_can_be_favorite())
            x = ts_key(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) (void)ts_key(x, "X", menu_word[WORD_RANDOM]);
    }
    /* A game's details run along the same strip as the menu's notes. */
    struct look_lines told;
    if (pending_launch.kind == PENDING_LAUNCH_NONE && view != VIEW_SEARCH &&
        view != VIEW_CHOICES && view != VIEW_ADD && !selected_note() && look_lines(&told, 0)) {
        char line[120];
        (void)join_facts(line, sizeof(line), told.who, " - ", told.what);
        /* Too long for the line: the players go first. */
        if (string_length(line) > 37U)
            for (u64 i = string_length(line); i && line[i - 1U] != '-'; i--)
                if (line[i - 1U] == ',') { line[i - 1U] = 0; break; }
        ts_box(ts_frame, 0, 137, TS_W, 11, 0x1d3a44U, 256U);
        (void)ts_text(8, 139, line, TS_WARM, 37);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE ||
        (view != VIEW_SEARCH && view != VIEW_CHOICES && selected_note())) {
        ts_box(ts_frame, 0, 137, TS_W, 11, 0x1d3a44U, 256U);
        if (pending_launch.kind != PENDING_LAUNCH_NONE) {
            int at = ts_text(8, 139, menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                   ? WORD_REPLACE : WORD_QUEUED], TS_WARM, 10);
            (void)ts_text(at + 6, 139, pending_launch_name(&pending_launch), TS_TEXT,
                          (232 - at - 6) / 6);
        } else {
            (void)ts_text(8, 139, selected_note(), TS_WARM, 37);
        }
    }
}

/* ---- the frame ---- */

static int ts_at_home(void) { return view == VIEW_MENU && !menu_page; }

/* How far the sign still has to come in: with the ride, never off the screen. */
static int ts_shift(void) {
    int shift = (ts.goal - ts.pos) / 256 * 28 / TS_STOP;
    return shift > 28 ? 28 : shift < -28 ? -28 : shift;
}

static void ts_compose(void) {
    int lean = (ts.goal - ts.pos) / (256 * 7);
    int picture = view_takes_pictures() && picture_width && picture_item == selected_game();
    u32 game = view_takes_pictures() ? selected_game() : ITEM_NONE;
    lean = lean > 7 ? 7 : lean < -7 ? -7 : lean;
    ts_art.w = ts_art.h = ts_art.item = 0U;
    ts_car(ts_frame);
    ts_window(ts_frame, ts.pos / 256, lean);
    ts_header();
    if (ts_at_home() && view != VIEW_CHOICES) {
        ts_sign(ts_shift());
    } else if (view == VIEW_SEARCH) {
        ts_box(ts_frame, 10, 28, 220, 104, TS_PANEL, 236U);
        ts_search();
    } else if (view == VIEW_CHOICES) {
        ts_box(ts_frame, 10, 28, 220, 104, TS_PANEL, 236U);
        ts_choices();
    } else {
        int games = game != ITEM_NONE && view != VIEW_ADD;
        int right = games ? 156 : 228, end = right - 4;
        if (games && picture) {
            /* Never wider than half the screen: the list keeps its names. */
            ts_art.w = picture_width, ts_art.h = picture_height, ts_art.item = picture_item;
            ts_art.x = RG34XX_FB_WIDTH - 30U - picture_width, ts_art.y = 96U;
            if (ts_art.y + picture_height > 396U) ts_art.y = 396U - picture_height;
            int edge = (int)(ts_art.x / 3U) - 5;
            if (edge < right) right = edge, end = right - 4;
        }
        ts_box(ts_frame, 10, 28, right - 10, 104, TS_PANEL, 232U);
        if (games && !picture) ts_poster(ts_shift(), game);
        if (picture)
            ts_box(ts_frame, (int)(ts_art.x / 3U) - 1, (int)(ts_art.y / 3U) - 1,
                   (int)((ts_art.w + 5U) / 3U) + 2, (int)((ts_art.h + 5U) / 3U) + 2, TS_INK, 256U);
        if (view == VIEW_ADD) {
            (void)ts_text(16, TS_LIST_Y, item_name(add_item), TS_QUIET, 34);
            ts_list(TS_LIST_Y + 14, 7U, end);
        } else {
            ts_list(TS_LIST_Y, TS_ROWS, end);
        }
    }
    ts_footer();
}

/* ---- the ride ---- */

/* A ride answers a press, so it starts at once, card or no card. The other
 * variant waits for applications, to be measured against this one. */
static int ts_may_ride(void) {
#if !TURNSTONE_MOTION
    return 0;
#elif defined(LOOK_ANIMATE_AFTER_APPS)
    return look_may_animate();
#else
    return 1;
#endif
}

static void ts_step(void) {
    int left = ts.goal - ts.pos;
    ts.pos += left * 80 / 256;
    left = ts.goal - ts.pos;
    if (left > -384 && left < 384) ts.pos = ts.goal;
}

/* What the press asks of the train: a stop on or back, two when a page is
 * opened or left. */
static void ts_follow(void) {
    u32 key = view_code(), count = current_count();
    int ride = 0;
    if (ts.key != 0xffffffffU) {
        if (key != ts.key) {
            ride = ts.back ? -2 : 2;
        } else if (selection != ts.selection && selection != SEARCH_KEYS &&
                   ts.selection != SEARCH_KEYS) {
            /* From the last row to the first is one stop on. */
            int on = selection > ts.selection;
            u32 by = on ? selection - ts.selection : ts.selection - selection;
            if (count > 2U && by == count - 1U) on = !on;
            ride = on ? 1 : -1;
        }
    }
    ts.back = 0;
    ts.key = key;
    ts.selection = selection;
    if (!ride) return;
    ts.goal += ride * TS_STOP * 256;
    /* Held down, the train keeps up: never more than two stops behind. */
    if (ts.goal - ts.pos > 2 * TS_STOP * 256) ts.pos = ts.goal - 2 * TS_STOP * 256;
    if (ts.pos - ts.goal > 2 * TS_STOP * 256) ts.pos = ts.goal + 2 * TS_STOP * 256;
    /* Keep the numbers small: the strips repeat every 1920 pixels together. */
    while (ts.goal < 0) ts.goal += 1920 * 256, ts.pos += 1920 * 256;
    while (ts.goal >= 3840 * 256) ts.goal -= 1920 * 256, ts.pos -= 1920 * 256;
    if (!ts_may_ride()) ts.pos = ts.goal;
    else ts_step(); /* one step already, so the first frame shows the press */
}

/* A whole new frame, after anything changed. 0: not the handheld's screen, and
 * the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    ts_follow();
    ts_compose();
    ts_show();
    ts.drawn = 1;
    ts.next = boot_ms() + TS_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the car and the view, without names. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ts_car(ts_frame);
    ts_window(ts_frame, 0, 0);
    ts_known = 0U;
    ts_present();
    pending_render_invalid = 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    ts.back = code == BTN_SOUTH;
    *redraw = 0;
    return 0; /* every button does what it does in the plain menu */
}

static void look_input(void) {}

static int ts_riding(void) {
    return ts.drawn && !saver && !menu_dim_level && ts.pos != ts.goal;
}

static void ts_ride_frame(void) {
    ts_step();
    ts_compose();
    ts_show();
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!ts_riding()) return timeout_ms;
    wait = ts.next > now ? ts.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now);
    if (!ts_riding() || now < ts.next) return;
    ts.next = now + TS_FRAME_MS;
    ts_ride_frame();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A board of stops as on the train: one line runs down it, and the chosen stop
 * is filled. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 42 + v->count * 15, x0 = 40, x1 = 200, top = (TS_H - h) / 2, bottom = top + h;
    u32 *back = (u32 *)(void *)fb; /* what the panel covers, kept meanwhile */
    for (int i = 0; i < TS_W * TS_H; i++) back[i] = ts_frame[i];
    ts_box(ts_frame, x0 - 2, top - 2, x1 - x0 + 4, h + 4, TS_WARM, 256U);
    ts_box(ts_frame, x0, top, x1 - x0, h, TS_PANEL, 256U);
    ts_box(ts_frame, x0 + 8, top + 18, x1 - x0 - 16, 1, TS_QUIET, 256U);
    ts_box(ts_frame, x0 + 9, top + 28, 1, (v->count - 1) * 15 + 1, TS_WARM, 256U);
    (void)ts_text(x0 + 10, top + 8, v->title, TS_WARM, 14);
    if (v->battery[0]) (void)ts_text_end(x1 - 10, top + 8, v->battery, TS_QUIET);
    for (int row = 0; row < v->count; row++) {
        int y = top + 22 + row * 15, lit = row == v->at, end = x1 - 14;
        u32 tone = lit ? TS_INK : TS_TEXT;
        if (lit) ts_box(ts_frame, x0 + 13, y, x1 - x0 - 21, 14, TS_BAR, 256U);
        ts_box(ts_frame, x0 + 7, y + 4, 5, 5, lit ? TS_BAR : TS_WARM, 256U);
        if (!lit) ts_box(ts_frame, x0 + 8, y + 5, 3, 3, TS_PANEL, 256U);
        if (row == v->light) {
            end = ts_text_end(end, y + 3, ">", tone) - 3;
            end = ts_text_end(end, y + 3, v->value, tone) - 3;
            end = ts_text_end(end, y + 3, "<", tone) - 4;
        }
        (void)ts_text(x0 + 16, y + 3, v->label[row], tone, (end - x0 - 16) / 6);
    }
    int x = ts_text(x0 + 10, bottom - 14, "A ", TS_WARM, 3);
    x = ts_text(x, bottom - 14, v->open, TS_QUIET, 10) + 10;
    x = ts_text(x, bottom - 14, "B ", TS_WARM, 3);
    (void)ts_text(x, bottom - 14, v->back, TS_QUIET, 10);
    struct quick_rect at = {x0 - 4, top - 4, x1 + 4, bottom + 4};
    quick_art3(ts_frame, TS_W, at);
    for (int i = 0; i < TS_W * TS_H; i++) ts_frame[i] = back[i];
    return (struct quick_rect){0, 0, 0, 0};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    (void)ts_text(99, 14, goodbye_word, 0xf4e6c8U, 120);
    ts_known = 0U;
    ts_present();
}
#endif
