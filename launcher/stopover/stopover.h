/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Stopover: the menu as a departures board of split flaps, for birds on their
 * way. The menu is the launcher's own: its tree, lists, settings, search and
 * launches, moved the same way. This file only says what each flap reads.
 * A look (docs/FRONTENDS.md, Adding a look). */

#include "assets.generated.h"
/* The time zones are the table xmbird's generator makes. */
#include "../xmbird/zones.generated.h"
#include "flaps.h"

#define SP_PAGE 9U            /* rows under the header */
#define SP_NAME 2U            /* first column of a name */
#define SP_END SP_COLS
#define SP_LABEL_Y 56
#define SP_FOOT_Y 464
#define SP_FBIO_WAIT_VSYNC 0x40044620UL

static u32 sp_back[SP_W * SP_H] __attribute__((aligned(4096)));
static int sp_shown;
static u32 sp_picture_row(void);
static u64 sp_next_ms;
static u32 sp_covered = SP_ROWS; /* first row under a postcard */
static u32 sp_lit_row = SP_ROWS;

/* ---- words onto flaps ---- */

/* One character of UTF-8, and past it. */
static u32 sp_utf8(const char **text) {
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

static u32 sp_face_of(u32 code) {
    if (code >= 32U && code < 127U) return code - 32U;
    if (code >= 160U && code < 256U) return code - 160U + 95U;
    if (code == 0x2019U) return '\'' - 32U;
    return '?' - 32U;
}

/* A board only has capitals. */
static u32 sp_upper(u32 code) {
    if ((code >= 'a' && code <= 'z') || (code >= 224U && code <= 254U && code != 247U))
        return code - 32U;
    return code;
}

static u32 sp_length(const char *text) {
    u32 n = 0U;
    while (*text) (void)sp_utf8(&text), n++;
    return n;
}

/* A text in another language than English is in the menu's own codes, which
 * only its own letters know: it is printed over its row of flaps. */
static struct { const char *text; int x, row; u8 style; } sp_over[SP_ROWS * 2];
static u32 sp_overs;

static int sp_coded(const char *text) {
    for (; *text; text++)
        if (look_menu_byte(*text)) return 1;
    return 0;
}

/* Writes from a column, at most `room` flaps; the last says there is more.
 * Returns whether the whole text fit. */
static int sp_write(u32 column, u32 row, const char *text, u32 room, u8 style) {
    if (column >= SP_COLS) return 0;
    if (room > SP_COLS - column) room = SP_COLS - column;
    if (sp_coded(text)) {
        if (sp_overs < SP_ROWS * 2U) {
            sp_over[sp_overs].text = text;
            sp_over[sp_overs].x = SP_LEFT + (int)column * SP_PITCH_X;
            sp_over[sp_overs].row = (int)row;
            sp_over[sp_overs++].style = style;
        }
        return 1;
    }
    text = look_said(text);
    u32 length = sp_length(text), cut = length > room;
    for (u32 i = 0U; i < room && *text; i++) {
        u32 face = sp_face_of(sp_upper(sp_utf8(&text)));
        if (cut && i + 1U == room) face = SP_ELLIPSIS;
        sp_set(column + i, row, (u16)face, style);
    }
    return !cut;
}

static void sp_write_right(u32 end, u32 row, const char *text, u32 room, u8 style) {
    u32 length = sp_coded(text) ? (u32)string_length(text) : sp_length(text);
    if (length > room) length = room;
    (void)sp_write(end - length, row, text, length, style);
}

static void sp_blank(u32 row, u8 style) {
    for (u32 column = 0U; column < SP_COLS; column++) sp_set(column, row, 0, style);
}

/* ---- what stands on the board ---- */

/* "Play / Systems", for the small print and the header. */
static const char *sp_place_name(void) {
    if (view == VIEW_SEARCH) return menu_word[WORD_SEARCH_HINT];
    if (view == VIEW_ADD) return menu_word[WORD_ADD_TO];
    if (view == VIEW_CHOICES) return "START";
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    if (view == VIEW_MEDIA_ENTRIES) {
        const char *name = item_name(ITEM_CATEGORY | active_media_category);
        if (name) return name;
    }
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    return node ? menu_node[node].label : "MIGRATIONS";
}

static u32 sp_trail(char *out, u32 size) {
    u8 chain[8];
    u32 depth = 0U, length = 0U;
    for (u32 node = view == VIEW_MENU ? menu_page : view_node(); node && depth < 8U;
         node = menu_parent(node))
        chain[depth++] = (u8)node;
    while (depth) {
        const char *name = menu_node[chain[--depth]].label;
        if (sp_coded(name)) continue;
        if (length && length + 3U < size) out[length++] = ' ', out[length++] = '/', out[length++] = ' ';
        while (*name && length + 1U < size) out[length++] = *name++;
    }
    out[length] = 0;
    return length;
}

static const char *sp_value(u32 item, const char **name) {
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

/* One row of a list. */
static void sp_item(u32 row, u32 index, int lit) {
    u32 item = item_on_row(index), room = SP_END - SP_NAME;
    const char *name = item_name(item), *value, *tail = 0;
    u8 style = lit ? SP_LIT : view == VIEW_MENU && row_is_muted(index) ? SP_MUTED : SP_INK;
    sp_blank(row, style);
    if (!name) return;
    value = sp_value(item, &name);
    if (lit) sp_set(0U, row, SP_PERCHED, style);
    else if (view != VIEW_FAVORITES && is_item_favorite(item)) sp_set(0U, row, '*' - 32, style);
    /* Under the postcard a name stops short of it. */
    if (row >= sp_covered) {
        u32 clear = (SP_W - SP_LEFT - 14U - picture_width - SP_LEFT) / SP_PITCH_X;
        if (clear > SP_NAME && clear - SP_NAME < room) room = clear - SP_NAME;
    }
    if (value) {
        u32 width = sp_coded(value) ? (u32)string_length(value) : sp_length(value);
        u32 end = SP_END - (lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING ? 2U : 0U);
        if (width > 13U) width = 13U;
        sp_write_right(end, row, value, width, lit ? SP_LIT : SP_VALUE);
        if (end != SP_END) {
            sp_set(end - width - 2U, row, '<' - 32, style);
            sp_set(end + 1U, row, '>' - 32, style);
            width += 2U;
        }
        room -= width + 1U + SP_END - end;
    } else if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 node = item & ITEM_INDEX;
        if (menu_node[node].kind == MENU_KIND_PAGE || menu_node[node].kind == MENU_KIND_LIST)
            tail = "\xc2\xbb";
    } else if (item >= ITEM_SYSTEM) {
        tail = "\xc2\xbb";
    } else if (item < ITEM_MEDIA && view != VIEW_GAMES) {
        tail = catalog_system_name(catalog_entry_system(item));
    }
    if (tail) {
        u32 width = sp_length(tail) > 8U ? 8U : sp_length(tail);
        sp_write_right(SP_END, row, tail, width, lit ? SP_LIT : SP_VALUE);
        room -= width + 1U;
    }
    (void)sp_write(SP_NAME, row, name, room, style);
}

static void sp_list(void) {
    u32 count = current_count(), first = selection / SP_PAGE * SP_PAGE;
    if (!count && view != VIEW_MENU) (void)sp_write(SP_NAME, 1U, menu_word[WORD_LOADING], 26U, SP_MUTED);
    for (u32 i = 0U; i < SP_PAGE && first + i < count; i++) {
        sp_item(i + 1U, first + i, first + i == selection);
        if (first + i == selection) sp_lit_row = i + 1U;
    }
}

/* "Add to": what it is about, then the places. */
static void sp_add(void) {
    u32 count = add_rows(), first = selection / 7U * 7U;
    const char *name = item_name(add_item);
    if (name) (void)sp_write(SP_NAME, 1U, name, 27U, SP_VALUE);
    for (u32 i = 0U; i < 7U && first + i < count; i++) {
        u32 row = i + 3U;
        u8 style = first + i == selection ? SP_LIT : SP_INK;
        const char *label = item_name(item_on_row(first + i));
        sp_blank(row, style);
        if (label) (void)sp_write(SP_NAME, row, label, 25U, style);
        if (add_row_is_member(first + i)) sp_set(SP_END - 1U, row, SP_FLYING, style);
        if (first + i == selection) sp_set(0U, row, SP_PERCHED, style), sp_lit_row = row;
    }
}

/* A game's or a system's emulator and power. */
static void sp_choose(void) {
    const char *name = item_name(choices.item);
    if (name) (void)sp_write(SP_NAME, 1U, name, 27U, SP_VALUE);
    for (u32 i = 0U; i < current_count(); i++) {
        u32 row = 3U + i * 3U;
        u8 style = i == selection ? SP_LIT : !i && !choices.emulators ? SP_MUTED : SP_INK;
        const char *value = i ? choices_power_text() : choices_core_text();
        (void)sp_write(SP_NAME, row, menu_word[i ? WORD_POWER : WORD_EMULATOR], 26U, SP_HEAD);
        sp_blank(row + 1U, style);
        (void)sp_write(SP_NAME, row + 1U, value, 24U, style);
        if (i || choices.emulators) sp_set(0U, row + 1U, '<' - 32, style), sp_set(SP_END - 1U, row + 1U, '>' - 32, style);
        if (i == selection) sp_lit_row = row + 1U;
    }
    const char *note = choices_note();
    if (note) (void)sp_write(SP_NAME, 9U, note, 27U, SP_MUTED);
}

/* Search: what was typed, four finds and the keys, each key a flap. */
static void sp_find(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    (void)sp_write(SP_NAME, 1U, text, 22U, SP_HEAD);
    sp_set(SP_NAME + length, 1U, '_' - 32, SP_HEAD);
    if (length) {
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        sp_write_right(SP_END, 1U, text, 4U, SP_VALUE);
        if (!search_count) (void)sp_write(SP_NAME, 2U, menu_word[WORD_NO_MATCH], 27U, SP_MUTED);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        u32 row = 2U + i;
        u8 style = first + i == selection ? SP_LIT : SP_INK;
        const char *name = item_name(item_on_row(first + i));
        sp_blank(row, style);
        if (name) (void)sp_write(SP_NAME, row, name, 27U, style);
        if (first + i == selection) sp_set(0U, row, SP_PERCHED, style), sp_lit_row = row;
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        u32 row = 6U + search_key_row(key), column = 1U + search_key_column(key) * 3U;
        int lit = selection == SEARCH_KEYS && key == search_key;
        u8 style = lit ? SP_LIT : SP_INK;
        if (key < SEARCH_LETTERS) {
            sp_set(column, row, (u16)((key < 26U ? 'A' + key : '0' + key - 26U) - 32U), style);
        } else {
            column = key == SEARCH_KEY_SPACE ? 18U : 24U;
            for (u32 i = 0U; i < 5U; i++) sp_set(column + i, row, 0, style);
            (void)sp_write(column, row, menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE], 5U, style);
        }
        if (lit) sp_lit_row = row;
    }
}

