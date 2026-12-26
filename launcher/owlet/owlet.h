/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Owlet: a rainy window with a small owl on its sill, and an ordinary list
 * beside it (apps/owlet/README.md). Rain, steam, a neon sign and the owl move;
 * the light outside follows the clock. A minute after the last press
 * everything holds still and nothing wakes. The idea of a living pixel scene
 * behind a menu is qylock's, by Darkkal44 (github.com/Darkkal44/qylock). None
 * of its code or art is here.
 *
 * The menu itself is the launcher's: its tree, lists, buttons, saved places and
 * launches. This file only draws. It draws 240x160 pixels, each 3x3 on the
 * screen, keeps what the screen shows and writes only the spans that differ.
 * Part of bird-launcher.c. */

#include "../xmbird/zones.generated.h"
#include "scene.h"

#ifndef OWLET_REST_MS
#define OWLET_REST_MS 60000U  /* after the last press. 0: nothing ever moves */
#endif
#define OWLET_FRAME_MS 100U
#define OW_ZONE_CACHE "/run/bird/owlet-zone"

#define OW_ROWS 9U
#define OW_LIST_Y 20
#define OW_PITCH 12

#define OW_TEXT 0xf4ead8U
#define OW_QUIET 0x9d8f9fU
#define OW_WARM 0xffd29aU
#define OW_BAR 0xf2b866U
#define OW_INK 0x1d1420U
#define OW_PANEL 0x140e1cU

static u32 ow_frame[OW_W * OW_H];  /* the picture being made */
static u32 ow_shown[OW_W * OW_H];  /* what the screen holds */
static u32 ow_known;               /* 0: the screen holds something else */
static u64 ow_input_ms, ow_next_ms;
static u32 ow_tick;
static int ow_drawn, ow_window;    /* ow_window: the glass is in view */

/* The game's picture, in screen pixels. */
static struct { u32 x, y, w, h, item; } ow_art, ow_art_drawn;

/* ---- the time, in the Clock app's zone ---- */

static struct { char zone[64]; u8 known; } ow_clock;

/* Days since 1970 to a year (H. Hinnant's civil_from_days). */
static u32 ow_year(long seconds) {
    long z = seconds / 86400 + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    return (u32)(yoe + era * 400 + (mp >= 10 ? 1 : 0));
}

static long ow_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    return era * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long ow_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = ow_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? ow_days((long)year + 1, 1, 1) : ow_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static __attribute__((noinline, minsize)) long ow_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = ow_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = ow_year(utc + rule->std * 60L);
    start = ow_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = ow_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* Minutes since local midnight. */
static u32 ow_minute(void) {
#ifdef OWLET_HOUR /* for films and pictures */
    return OWLET_HOUR * 60U;
#else
    struct timespec now = {0, 0};
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    long local = (long)now.sec + ow_offset((long)now.sec);
    if (local < 0) local = 0;
    return (u32)(local % 86400 / 60);
#endif
}

/* The zone as it was this boot, so that the menu after a game is right from its
 * first picture. In memory. */
static __attribute__((noinline, minsize)) void ow_recall_zone(void) {
    long count = read_small_file(OW_ZONE_CACHE, ow_clock.zone, sizeof(ow_clock.zone) - 1U);
    ow_clock.zone[count > 0 ? count : 0] = 0;
}

/* The Clock app's zone, read once, when the card is there. 1: it is another. */
static __attribute__((noinline, minsize)) int ow_read_zone(void) {
    char text[1024], zone[64];
    u32 n = 0U, differs = 0U;
    long count, fd;
    ow_clock.known = 1U;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            for (n = 0U; n + 1U < sizeof(zone) && at + 5 + (long)n < count && line[5 + n] > ' '; n++)
                zone[n] = line[5 + n];
        }
        while (at < count && text[at] != '\n') at++;
        at++;
    }
    zone[n] = 0;
    for (u32 i = 0U; i <= n; i++) {
        if (ow_clock.zone[i] != zone[i]) differs = 1U;
        ow_clock.zone[i] = zone[i];
    }
    if (differs) {
        fd = fixed_create(OW_ZONE_CACHE, O_WRONLY | O_CREAT | O_TRUNC, 0600);
        if (fd >= 0) {
            (void)sys_write((int)fd, zone, n);
            sys_close((int)fd);
        }
    }
    return (int)differs;
}

