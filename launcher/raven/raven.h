/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Raven: a haunted house, cut open like a doll's house (apps/raven/README.md).
 * Home's tiles are its rooms, three floors of three; the chosen room's light is
 * on, and the portraits' eyes turn to it. Inside a root the list lies on old
 * paper in that root's room, beside a window, an ancestor and a candle.
 * Candle, bats, the raven and whoever stands in the window move for a while
 * after a press, then everything holds still and nothing wakes.
 *
 * The menu itself is the launcher's: its tree, lists, buttons, saved places and
 * launches. This file draws, and says where the D-pad goes on Home. It draws
 * 240x160 pixels, each 3x3 on the screen, keeps what the screen shows and writes
 * only the spans that differ. Part of bird-launcher.c. */

#include "house.h"

#ifndef RAVEN_REST_MS
#define RAVEN_REST_MS 20000U /* after the last press. 0: nothing ever moves */
#endif
#define RAVEN_FRAME_MS 110U

#define RV_ROWS 9U
#define RV_LIST_Y 20
#define RV_PITCH 12

#define RV_PAGE 0xdccca4U  /* the old paper the list lies on */
#define RV_INK 0x2a1a1cU
#define RV_FADED 0x76604cU
#define RV_RED 0x7c2230U
#define RV_CREAM 0xfff0d0U
#define RV_QUIET 0x9a90a8U
#define RV_GOLD 0xf2c65aU

static u32 rv_shown[RV_W * RV_H];
static u32 rv_known; /* 0: the screen holds something else */
static u64 rv_input_ms, rv_next_ms;
static u32 rv_tick, rv_drawn;

/* The game's picture, in screen pixels. */
static struct { u32 x, y, w, h, item; } rv_art, rv_art_drawn;

/* What the last frame showed, for the moving part. */
static struct {
    u32 code;     /* which page or list */
    u32 row;
    int home;
    int slot;     /* the lit room on Home */
    u32 fade;     /* steps of light left in the room just left */
    int old;
    u32 ghost;    /* ticks the figure stays */
    u32 arrivals; /* presses that changed something */
    int parlour;  /* window, portrait and candle are beside the list */
    int portrait; /* 0: none */
    u32 seed;
    int down;
} rv_at;

/* ---- letters ---- */

/* The letter's eight rows of five points: the mark, then the seven. */
static void rv_letter_rows(u32 code, u8 *rows) {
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
static int rv_length(const char *text) {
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
static int rv_text(int x, int y, const char *text, u32 tone, int limit) {
    int cut, end;
    if (limit <= 0) return x;
    cut = rv_length(text) > limit;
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
                    if (bits >> (11 - i) & 1U) rv_put(rv_still, x + i, y - 2 + row, tone);
            }
            x += 12;
            continue;
        }
        u8 rows[8];
        rv_letter_rows(code, rows);
        for (int row = 0; row < 8; row++)
            for (int i = 0; i < 5; i++)
                if (rows[row] >> (4 - i) & 1U) rv_put(rv_still, x + i, y + row, tone);
        x += 6;
    }
    if (cut && limit > 2) x = rv_text(x, y, "..", tone, 2);
    return x;
}

/* Ends at end. Returns where it begins. */
static int rv_text_end(int end, int y, const char *text, u32 tone) {
    int x = end - 6 * rv_length(text);
    (void)rv_text(x < 0 ? 0 : x, y, text, tone, 39);
    return x;
}

/* ---- the screen ---- */

static void rv_forget(void) { rv_known = 0U; }

/* A run of one screen row. */
static void rv_span(u32 row, u32 from, u32 end, const u32 *line) {
    volatile u32 *to = (volatile u32 *)(fb + (u64)row * RG34XX_FB_STRIDE);
    if (from >= end) return;
    if (from & 1U) to[from] = line[from], from++;
    for (; from + 1U < end; from += 2U)
        *(volatile u64 *)(to + from) = *(const u64 *)(line + from);
    if (from < end) to[from] = line[from];
}

/* Writes what differs, three screen pixels to each of ours, around the game's
 * picture. */