/* ---- the small print ---- */

static int sp_small_width(const char *text) {
    int width = 0;
    if (sp_coded(text)) return (int)string_length(text) * 12;
    text = look_said(text);
    while (*text) width += sp_glyphs[sp_face_of(sp_utf8(&text))].advance;
    return width;
}

/* From x, the middle of the letters at y. Cut at `limit` pixels. */
static int sp_small_letters(int x, int y, const char *text, u32 tone, int limit) {
    int end = x + limit;
    while (*text) {
        const struct sp_glyph *g = &sp_glyphs[sp_face_of(sp_utf8(&text))];
        if (x + g->advance > end) break;
        for (int row = 0; row < g->height; row++) {
            int at = y - 6 + g->top + row;
            const u8 *mask = sp_small_bits + g->at + row * g->width;
            for (int column = 0; column < g->width; column++) {
                int put = x + g->left + column;
                if (at < 0 || at >= SP_H || put < 0 || put >= SP_W || !mask[column]) continue;
                sp_back[at * SP_W + put] = sp_mix(sp_back[at * SP_W + put], tone,
                                                  mask[column] + (mask[column] >> 7));
            }
        }
        x += g->advance;
    }
    return x;
}
static int sp_small(int x, int y, const char *text, u32 tone, int limit) {
    if (sp_coded(text)) {
        draw_text_limited(x, y - 7, text, 2, tone, (u32)limit / 12U);
        return x + sp_small_width(text);
    }
    return sp_small_letters(x, y, look_said(text), tone, limit);
}