/* ---- letters ---- */

/* The letter's eight rows of five points: the mark, then the seven. */
static void ow_letter_rows(u32 code, u8 *rows) {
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
static int ow_length(const char *text) {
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
static int ow_text(int x, int y, const char *text, u32 tone, int limit) {
    int cut, end;
    if (limit <= 0) return x;
    cut = ow_length(text) > limit;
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
                    if (bits >> (11 - i) & 1U) ow_put(ow_frame, x + i, y - 2 + row, tone);
            }
            x += 12;
            continue;
        }
        u8 rows[8];
        ow_letter_rows(code, rows);
        for (int row = 0; row < 8; row++)
            for (int i = 0; i < 5; i++)
                if (rows[row] >> (4 - i) & 1U) ow_put(ow_frame, x + i, y + row, tone);
        x += 6;
    }
    if (cut && limit > 2) x = ow_text(x, y, "..", tone, 2);
    return x;
}

/* Ends at end. Returns where it begins. */
static int ow_text_end(int end, int y, const char *text, u32 tone) {
    int x = end - 6 * ow_length(text);
    (void)ow_text(x < 0 ? 0 : x, y, text, tone, 39);
    return x;
}

/* ---- the screen ---- */

static void ow_forget(void) { ow_known = 0U; }

/* A run of one screen row. */
static void ow_span(u32 row, u32 from, u32 end, const u32 *line) {
    volatile u32 *to = (volatile u32 *)(fb + (u64)row * RG34XX_FB_STRIDE);
    if (from >= end) return;
    if (from & 1U) to[from] = line[from], from++;
    for (; from + 1U < end; from += 2U)
        *(volatile u64 *)(to + from) = *(const u64 *)(line + from);
    if (from < end) to[from] = line[from];
}

/* Writes what differs, three screen pixels to each of ours, around the game's
 * picture. */
static void ow_present(void) {
    static u32 line[RG34XX_FB_WIDTH] __attribute__((aligned(16)));
    for (u32 y = 0U; y < OW_H; y++) {
        const u32 *now = ow_frame + y * OW_W;
        u32 *was = ow_shown + y * OW_W;
        u32 a = 0U, b = OW_W;
        if (ow_known) {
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
            if (ow_art_drawn.w && row - ow_art_drawn.y < ow_art_drawn.h) {
                u32 left = ow_art_drawn.x, right = left + ow_art_drawn.w;
                ow_span(row, from, end < left ? end : left, line);
                from = from > right ? from : right;
            }
            ow_span(row, from, end, line);
        }
        BIRD_PROFILE_RECTANGLE((int)(3U * a), (int)(3U * y), (int)(3U * (b - a)), 3);
    }
    ow_known = 1U;
    framebuffer_barrier();
}

static void ow_show(void) {
    int moved = ow_art.w != ow_art_drawn.w || ow_art.h != ow_art_drawn.h ||
                ow_art.item != ow_art_drawn.item;
    /* Another picture or none: what was under the old one is written again. */
    if (moved) ow_known = 0U;
    int draw = !ow_known;
    ow_art_drawn.x = ow_art.x, ow_art_drawn.y = ow_art.y;
    ow_art_drawn.w = ow_art.w, ow_art_drawn.h = ow_art.h;
    ow_art_drawn.item = ow_art.item;
    ow_present();
    if (draw && ow_art.w) {
        art_draw((u32 *)(fb + (u64)ow_art.y * RG34XX_FB_STRIDE) + ow_art.x, RG34XX_FB_WIDTH,
                 picture_blocks, ow_art.w, ow_art.h);
        framebuffer_barrier();
    }
}

/* ---- the list ---- */