static void rv_present(void) {
    static u32 line[RG34XX_FB_WIDTH] __attribute__((aligned(16)));
    for (u32 y = 0U; y < RV_H; y++) {
        const u32 *now = rv_frame + y * RV_W;
        u32 *was = rv_shown + y * RV_W;
        u32 a = 0U, b = RV_W;
        if (rv_known) {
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
            if (rv_art_drawn.w && row - rv_art_drawn.y < rv_art_drawn.h) {
                u32 left = rv_art_drawn.x, right = left + rv_art_drawn.w;
                rv_span(row, from, end < left ? end : left, line);
                from = from > right ? from : right;
            }
            rv_span(row, from, end, line);
        }
        BIRD_PROFILE_RECTANGLE((int)(3U * a), (int)(3U * y), (int)(3U * (b - a)), 3);
    }
    rv_known = 1U;
    framebuffer_barrier();
}

static void rv_show(void) {
    int moved = rv_art.w != rv_art_drawn.w || rv_art.h != rv_art_drawn.h ||
                rv_art.item != rv_art_drawn.item;
    /* Another picture or none: what was under the old one is written again. */
    if (moved) rv_known = 0U;
    int draw = !rv_known;
    rv_art_drawn.x = rv_art.x, rv_art_drawn.y = rv_art.y;
    rv_art_drawn.w = rv_art.w, rv_art_drawn.h = rv_art.h;
    rv_art_drawn.item = rv_art.item;
    rv_present();
    if (draw && rv_art.w) {
        art_draw((u32 *)(fb + (u64)rv_art.y * RG34XX_FB_STRIDE) + rv_art.x, RG34XX_FB_WIDTH,
                 picture_blocks, rv_art.w, rv_art.h);
        framebuffer_barrier();
    }
}

/* ---- what is on the page ---- */

static u32 rv_root(u32 node) {
    while (node && menu_node[node].parent) node = menu_node[node].parent;
    return node;
}

/* The root whose room we are in. */
static u32 rv_room_of_view(void) {
    u32 node = view == VIEW_MENU ? menu_page : view_node();
    if (view == VIEW_SEARCH) node = MENU_NODE_PLAY;
    if (view == VIEW_CHOICES || view == VIEW_ADD || (view == VIEW_GAMES && !node))
        node = MENU_NODE_PLAY;
    return rv_root(node);
}

static int rv_at_home(void) { return view == VIEW_MENU && menu_page == MENU_NODE_HOME; }

/* Which of the nine places each of Home's rows has: its tile. A root without a
 * tile (locked for children, Favorites) takes the first free one. row_at: the
 * row in each place, -1 where the room is shut. */
static void rv_places(int *row_at) {
    int place;
    for (place = 0; place < 9; place++) row_at[place] = -1;
    for (u32 row = 0U; row < menu_row_count; row++) {
        for (place = 0; place < (int)MENU_TILES; place++)
            if (home_tile[place] == menu_row[row]) break;
        if (place == (int)MENU_TILES)
            for (place = 0; place < 8 && row_at[place] >= 0; place++) {}
        row_at[place % 9] = (int)row;
    }
}

static int rv_room_x(int place) { return 7 + place % 3 * 76; }
static int rv_room_y(int place) { return 32 + place / 3 * 38; }

/* A room's name on its own board along the top. */
static void rv_name(int place, const char *name, u32 tone, u32 board) {
    int x = rv_room_x(place), y = rv_room_y(place), length = rv_length(name);
    int wide = (length > 12 ? 12 : length) * 6 - 1;
    rv_box(rv_still, x + (74 - wide) / 2 - 1, y, wide + 2, 10, board, 256U);
    (void)rv_text(x + (74 - wide) / 2, y + 1, name, tone, 12);
}

static void rv_mark_fill(int x, int y, int w, int h, u32 colour) { rv_box(rv_still, x / 2, y / 2, (w + 1) / 2, (h + 1) / 2, colour, 256U); }

static void rv_battery(u32 tone) {
    char text[8];
    int x = 236;
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        u32 length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        x = rv_text_end(x, 2, text, charging_state == 1 ? 0x9be08cU : tone) - 4;
    }
    (void)draw_bar_marks(rv_mark_fill, x * 2, 2, tone);
}