static void sp_band(int top, int end) {
    for (u32 i = (u32)top * SP_W; i < (u32)end * SP_W; i++) sp_back[i] = SP_BOARD;
}

static void sp_dot(int x, int y, int w, int h, u32 tone) { for (int row = y < 0 ? 0 : y; row < y + h && row < SP_H; row++)
        for (int column = x < 0 ? 0 : x; column < x + w && column < SP_W; column++)
            sp_back[row * SP_W + column] = tone; }
static int sp_hint(int x, const char *button, const char *word) {
    x -= sp_small_width(word);
    (void)sp_small(x, SP_FOOT_Y, word, 0x98948aU, 200);
    x -= sp_small_width(button) + 6;
    (void)sp_small(x, SP_FOOT_Y, bird_key_mark(button), 0xffd35aU, 40);
    bird_key_over(button, x + sp_small_width(button) / 2, SP_FOOT_Y, 14, 0xffd35aU, sp_dot);
    return x - 16;
}

/* Under the header: where we are, the page, the battery. At the foot: what the
 * buttons do, and what is queued or worth knowing. */
BAR_PUT(stopover_mark_put, { if (x >= 0 && x < SP_W && y >= 0 && y < SP_H) sp_back[y * SP_W + x] = sp_mix(sp_back[y * SP_W + x], colour, share); })