/* One row. end: the right edge of the words. */
static void ow_entry(u32 index, int y, int end) {
    u32 item = item_on_row(index);
    const char *name = item_name(item), *value = 0;
    int lit = index == selection;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 tone = lit ? OW_INK : muted ? OW_QUIET : OW_TEXT;
    char label[64];
    if (!name) return;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if (node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO) {
            const char *text = node->kind == MENU_KIND_SETTING ? setting_text[node->target]
                                                               : info_text[node->target];
            u64 size = string_length(node->label);
            if (text[0] && size < string_length(text) && size < sizeof(label)) {
                for (u64 i = 0U; i < size; i++) label[i] = node->label[i];
                label[size] = 0;
                name = label;
                value = text + size;
                while (*value == ' ') value++;
            }
        }
    }
    if (lit) ow_box(ow_frame, 9, y - 2, end - 6, 11, OW_BAR, 256U);
    if (value) {
        int changes = lit && item >= ITEM_NODE &&
                      menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING;
        u32 ink = lit ? OW_INK : OW_WARM;
        if (changes) {
            (void)ow_text(end - 5, y, ">", ink, 1);
            end -= 8;
        }
        end = ow_text_end(end, y, value, ink);
        if (changes) end = ow_text_end(end - 3, y, "<", ink);
        end -= 6;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        (void)ow_text(end - 5, y, "*", lit ? OW_INK : 0xf59ab4U, 1);
        end -= 9;
    }
    (void)ow_text(12, y, name, tone, (end - 12) / 6);
    /* A name too long for its row is told again, whole, under the list.
     * Nothing scrolls: nothing wakes for it. */
    if (lit && ow_length(name) > (end - 12) / 6 && !language_byte(name[0])) {
        const char *rest = name + ((end - 12) / 6 - 2);
        (void)ow_text(12, OW_LIST_Y + (int)OW_ROWS * OW_PITCH + 6, rest, OW_WARM, 22);
    }
}

static void ow_list(int top, u32 rows, int end) {
    u32 count = current_count(), first = viewport_first(view, selection);
    if (!count) {
        if (view != VIEW_MENU) (void)ow_text(12, top, menu_word[WORD_LOADING], OW_WARM, 22);
        return;
    }
    for (u32 i = 0U; i < MENU_PAGE_ROWS && i < rows && first + i < count; i++)
        ow_entry(first + i, top + (int)i * OW_PITCH, end);
}

/* Where we are, at the top of the panel. */
static const char *ow_title(void) {
    if (view == VIEW_SEARCH) return menu_word[WORD_SEARCH_HINT];
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    return menu_node[node].label;
}

static void ow_mark_fill(int x, int y, int w, int h, u32 colour) { ow_box(ow_frame, x / 2, y / 2, (w + 1) / 2, (h + 1) / 2, colour, 256U); }

static void ow_header(int right) {
    char text[8];
    int end = right - 6;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        end = ow_text_end(end, 8, text, charging_state == 1 ? 0x9be08cU : OW_QUIET) - 6;
    }
    end = draw_bar_marks(ow_mark_fill, end * 2, 14, OW_QUIET) / 2;
    (void)ow_text(12, 8, ow_title(), OW_WARM, (end - 12) / 6);
    ow_box(ow_frame, 9, 17, right - 12, 1, OW_WARM, 70U);
}

static void ow_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)ow_text(12, 22, text, OW_TEXT, 26);
    if (search_length) {
        if (search_count) {
            length = append_number(text, 0U, search_count);
            text[length] = 0;
            (void)ow_text_end(228, 22, text, OW_QUIET);
        } else {
            (void)ow_text(12, 36, menu_word[WORD_NO_MATCH], OW_WARM, 36);
        }
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        ow_entry(first + i, 36 + (int)i * OW_PITCH, 230);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = 12 + (int)search_key_column(key) * 24;
        int y = 98 + (int)search_key_row(key) * OW_PITCH;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = !wide ? letter
                           : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        if (lit) ow_box(ow_frame, x - 3, y - 2, wide ? 45 : 11, 11, OW_BAR, 256U);
        (void)ow_text(x, y, word, lit ? OW_INK : OW_TEXT, wide ? 7 : 1);
    }
}