/* What the buttons do, along the bottom. */
static int rv_key(int x, const char *button, const char *word) {
    if (x > 204) return x;
    x = rv_text(x, 150, bird_key_ascii(button), RV_GOLD, 1) + 3;
    return rv_text(x, 150, word, RV_QUIET, (240 - x) / 6) + 9;
}

static void rv_footer(void) {
    const char *action = selected_action();
    int x = 8;
    rv_box(rv_still, 0, 148, RV_W, 12, 0x0c0a14U, 256U);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = rv_key(x, "B", menu_word[WORD_KEEP]);
        (void)rv_key(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (view != VIEW_MENU || menu_page)
            x = rv_key(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                         selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (action) x = rv_key(x, "A", action);
        if (selected_can_be_favorite())
            x = rv_key(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) (void)rv_key(x, "X", menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE ||
        (view != VIEW_SEARCH && view != VIEW_CHOICES && selected_note())) {
        int wide = pending_launch.kind == PENDING_LAUNCH_NONE && rv_length(selected_note()) > 24
                       ? RV_W : 153;
        rv_box(rv_still, 0, 137, wide, 11, 0x0c0a14U, 256U);
        if (pending_launch.kind != PENDING_LAUNCH_NONE) {
            int at = rv_text(8, 138, menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                                   ? WORD_REPLACE : WORD_QUEUED], RV_GOLD, 10);
            (void)rv_text(at + 6, 138, pending_launch_name(&pending_launch), RV_CREAM,
                          (150 - at - 6) / 6);
        } else {
            (void)rv_text(8, 138, selected_note(), RV_GOLD, (wide - 9) / 6);
        }
    }
}

static void rv_house(void) {
    int row_at[9];
    rv_places(row_at);
    rv_outside();
    rv_house_frame();
    rv_at.slot = -1;
    for (int place = 0; place < 9; place++) {
        int row = row_at[place];
        u32 root = row >= 0 ? menu_row[row] : home_tile[place];
        int lit = row == (int)selection && row >= 0;
        int closed = row < 0 || row_is_muted((u32)row);
        rv_room(rv_room_x(place), rv_room_y(place), root, lit, closed);
        if (row < 0) continue;
        if (lit) {
            rv_at.slot = place;
            rv_name(place, menu_node[root].label, RV_INK, RV_GOLD);
            int x = rv_room_x(place), y = rv_room_y(place);
            rv_box(rv_still, x - 2, y - 2, 78, 2, RV_GOLD, 256U);
            rv_box(rv_still, x - 2, y + 36, 78, 2, RV_GOLD, 256U);
            rv_box(rv_still, x - 2, y, 2, 36, RV_GOLD, 256U);
            rv_box(rv_still, x + 74, y, 2, 36, RV_GOLD, 256U);
        } else {
            rv_name(place, menu_node[root].label, closed ? RV_QUIET : 0xd8d0e0U, 0x181222U);
        }
    }
#ifdef BIRD_GOODBYE
    (void)rv_text(3, 2, LOOK_SAYS("HOME"), RV_QUIET, 6);
#else
    (void)rv_text(3, 2, menu_node[MENU_NODE_HOME].label, RV_QUIET, 6);
#endif
    rv_battery(RV_QUIET);
}

/* ---- the list ---- */

/* One row. end: the right edge of the words. */
static void rv_entry(u32 index, int y, int end) {
    u32 item = item_on_row(index);
    const char *name = item_name(item), *value = 0;
    int lit = index == selection;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 tone = lit ? RV_CREAM : muted ? RV_FADED : RV_INK;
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
    if (lit) rv_box(rv_still, 8, y - 2, end - 5, 11, RV_RED, 256U);
    if (value) {
        int changes = lit && item >= ITEM_NODE &&
                      menu_node[item & ITEM_INDEX].kind == MENU_KIND_SETTING;
        u32 ink = lit ? RV_GOLD : RV_RED;
        if (changes) {
            (void)rv_text(end - 5, y, ">", ink, 1);
            end -= 8;
        }
        end = rv_text_end(end, y, value, ink);
        if (changes) end = rv_text_end(end - 3, y, "<", ink);
        end -= 6;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        (void)rv_text(end - 5, y, "*", lit ? RV_GOLD : RV_RED, 1);
        end -= 9;
    }
    (void)rv_text(11, y, name, tone, (end - 11) / 6);
}

static void rv_list(int top, u32 rows, int end) {
    u32 count = current_count(), first = viewport_first(view, selection);
    if (!count) {
        if (view != VIEW_MENU) (void)rv_text(11, top, menu_word[WORD_LOADING], RV_RED, 22);
        return;
    }
    for (u32 i = 0U; i < MENU_PAGE_ROWS && i < rows && first + i < count; i++)
        rv_entry(first + i, top + (int)i * RV_PITCH, end);
}

/* Where we are, at the top of the paper. */
static const char *rv_title(void) {
    if (view == VIEW_SEARCH) return menu_word[WORD_SEARCH_HINT];
    if (view == VIEW_GAMES && active_system != ports_system(&catalog))
        return catalog_system_name(active_system);
    u32 node = view == VIEW_MENU ? menu_page : view_node();
#ifdef BIRD_GOODBYE
    return node ? menu_node[node].label : LOOK_SAYS("HOME");
#else
    return menu_node[node].label;
#endif
}

/* The paper, with its torn edge and a cobweb in the corner. */
static void rv_page(int right) {
    rv_box(rv_still, 5, 4, right - 5, 142, RV_PAGE, 256U);
    for (int y = 4; y < 146; y++) {
        u32 n = rv_noise((u32)y + 500U);
        if (n % 5U < 2U) rv_put(rv_still, 4, y, RV_PAGE);
        if ((n >> 8) % 5U < 2U) rv_put(rv_still, right, y, RV_PAGE);
        if (n % 11U == 0U) rv_put(rv_still, 6 + (int)((n >> 12) % (u32)(right - 8)), y, 0xbca880U);
    }
    /* A cobweb nobody has brushed off. */
    for (u32 row = 0U; row < sizeof(rv_web) / sizeof(rv_web[0]); row++)
        for (int i = 0; rv_web[row][i]; i++)
            if (rv_web[row][i] != ' ')
                rv_box(rv_still, right - 1 - i, 145 - (int)row, 1, 1, RV_FADED, 90U);
    rv_box(rv_still, 8, 17, right - 11, 1, RV_RED, 180U);
    (void)rv_text(11, 8, rv_title(), RV_RED, (right - 14) / 6);
}

static void rv_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)rv_text(11, 22, text, RV_INK, 26);
    if (search_length) {
        if (search_count) {
            length = append_number(text, 0U, search_count);
            text[length] = 0;
            (void)rv_text_end(228, 22, text, RV_FADED);
        } else {
            (void)rv_text(11, 36, menu_word[WORD_NO_MATCH], RV_RED, 36);
        }
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        rv_entry(first + i, 36 + (int)i * RV_PITCH, 229);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = 12 + (int)search_key_column(key) * 24;
        int y = 98 + (int)search_key_row(key) * RV_PITCH;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = !wide ? letter
                           : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE];
        if (lit) rv_box(rv_still, x - 3, y - 2, wide ? 45 : 11, 11, RV_RED, 256U);
        (void)rv_text(x, y, word, lit ? RV_CREAM : RV_INK, wide ? 7 : 1);
    }
}