static void sp_print(void) {
    char text[160];
    u32 length = 0U, count = current_count();
    int x = SP_W - SP_LEFT, end;
    sp_band(48, SP_BODY_Y - 1);
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        x -= sp_small_width(text);
        (void)sp_small(x, SP_LABEL_Y, text, charging_state == 1 ? 0x8ee08eU : 0x98948aU, 80);
        x -= 18;
    }
    if (menu_marks & (MARK_SHOWN))
        x = draw_bar_smooth(stopover_mark_put, x + 8, SP_LABEL_Y - 9, 0x98948aU, BAR_REGULAR) - 14;
    if (count > SP_PAGE && view != VIEW_ADD && view != VIEW_SEARCH && view != VIEW_CHOICES) {
        length = append_number(text, 0U, selection / SP_PAGE + 1U);
        text[length++] = '/';
        length = append_number(text, length, (count - 1U) / SP_PAGE + 1U);
        text[length] = 0;
        x -= sp_small_width(text);
        (void)sp_small(x, SP_LABEL_Y, text, 0x98948aU, 100);
    }
    if (view != VIEW_SEARCH && view != VIEW_ADD && view != VIEW_CHOICES && sp_trail(text, sizeof(text)))
        (void)sp_small(SP_LEFT + 1, SP_LABEL_Y, text, 0x98948aU, 500);

    sp_band(SP_BODY_Y + 8 * SP_PITCH_Y + SP_CELL_H + 2, SP_H);
    x = SP_W - SP_LEFT;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = sp_hint(x, "B", menu_word[WORD_KEEP]);
        x = sp_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        const char *action = selected_action();
        if (random_scope() != RANDOM_NONE) x = sp_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = sp_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = sp_hint(x, "A", action);
        if (view != VIEW_MENU || menu_page)
            x = sp_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                          selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        end = sp_small(SP_LEFT + 1, SP_FOOT_Y,
                       menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                                    : WORD_QUEUED],
                       0xffd35aU, 120);
        (void)sp_small(end + 8, SP_FOOT_Y, pending_launch_name(&pending_launch), 0xf1ece0U, x - end - 16);
    } else {
        const char *note = view == VIEW_SEARCH || view == VIEW_CHOICES ? 0 : selected_note();
        /* A name too long for its flaps is whole down here. */
        if (!note && count && view != VIEW_ADD && view != VIEW_SEARCH && view != VIEW_CHOICES) {
            const char *name = item_name(item_on_row(selection));
            if (name && sp_length(name) > 18U) note = name;
        }
        if (note) {
            int room = x - SP_LEFT - 12;
            if (sp_coded(note)) {
                u32 fits = room > 0 ? (u32)room / 12U : 0U;
                if (string_length(note) > fits && fits >= 3U && fits <= SP_W / 12U) {
                    char shortened[SP_W / 12U + 1U];
                    u32 prefix = fits - 3U;
                    if (prefix && (u8)note[prefix - 1U] > menu_glyphs[0] &&
                        (u8)note[prefix - 1U] < 0x20U) prefix--;
                    for (u32 i = 0; i < prefix; i++) shortened[i] = note[i];
                    shortened[prefix] = shortened[prefix + 1U] = shortened[prefix + 2U] = '.';
                    shortened[prefix + 3U] = 0;
                    (void)sp_small(SP_LEFT + 1, SP_FOOT_Y, shortened, 0xf1ece0U, room);
                } else if (fits) (void)sp_small(SP_LEFT + 1, SP_FOOT_Y, note, 0xf1ece0U, room);
            } else {
                int dots = 3 * sp_glyphs['.' - 32].advance, need = 0;
                note = look_said(note);
                const char *at = note;
                while (*at && need <= room)
                    need += sp_glyphs[sp_face_of(sp_utf8(&at))].advance;
                if (room >= dots && need > room) {
                    int end = sp_small_letters(SP_LEFT + 1, SP_FOOT_Y, note, 0xf1ece0U, room - dots);
                    (void)sp_small_letters(end, SP_FOOT_Y, "...", 0xf1ece0U, dots);
                } else if (room > 0) (void)sp_small_letters(SP_LEFT + 1, SP_FOOT_Y, note, 0xf1ece0U, room);
            }
        }
    }
}