/* A game's or a system's emulator and power. */
static void ow_choices(void) {
    const char *note = choices_note();
    (void)ow_text(12, 24, item_name(choices.item), OW_TEXT, 22);
    for (u32 row = 0U; row < current_count(); row++) {
        int y = 44 + (int)row * 32, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 tone = lit ? OW_INK : fixed ? OW_QUIET : OW_TEXT;
        (void)ow_text(12, y, menu_word[row ? WORD_POWER : WORD_EMULATOR], OW_WARM, 22);
        if (lit) ow_box(ow_frame, 9, y + 11, 138, 11, OW_BAR, 256U);
        (void)ow_text(21, y + 13, row ? choices_power_text() : choices_core_text(), tone, 19);
        if (!fixed) {
            (void)ow_text(12, y + 13, "<", tone, 1);
            (void)ow_text(139, y + 13, ">", tone, 1);
        }
    }
    if (note) (void)ow_text(12, 118, note, OW_WARM, 22);
}

/* What the buttons do, along the bottom, and what is queued above it. */
static int ow_key(int x, const char *button, const char *word) {
    if (x > 204) return x;
    x = ow_text(x, 151, bird_key_ascii(button), OW_BAR, 1) + 3;
    return ow_text(x, 151, word, OW_QUIET, (240 - x) / 6) + 9;
}

static void ow_footer(void) {
    const char *action = selected_action();
    int x = 8;
    ow_box(ow_frame, 0, 148, OW_W, 12, OW_PANEL, 232U);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = ow_key(x, "B", menu_word[WORD_KEEP]);
        (void)ow_key(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (view != VIEW_MENU || menu_page)
            x = ow_key(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                         selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (action) x = ow_key(x, "A", action);
        if (selected_can_be_favorite())
            x = ow_key(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) (void)ow_key(x, "X", menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE ||
        (view != VIEW_SEARCH && view != VIEW_CHOICES && selected_note())) {
        ow_box(ow_frame, 4, 135, 148, 12, OW_PANEL, 256U);
        if (pending_launch.kind != PENDING_LAUNCH_NONE) {
            int at = ow_text(12, 137, menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                    ? WORD_REPLACE : WORD_QUEUED], OW_WARM, 10);
            (void)ow_text(at + 6, 137, pending_launch_name(&pending_launch), OW_TEXT,
                          (150 - at - 6) / 6);
        } else {
            (void)ow_text(12, 137, selected_note(), OW_WARM, 23);
        }
    }
}

/* ---- the frame ---- */

static void ow_compose(void) {
    int picture = view_takes_pictures() && picture_width && picture_item == selected_game() &&
                  view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD;
    int right = view == VIEW_SEARCH ? 236 : 150, end = 147;
    ow_art.w = ow_art.h = ow_art.item = 0U;
    if (picture) {
        ow_art.w = picture_width, ow_art.h = picture_height, ow_art.item = picture_item;
        ow_art.x = RG34XX_FB_WIDTH - 12U - picture_width, ow_art.y = 24U;
        if ((int)(ow_art.x / 3U) - 4 < end) end = (int)(ow_art.x / 3U) - 4;
    }
    ow_window = view != VIEW_SEARCH;
    ow_scene(ow_frame, ow_minute(), ow_tick);
    ow_box(ow_frame, 5, 4, right - 4, 143, OW_PANEL, 224U);
    ow_header(right);
    if (view == VIEW_SEARCH) {
        ow_search();
    } else if (view == VIEW_CHOICES) {
        ow_choices();
    } else if (view == VIEW_ADD) {
        (void)ow_text(12, OW_LIST_Y + 1, item_name(add_item), OW_QUIET, 22);
        ow_list(OW_LIST_Y + 14, 8U, end);
    } else {
        /* What is known of the game takes the last two rows' place. */
        struct look_lines told;
        if (!look_lines(&told, 0)) ow_list(OW_LIST_Y + 1, OW_ROWS, end);
        else {
            u32 rows = (u32)((116 - OW_LIST_Y) / OW_PITCH);
            ow_list(OW_LIST_Y + 1, rows, end);
            (void)ow_text(12, 118, told.who, OW_TEXT, (end - 12) / 6);
            (void)ow_text(12, 128, told.what, OW_QUIET, (end - 12) / 6);
        }
    }
    ow_footer();
}

/* A whole new frame, after anything changed. 0: not the handheld's screen, and
 * the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    if (!ow_drawn) {
        ow_drawn = 1;
        ow_input_ms = boot_ms();
        ow_next_ms = ow_input_ms + OWLET_FRAME_MS;
        ow_recall_zone();
    }
    ow_compose();
    ow_show();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the window, without the list. With the pad
 * already open the whole frame follows at once. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ow_recall_zone();
    ow_scene(ow_frame, ow_minute(), 0U);
    ow_known = 0U;
    ow_present();
    pending_render_invalid = 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0; /* every button does what it does in the plain menu */
}