/* A game's or a system's emulator and power. */
static void rv_choices(void) {
    const char *note = choices_note();
    (void)rv_text(11, 24, item_name(choices.item), RV_INK, 22);
    for (u32 row = 0U; row < current_count(); row++) {
        int y = 44 + (int)row * 32, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 tone = lit ? RV_CREAM : fixed ? RV_FADED : RV_INK;
        (void)rv_text(11, y, menu_word[row ? WORD_POWER : WORD_EMULATOR], RV_RED, 22);
        if (lit) rv_box(rv_still, 8, y + 11, 139, 11, RV_RED, 256U);
        (void)rv_text(20, y + 13, row ? choices_power_text() : choices_core_text(), tone, 19);
        if (!fixed) {
            (void)rv_text(11, y + 13, "<", tone, 1);
            (void)rv_text(139, y + 13, ">", tone, 1);
        }
    }
    if (note) (void)rv_text(11, 118, note, RV_RED, 22);
}

/* The wall beside the list: a window, an ancestor, a candle on a table. A game
 * with a picture has it hung there instead of the window and the ancestor. */
static void rv_parlour(u32 root) {
    u32 paper = rv_paper_of(root), item = item_on_row(selection);
    int game = view != VIEW_MENU && item < ITEM_NODE;
    for (int x = 0; x < RV_W; x++)
        rv_box(rv_still, x, 0, 1, 118, x % 12 < 3 ? rv_mix(paper, 0xffffffU, 16U) : paper, 256U);
    rv_box(rv_still, 0, 0, RV_W, 118, RV_NIGHT, 90U);
    rv_box(rv_still, 0, 118, RV_W, 2, 0xa87248U, 256U);
    rv_box(rv_still, 0, 120, RV_W, 40, 0x4a2e26U, 256U);
    for (int x = 20; x < RV_W; x += 44) rv_box(rv_still, x, 122, 1, 30, 0x35201cU, 256U);
    /* The candle's table. */
    rv_box(rv_still, 196, 139, 42, 3, 0x8a5a36U, 256U);
    rv_box(rv_still, 200, 142, 3, 6, 0x553420U, 256U);
    rv_box(rv_still, 231, 142, 3, 6, 0x553420U, 256U);
    rv_candle(217, 139);
    if (rv_art.w) {
        int x = (int)rv_art.x / 3 - 2, y = (int)rv_art.y / 3 - 2;
        int w = ((int)rv_art.w + 2) / 3 + 4, h = ((int)rv_art.h + 2) / 3 + 4;
        rv_box(rv_still, x - 1, y - 1, w + 2, h + 2, 0x7a5a28U, 256U);
        rv_box(rv_still, x, y, w, h, 0xd9b25aU, 256U);
        return;
    }
    /* The window: night, a moon and a dead tree. */
    rv_box(rv_still, 170, 14, 50, 46, 0x8a6a48U, 256U);
    rv_box(rv_still, 173, 17, 44, 40, 0x171a3aU, 256U);
    rv_oval(rv_still, 206, 27, 6, 6, 0xf2ecc8U, 256U);
    rv_oval(rv_still, 203, 25, 5, 5, 0x171a3aU, 256U);
    for (int i = 0; i < 18; i++) {
        rv_box(rv_still, 176 + i / 3, 56 - i * 2, 2, 2, 0x05040aU, 256U);
        if (i < 10) rv_box(rv_still, 180 + i, 36 - i / 2, 1, 1, 0x05040aU, 256U);
        if (i < 7) rv_box(rv_still, 179 + i, 46 - i, 1, 1, 0x05040aU, 256U);
    }
    rv_box(rv_still, 194, 17, 2, 40, 0x8a6a48U, 256U);
    rv_box(rv_still, 173, 36, 44, 2, 0x8a6a48U, 256U);
    rv_box(rv_still, 167, 60, 56, 3, 0xa87248U, 256U);
    rv_box(rv_still, 164, 14, 7, 48, 0x6e2430U, 256U);
    rv_box(rv_still, 219, 14, 7, 48, 0x6e2430U, 256U);
    rv_box(rv_still, 162, 11, 66, 4, 0x553420U, 256U);
    /* The ancestor: a game's own, or the room's. */
    rv_at.seed = root * 3U + 1U;
    if (game) {
        const char *name = item_name(item);
        u32 hash = 2166136261U;
        for (; name && *name; name++) hash = (hash ^ (u8)*name) * 16777619U;
        rv_at.seed = hash >> 7;
    }
    rv_at.portrait = 1;
    rv_ancestor(157, 68, rv_at.seed);
}