/* ---- the time ---- */

/* The Clock app's zone and its 12 or 24 hours, read once the card is there. */
static struct {
    char zone[64];
    u8 known, twelve;
} sp_time;

static void sp_read_clock(void) {
    char text[1024];
    long count;
    if (sp_time.known || !look_may_animate()) return;
    sp_time.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(sp_time.zone) && line[5 + n] > ' ') {
                sp_time.zone[n] = line[5 + n];
                n++;
            }
            sp_time.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) sp_time.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* Days since 1970 to a year (H. Hinnant's civil_from_days). */
static u32 sp_year(long seconds) {
    long z = seconds / 86400 + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    return (u32)(yoe + era * 400 + (mp >= 10));
}

static long sp_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long sp_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = sp_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? sp_days((long)year + 1, 1, 1) : sp_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long sp_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]);
    const struct xmb_rule *rule;
    long start, end;
    u32 year;
    for (const char *at = sp_time.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    year = sp_year(utc + rule->std * 60L);
    start = sp_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = sp_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    int summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The hour on the header's last flaps. It turns when the board next changes:
 * no timer wakes for it. */
static void sp_clock(void) {
    struct timespec now = {0, 0};
    char text[6];
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    u32 minute = (u32)(((long)now.sec + sp_offset((long)now.sec)) / 60 % 1440);
    u32 hour = minute / 60U;
    if (sp_time.twelve) hour = hour % 12U ? hour % 12U : 12U;
    minute %= 60U;
    text[0] = (char)(sp_time.twelve && hour < 10U ? ' ' : '0' + hour / 10U);
    text[1] = (char)('0' + hour % 10U), text[2] = ':';
    text[3] = (char)('0' + minute / 10U), text[4] = (char)('0' + minute % 10U);
    text[5] = 0;
    if (bar_clock()) sp_write_right(SP_END, 0U, text, 5U, SP_HEAD);
}

static void sp_fill(void) {
    sp_overs = 0U;
    sp_lit_row = SP_ROWS;
    for (u32 row = 0U; row < SP_ROWS; row++) sp_blank(row, row ? SP_INK : SP_HEAD);
    (void)sp_write(0U, 0U, sp_place_name(), 22U, SP_HEAD);
    sp_clock();
    if (view == VIEW_SEARCH) sp_find();
    else if (view == VIEW_CHOICES) sp_choose();
    else if (view == VIEW_ADD) sp_add();
    else sp_list();
}

/* ---- the postcard ---- */

/* The lit game's picture, pinned to the board at the right like a postcard from
 * where the bird is headed. */
static int sp_has_picture(void) {
    return view_takes_pictures() && picture_width && picture_item == selected_game();
}

/* The room a game's details need on its postcard. */
static u32 sp_told(struct look_lines *told) {
    if (view == VIEW_ADD || view == VIEW_SEARCH || view == VIEW_CHOICES ||
        !look_lines(told, in_small))
        return 0U;
    return told->what[0] ? 46U : 24U;
}

static void sp_picture(void) {
    struct look_lines told;
    u32 x, y, under = sp_told(&told), wide = sp_has_picture() ? picture_width : 0U;
    u32 high = sp_has_picture() ? picture_height : 0U;
    if (!wide && !under) return;
    if (under && wide < 280U) wide = 280U;
    x = SP_W - SP_LEFT - 8U - wide;
    y = SP_H - 40U - high - under;
    for (u32 row = y - 6U; row < y + high + under + 6U; row++)
        for (u32 column = x - 6U; column < x + wide + 6U; column++)
            sp_back[row * SP_W + column] = 0xf1ece0U;
    if (under) {
        int w = sp_small_width(told.who);
        if (w > (int)wide) w = (int)wide;
        (void)sp_small((int)x + ((int)wide - w) / 2, (int)(y + high) + 8, told.who, 0x1c1a16U, w);
        w = sp_small_width(told.what);
        if (w > (int)wide) w = (int)wide;
        (void)sp_small((int)x + ((int)wide - w) / 2, (int)(y + high) + 30, told.what, 0x6a665cU, w);
    }
    if (!sp_has_picture()) return;
    x += (wide - picture_width) / 2U;
    art_draw(sp_back + y * SP_W + x, SP_W, picture_blocks, picture_width, picture_height);
}

/* The first row the postcard covers. */
static u32 sp_picture_row(void) {
    struct look_lines told;
    u32 top, under = sp_told(&told), high = sp_has_picture() ? picture_height : 0U;
    if (!high && !under) return SP_ROWS;
    top = SP_H - 46U - high - under;
    return top < SP_BODY_Y ? 1U : (top - SP_BODY_Y) / SP_PITCH_Y + 1U;
}

/* ---- onto the screen ---- */

/* Rows of the frame, or of a changed row only the flaps from the first changed
 * one to the last. */
static void sp_put(u32 top, u32 end, u32 left, u32 wide) {
    for (u32 y = top; y < end; y++) {
        const u64 *from = (const u64 *)(sp_back + y * SP_W + left);
        volatile u64 *to = (volatile u64 *)(fb + (u64)y * RG34XX_FB_STRIDE + (u64)left * 4U);
        u32 n = wide / 2U;
        for (; n >= 4U; n -= 4U, from += 4, to += 4) {
            ((volatile xrgb_quad *)to)[0] = ((const xrgb_quad *)from)[0];
            ((volatile xrgb_quad *)to)[1] = ((const xrgb_quad *)from)[1];
        }
        for (; n; n--) *to++ = *from++;
    }
}

static void sp_put_row(u32 row, u32 cells) {
    u32 first = (u32)__builtin_ctz(cells), last = 31U - (u32)__builtin_clz(cells);
    u32 left = (SP_LEFT + first * SP_PITCH_X) & ~1U;
    u32 right = (SP_LEFT + last * SP_PITCH_X + SP_CELL_W + 1U) & ~1U;
    BIRD_PROFILE_RECTANGLE((int)left, (int)sp_row_top(row), (int)(right - left), SP_CELL_H + 1);
    sp_put(sp_row_top(row), sp_row_top(row) + SP_CELL_H + 1U, left, right - left);
}

/* Draws what changed. whole: copies the entire screen, as something else may
 * have drawn on it and the small print is new. */
static void sp_present(u32 now, int whole) {
    u32 waited, under = sp_picture_row(), covered = 0U, any = 0U;
    u32 cells[SP_ROWS];
    for (u32 row = 0U; row < SP_ROWS; row++) {
        cells[row] = sp_dirty[row];
        sp_dirty[row] = 0U;
        any |= cells[row];
        if (row >= under) covered |= cells[row];
    }
    if (!any && !whole) return;
    for (u32 row = 0U; row < SP_ROWS; row++) {
        for (u32 column = 0U; column < SP_COLS; column++)
            if (cells[row] >> column & 1U) sp_cell_draw(sp_back, row, column, now);
        /* a row whose flaps were drawn again lost the letters on them */
        for (u32 i = 0U; (whole || cells[row]) && i < sp_overs; i++) {
            if (sp_over[i].row != (int)row) continue;
            volatile u8 *display = fb;
            fb = (volatile u8 *)sp_back;
            (void)sp_small(sp_over[i].x, (int)sp_row_top(row) + SP_SEAM, sp_over[i].text,
                           sp_style[sp_over[i].style].ink, SP_W - sp_over[i].x - SP_LEFT);
            fb = display;
        }
    }
    /* Cells under the postcard were drawn over it. */
    if (whole || covered) sp_picture();
    (void)sys_ioctl(fb_fd, SP_FBIO_WAIT_VSYNC, &waited);
    if (whole) {
        BIRD_PROFILE_RECTANGLE(0, 0, SP_W, SP_H);
        sp_put(0U, SP_H, 0U, SP_W);
    } else {
        for (u32 row = 0U; row < SP_ROWS; row++)
            if (cells[row]) sp_put_row(row, cells[row]);
    }
    framebuffer_barrier();
}

/* 1 while no flap may turn: only a build that waits for applications holds
 * any back (docs/FRONTENDS.md), so that the two can be measured. */
static int sp_held(void) {
#ifdef LOOK_ANIMATE_AFTER_APPS
    return !look_may_animate();
#else
    return 0;
#endif
}

/* After anything changed. 0: this framebuffer is not the handheld's, and the
 * plain menu draws itself. */
static int look_frame(void) {
    volatile u8 *display = fb;
    u32 now;
    if (!look_screen()) return 0;
    sp_read_clock();
    now = (u32)boot_ms();
    fb = (volatile u8 *)sp_back; /* the launcher's own letters draw here too */
    if (!sp_shown) {
        sp_band(0, SP_H);
        for (u32 row = 0U; row < SP_ROWS; row++) sp_dirty[row] = SP_WHOLE_ROW;
    }
    /* Rows that had letters or a postcard over them are drawn whole. */
    for (u32 i = 0U; i < sp_overs; i++) {
        u32 top = sp_row_top((u32)sp_over[i].row);
        sp_band((int)top - 2, (int)top + SP_CELL_H + 3); /* between the flaps too */
        sp_dirty[sp_over[i].row] = SP_WHOLE_ROW;
    }
    /* A postcard also covered the gaps between flaps: clear those first. */
    if (sp_covered < SP_ROWS) {
        sp_band(SP_BODY_Y - 1, SP_H);
        for (u32 row = 1U; row < SP_ROWS; row++) sp_dirty[row] = SP_WHOLE_ROW;
    }
    sp_covered = sp_picture_row();
    sp_fill();
    for (u32 i = 0U; i < sp_overs; i++) sp_dirty[sp_over[i].row] = SP_WHOLE_ROW;
    for (u32 row = sp_covered; row < SP_ROWS; row++) sp_dirty[row] = SP_WHOLE_ROW;
    /* The chosen row is read at once; the rest turns to meet it. */
    u32 still = sp_lit_row < SP_ROWS ? 1U << sp_lit_row : 0U;
    if (sp_held()) still = ~0U;
    sp_commit(now, still);
    sp_step(now);
    sp_print();
    fb = display;
    sp_present(now, 1);
    sp_shown = 1;
    sp_next_ms = (u64)boot_ms() + SP_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: an empty board. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    /* The pad is there: the whole first board follows at once. */
    if (input_fd >= 0) return 1;
    sp_band(0, SP_H);
    for (u32 row = 0U; row < SP_ROWS; row++) {
        sp_dirty[row] = SP_WHOLE_ROW;
        sp_row_draw(sp_back, row, 0U);
        sp_dirty[row] = 0U;
    }
    sp_put(0U, SP_H, 0U, SP_W);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* Not behind a screensaver or on a dimmed screen. */
static int sp_moving(void) {
    return sp_turning && sp_shown && !saver && !menu_dim_level;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0; /* the board moves as the plain list does */
    return 0;
}

static void look_input(void) {}

/* A tick only while something turns: at rest nothing wakes. */
static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!sp_moving()) return timeout_ms;
    wait = sp_next_ms > now ? sp_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    /* The hold ended: read the clock, and set the header. */
    if (look_hold_over(now) && sp_shown && !saver && !menu_dim_level) {
        (void)look_frame();
        return;
    }
    if (!sp_moving() || now < sp_next_ms) return;
    sp_next_ms = now + SP_FRAME_MS;
    sp_step((u32)now);
    sp_present((u32)now, 0);
}