static void look_input(void) {
    u64 now = boot_ms();
    if (now - ow_input_ms >= OWLET_REST_MS) ow_next_ms = now + OWLET_FRAME_MS;
    ow_input_ms = now;
}

static int ow_moving(u64 now) {
    return ow_drawn && ow_window && now - ow_input_ms < OWLET_REST_MS && !menu_dim_level &&
           !saver && look_may_animate();
}

/* One frame of rain. The list stands still, so only the window's half is made
 * again. */
static void ow_tick_frame(void) {
    ow_tick++;
    ow_scene_window(ow_frame, ow_minute(), ow_tick);
    ow_present();
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!ow_moving(now)) return timeout_ms;
    wait = ow_next_ms > now ? ow_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now)) ow_input_ms = now;
    /* The clock's zone comes with the card. */
    if (storage_ready && ow_drawn && !ow_clock.known && ow_read_zone()) {
        ow_compose();
        ow_show();
    }
    if (!ow_moving(now) || now < ow_next_ms) return;
    ow_next_ms = now + OWLET_FRAME_MS;
    ow_tick_frame();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* The lit window: a wooden frame, a dark pane with drops on it, and a warm bar
 * behind the chosen line. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 42 + v->count * 15, x0 = 40, x1 = 200, top = (OW_H - h) / 2, bottom = top + h;
    u32 *back = (u32 *)(void *)fb; /* what the panel covers, kept meanwhile */
    for (int i = 0; i < OW_W * OW_H; i++) back[i] = ow_frame[i];
    ow_box(ow_frame, x0 - 4, top - 4, x1 - x0 + 8, h + 8, 0x6a4632U, 256U);
    ow_box(ow_frame, x0 - 1, top - 1, x1 - x0 + 2, h + 2, OW_INK, 256U);
    ow_box(ow_frame, x0, top, x1 - x0, h, OW_PANEL, 256U);
    for (u32 i = 0U; i < 26U; i++) {
        int dx = x0 + 3 + (int)(i * 67U % 153U), dy = top + 3 + (int)(i * 41U % (u32)(h - 9));
        ow_box(ow_frame, dx, dy, 1, 3, 0x8fb4d8U, 90U);
    }
    (void)ow_text(x0 + 10, top + 8, v->title, OW_WARM, 14);
    if (v->battery[0]) (void)ow_text_end(x1 - 10, top + 8, v->battery, OW_QUIET);
    for (int row = 0; row < v->count; row++) {
        int y = top + 22 + row * 15, lit = row == v->at, end = x1 - 14;
        u32 tone = lit ? OW_INK : OW_TEXT;
        if (lit) ow_box(ow_frame, x0 + 8, y, x1 - x0 - 16, 14, OW_BAR, 256U);
        if (row == v->light) {
            end = ow_text_end(end, y + 3, ">", tone) - 3;
            end = ow_text_end(end, y + 3, v->value, tone) - 3;
            end = ow_text_end(end, y + 3, "<", tone) - 4;
        }
        (void)ow_text(x0 + 16, y + 3, v->label[row], tone, (end - x0 - 16) / 6);
    }
    int x = ow_text(x0 + 10, bottom - 14, "A ", OW_WARM, 3);
    x = ow_text(x, bottom - 14, v->open, OW_QUIET, 10) + 10;
    x = ow_text(x, bottom - 14, "B ", OW_WARM, 3);
    (void)ow_text(x, bottom - 14, v->back, OW_QUIET, 10);
    struct quick_rect at = {x0 - 4, top - 4, x1 + 4, bottom + 4};
    quick_art3(ow_frame, OW_W, at);
    for (int i = 0; i < OW_W * OW_H; i++) ow_frame[i] = back[i];
    return (struct quick_rect){0, 0, 0, 0};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    (void)ow_text(100, 50, goodbye_word, 0xf4e6c8U, 120);
    ow_known = 0U;
    ow_present();
}
#endif