/* A name the list had to cut is told to its end on a brass plate below it. */
static void rv_plate(void) {
    u32 item = item_on_row(selection);
    const char *name = view == VIEW_MENU || view == VIEW_SEARCH || view == VIEW_CHOICES ||
                               view == VIEW_ADD || item == ITEM_NONE
                           ? 0 : item_name(item);
    int length = name ? rv_length(name) : 0;
    if (length <= 22) return;
    rv_box(rv_still, 5, 133, 149, 14, 0xc9a24aU, 256U);
    rv_box(rv_still, 6, 134, 147, 12, 0x2a1c14U, 256U);
    (void)rv_text(9, 136, language_byte(name[0]) || length <= 24 ? name : name + 20, RV_GOLD, 23);
}

/* ---- the frame ---- */

/* Everything that holds still, for the menu as it is now. */
static void rv_compose(void) {
    int picture = view_takes_pictures() && picture_width && picture_item == selected_game() &&
                  view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD;
    rv_art.w = rv_art.h = rv_art.item = 0U;
    rv_at.home = rv_at_home();
    rv_at.parlour = rv_at.portrait = 0;
    if (rv_at.home) {
        rv_house();
        rv_footer();
        return;
    }
    u32 root = rv_room_of_view();
    int right = view == VIEW_SEARCH ? 237 : 153, end = 150;
    if (picture) {
        rv_art.w = picture_width, rv_art.h = picture_height, rv_art.item = picture_item;
        rv_art.x = RG34XX_FB_WIDTH - 24U - picture_width, rv_art.y = 39U;
        if ((int)(rv_art.x / 3U) - 6 < right) right = (int)(rv_art.x / 3U) - 6, end = right - 3;
    }
    rv_at.parlour = view != VIEW_SEARCH;
    rv_parlour(root);
    rv_page(right);
    if (view == VIEW_SEARCH) {
        rv_search();
    } else if (view == VIEW_CHOICES) {
        rv_choices();
    } else if (view == VIEW_ADD) {
        (void)rv_text(11, RV_LIST_Y + 1, item_name(add_item), RV_FADED, 22);
        rv_list(RV_LIST_Y + 14, 8U, end);
    } else {
        /* What is known of the game takes the last rows' place. */
        struct look_lines told;
        if (!look_lines(&told, 0)) rv_list(RV_LIST_Y + 1, RV_ROWS, end);
        else {
            rv_list(RV_LIST_Y + 1, (u32)((112 - RV_LIST_Y) / RV_PITCH), end);
            (void)rv_text(11, 114, told.who, RV_INK, (end - 11) / 6);
            (void)rv_text(11, 124, told.what, RV_FADED, (end - 11) / 6);
        }
    }
    rv_footer();
    if (view != VIEW_SEARCH) rv_battery(RV_CREAM); /* search needs the wall */
    if (!pending_launch.kind && !selected_note()) rv_plate();
}