/* tools/look/film.c counts instructions for one frame. */
static void sp_cost(int turning) {
    u32 now = (u32)boot_ms();
    if (!turning) {
        sp_shown = 0; /* from nothing */
        (void)look_frame();
        return;
    }
    for (u32 row = 0U; row < SP_ROWS; row++)
        for (u32 column = 0U; column < SP_COLS; column++) {
            struct sp_cell *c = &sp_cells[row][column];
            c->from = c->face;
            c->left = 1;
            c->begins = now - SP_FLIP_MS / 4U;
        }
    for (u32 row = 0U; row < SP_ROWS; row++) sp_dirty[row] = SP_WHOLE_ROW;
    sp_present(now, 0);
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static struct sp_cell board[SP_ROWS][SP_COLS];
    const u32 left = 3U, wide = 23U, rows = 9U;
    const struct { int x, y, w, h; } at = {SP_LEFT + (int)left * SP_PITCH_X - 10, SP_BODY_Y - 14,
                                  (int)wide * SP_PITCH_X + 16, (int)rows * SP_PITCH_Y + 14};
    u32 overs = sp_overs;
    for (u32 row = 0U; row < SP_ROWS; row++)
        for (u32 column = 0U; column < SP_COLS; column++) board[row][column] = sp_cells[row][column];
    rectangle(at.x, at.y, at.w, at.h, SP_BOARD);
    for (u32 row = 1U; row <= rows; row++)
        for (u32 column = left; column < left + wide; column++) sp_set(column, row, 0, SP_INK);
    (void)sp_write(left + 1U, 1U, v->title, 12U, SP_HEAD);
    if (v->battery[0]) sp_write_right(left + wide - 1U, 1U, v->battery, 4U, SP_MUTED);
    for (u32 i = 0U; i < v->count; i++) {
        u32 row = 3U + i;
        u8 style = i == v->at ? SP_LIT : SP_INK;
        for (u32 column = left + 1U; column < left + wide - 1U; column++) sp_set(column, row, 0, style);
        (void)sp_write(left + 2U, row, v->label[i], 12U, style);
        if (i == v->light) {
            sp_write_right(left + wide - 4U, row, v->value, 4U, style);
            (void)sp_write(left + wide - 9U, row, "<", 1U, style);
            (void)sp_write(left + wide - 3U, row, ">", 1U, style);
        }
    }
    (void)sp_write(left + 1U, rows, "A", 1U, SP_VALUE);
    (void)sp_write(left + 3U, rows, v->open, 7U, SP_MUTED);
    (void)sp_write(left + 12U, rows, "B", 1U, SP_VALUE);
    (void)sp_write(left + 14U, rows, v->back, 7U, SP_MUTED);
    for (u32 row = 1U; row <= rows; row++)
        for (u32 column = left; column < left + wide; column++) {
            struct sp_cell *c = &sp_cells[row][column];
            c->face = c->want, c->style = c->want_style, c->left = 0;
            sp_cell_draw((u32 *)(void *)fb, row, column, 0U);
        }
    for (u32 i = overs; i < sp_overs; i++)
        (void)sp_small(sp_over[i].x, (int)sp_row_top((u32)sp_over[i].row) + SP_SEAM, sp_over[i].text,
                       sp_style[sp_over[i].style].ink, at.x + at.w - sp_over[i].x);
    for (u32 row = 0U; row < SP_ROWS; row++)
        for (u32 column = 0U; column < SP_COLS; column++) sp_cells[row][column] = board[row][column];
    sp_overs = overs;
    return (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    u32 length = (u32)string_length(goodbye_word), row = SP_ROWS / 2U;
    (void)sp_write((SP_COLS - length) / 2U, row, goodbye_word, length, 0U);
    sp_commit(0U, ~0U);
    sp_row_draw(sp_back, row, 0U);
    sp_put(0U, SP_H, 0U, SP_W);
}
#endif