/* The frame: what holds still, and over it what moves. tick 0: at rest. */
static void rv_moving(u32 tick) {
    for (u32 i = 0U; i < RV_W * RV_H; i++) rv_frame[i] = rv_still[i];
    if (rv_at.home) {
        int row_at[9], sx = rv_at.slot >= 0 ? rv_at.slot % 3 : 1;
        int sy = rv_at.slot >= 0 ? rv_at.slot / 3 : 1;
        rv_places(row_at);
        /* The light leaving the last room. */
        if (rv_at.fade && rv_at.old >= 0 && rv_at.old != rv_at.slot)
            rv_box(rv_frame, rv_room_x(rv_at.old), rv_room_y(rv_at.old) + 10, 74, 26, 0xffb850U,
                   rv_at.fade * 30U);
        /* The eyes turn to the lit room. */
        for (int place = 0; place < 9; place++) {
            int row = row_at[place], x = rv_room_x(place), y = rv_room_y(place);
            u32 root;
            if (row < 0 || row_is_muted((u32)row)) continue;
            root = menu_row[row];
            int dx = sx - place % 3, dy = sy - place / 3;
            if (root == 3U) rv_small_eyes(x + 54, y + 12, dx, dy);
            if (root == 7U) rv_small_eyes(x + 30, y + 13, dx, dy), rv_small_eyes(x + 50, y + 13, dx, dy);
            if (root == 10U) rv_small_eyes(x + 48, y + 13, dx, dy);
        }
        /* The lit room's lamp gutters like a candle. */
        if (rv_at.slot >= 0 && row_at[rv_at.slot] >= 0) {
            u32 root = menu_row[row_at[rv_at.slot]], n = tick ? rv_noise(tick) : 0U;
            int x = rv_room_x(rv_at.slot), y = rv_room_y(rv_at.slot);
            int lamp = x + (root == 3U || root == 7U ? 68 : 37);
            rv_glow(rv_frame, lamp, y + 16, 9 + (int)(n & 3U), 0xffe0a0U, 60U + (n >> 4) % 130U, x,
                    y + 10, x + 74, y + 36);
        }
        if (rv_at.ghost) rv_figure(120, 21, 1);
        rv_raven(rv_frame, 161, 0, rv_at.slot >= 0 && sx == 2 ? 1 : -1, tick % 37U == 7U);
        /* Now and then a bat crosses the sky. */
        if (tick) {
            u32 at = tick % 90U;
            if (at < 40U) rv_bat((int)at * 3 - 10, 6 + (int)((at / 3U) % 3U), (int)(at & 1U));
        }
    } else if (rv_at.parlour) {
        if (rv_at.ghost && !rv_art.w) rv_figure(208, 44, 0);
        if (rv_at.portrait)
            rv_eyes(157, 68, rv_at.seed, -1, rv_at.down, tick % 43U == 19U);
        rv_flame(217, 139, tick);
    }
}

static int rv_stirring(u64 now);

/* A whole new frame, after anything changed. 0: not the handheld's screen, and
 * the plain menu draws itself. */
static int look_frame(void) {
    if (!look_screen()) return 0;
    u32 code = view_code(), row = selection;
    if (!rv_drawn) {
        rv_drawn = 1U;
        rv_input_ms = boot_ms();
        rv_next_ms = rv_input_ms + RAVEN_FRAME_MS;
        rv_at.code = code, rv_at.row = row, rv_at.slot = rv_at.old = -1;
    }
    int changed = code != rv_at.code || row != rv_at.row, arrived = code != rv_at.code;
    int old = rv_at.home && !arrived ? rv_at.slot : -1;
    rv_at.down = view == VIEW_MENU || current_count() < 2U
                     ? (int)(selection > 2U ? 2U : selection)
                     : (int)(selection % RV_ROWS * 3U / RV_ROWS);
    rv_compose();
    if (changed) {
        /* Someone at the window: on coming into a room, and now and then. It
         * is gone by the next press. */
        rv_at.arrivals++;
        rv_at.ghost = (arrived && rv_at.arrivals % 3U == 2U) || rv_at.arrivals % 11U == 0U ? 9U : 0U;
        if (old >= 0 && old != rv_at.slot) rv_at.old = old, rv_at.fade = 3U;
        else if (arrived) rv_at.fade = 0U;
    }
    /* A light that nothing will put out is not left burning. */
    if (!rv_stirring(boot_ms())) rv_at.fade = 0U;
    rv_at.code = code, rv_at.row = row;
    rv_moving(0U);
    rv_show();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the dark house. With the pad already open the
 * whole frame follows at once. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    rv_outside();
    rv_house_frame();
    for (int place = 0; place < 9; place++)
        rv_room(rv_room_x(place), rv_room_y(place), (u32)place + 1U, 0, 0);
    for (u32 i = 0U; i < RV_W * RV_H; i++) rv_frame[i] = rv_still[i];
    rv_raven(rv_frame, 161, 0, -1, 0);
    rv_known = 0U;
    rv_present();
    pending_render_invalid = 0U;
    return 1;
}

/* Home is three floors of three rooms: left and right go along a floor, up and
 * down between floors, round at the ends, past rooms that are not there. */
static int look_move(u32 code, int *direction, u32 *steps) {
    int row_at[9], place = 0, across, down, target = -1;
    if (!rv_at_home() || code_state || !look_screen()) return 0;
    across = code == BTN_DPAD_LEFT ? -1 : code == BTN_DPAD_RIGHT ? 1 : 0;
    down = code == BTN_DPAD_UP ? -1 : code == BTN_DPAD_DOWN ? 1 : 0;
    if (!across && !down) return 0;
    rv_places(row_at);
    while (place < 8 && row_at[place] != (int)selection) place++;
    for (int n = 1; n < 3 && target < 0; n++) {
        int x = (place % 3 + across * n + 3) % 3, y = (place / 3 + down * n + 3) % 3;
        target = row_at[y * 3 + x];
        /* Nothing straight above or below: any room on that floor. */
        for (int other = 0; down && target < 0 && other < 3; other++) target = row_at[y * 3 + other];
    }
    *direction = 0;
    *steps = 0U;
    if (target >= 0 && target != (int)selection) {
        *direction = target > (int)selection ? 1 : -1;
        *steps = (u32)(target > (int)selection ? target - (int)selection : (int)selection - target);
    }
    return 1;
}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0; /* every button does what it does in the plain menu */
}

static void look_input(void) {
    u64 now = boot_ms();
    if (now - rv_input_ms >= RAVEN_REST_MS) rv_next_ms = now + RAVEN_FRAME_MS;
    rv_input_ms = now;
}

static int rv_stirring(u64 now) {
    return rv_drawn && (rv_at.home || rv_at.parlour) && now - rv_input_ms < RAVEN_REST_MS &&
           !menu_dim_level && !saver && look_may_animate();
}

static void rv_tick_frame(void) {
    rv_tick++;
    if (rv_at.fade) rv_at.fade--;
    if (rv_at.ghost) rv_at.ghost--;
    rv_moving(rv_tick);
    rv_present();
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!rv_stirring(now)) return timeout_ms;
    wait = rv_next_ms > now ? rv_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now)) rv_input_ms = now;
    if (!rv_stirring(now)) return;
    if (now < rv_next_ms) return;
    rv_next_ms = now + RAVEN_FRAME_MS;
    if (now - rv_input_ms + RAVEN_FRAME_MS < RAVEN_REST_MS) {
        rv_tick_frame();
    } else { /* the last one before the house falls still: nothing mid-air */
        rv_at.fade = rv_at.ghost = 0U;
        rv_moving(0U);
        rv_present();
    }
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A page of the old house's paper in a gilt frame; the chosen line is underlined
 * in red ink. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 42 + v->count * 15, x0 = 40, x1 = 200, top = (RV_H - h) / 2, bottom = top + h;
    u32 *back = (u32 *)(void *)fb; /* what the panel covers, kept meanwhile */
    for (int i = 0; i < RV_W * RV_H; i++) back[i] = rv_still[i];
    rv_box(rv_still, x0 - 4, top - 4, x1 - x0 + 8, h + 8, RV_INK, 256U);
    rv_box(rv_still, x0 - 3, top - 3, x1 - x0 + 6, h + 6, RV_GOLD, 256U);
    rv_box(rv_still, x0, top, x1 - x0, h, RV_PAGE, 256U);
    rv_box(rv_still, x0 + 8, top + 18, x1 - x0 - 16, 1, RV_FADED, 256U);
    (void)rv_text(x0 + 10, top + 8, v->title, RV_RED, 14);
    if (v->battery[0]) (void)rv_text_end(x1 - 10, top + 8, v->battery, RV_FADED);
    for (int row = 0; row < v->count; row++) {
        int y = top + 22 + row * 15, lit = row == v->at, end = x1 - 14;
        u32 tone = lit ? RV_CREAM : RV_INK;
        if (lit) rv_box(rv_still, x0 + 8, y, x1 - x0 - 16, 14, RV_RED, 256U);
        if (row == v->light) {
            end = rv_text_end(end, y + 3, ">", tone) - 3;
            end = rv_text_end(end, y + 3, v->value, tone) - 3;
            end = rv_text_end(end, y + 3, "<", tone) - 4;
        }
        (void)rv_text(x0 + 16, y + 3, v->label[row], tone, (end - x0 - 16) / 6);
    }
    int x = rv_text(x0 + 10, bottom - 14, "A ", RV_RED, 3);
    x = rv_text(x, bottom - 14, v->open, RV_FADED, 10) + 10;
    x = rv_text(x, bottom - 14, "B ", RV_RED, 3);
    (void)rv_text(x, bottom - 14, v->back, RV_FADED, 10);
    struct quick_rect at = {x0 - 4, top - 4, x1 + 4, bottom + 4};
    quick_art3(rv_still, RV_W, at);
    for (int i = 0; i < RV_W * RV_H; i++) rv_still[i] = back[i];
    return (struct quick_rect){0, 0, 0, 0};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    (void)rv_text(99, 3, goodbye_word, 0xf4e6c8U, 120);
    for (u32 i = 0U; i < RV_W * RV_H; i++) rv_frame[i] = rv_still[i];
    rv_known = 0U;
    rv_present();
}
#endif
