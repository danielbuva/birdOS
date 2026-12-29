/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lorikeet: a list with one strong colour for each console, the game's box art
 * beside it and a page of details behind Right (apps/lorikeet/README.md). Built
 * only as a look (launcher/bird-look.h). Part of bird-launcher.c.
 *
 * The menu itself is the launcher's; this file draws. The screen is composed in
 * a canvas and only the parts whose contents changed are composed and copied
 * again. A change of place or colour is composed once and then uncovered in a
 * few steps, so its transition costs one screen's copy, as a cut does. */

#include "assets.generated.h"
#include "colours.h"

#define LO_W 720
#define LO_H 480
#define LO_HEAD 74
#define LO_TOP 78
#define LO_PITCH 44
#define LO_ROWS 8
#define LO_FOOT (LO_TOP + LO_ROWS * LO_PITCH + 8) /* 438 */
#define LO_SPLIT 408 /* the list's width beside the art */
#define LO_PANEL_X 416
#define LO_PANEL_W 292

#define LO_WHITE 0xffffffU
#define LO_DARK 0x0c0c10U
#define LO_CARD 0x141419U

#define LO_STEP_MS 16U
#ifndef LO_WIPE_MS
#define LO_WIPE_MS 112U /* 0: a new screen cuts */
#endif
#ifndef LO_PILL_MS
#define LO_PILL_MS 80U  /* 0: the highlight cuts */
#endif
#define LO_REST_MS 120U /* a list being scrolled loads nothing */

static u32 lo_canvas[LO_W * LO_H] __attribute__((aligned(4096)));

/* What the parts of the screen hold, 0: unknown. */
static u64 lo_head_key, lo_row_key[LO_ROWS], lo_panel_key, lo_foot_key, lo_scene;

static struct {
    int detail;            /* a game's page is open ... */
    u32 detail_code;       /* ... over this list */
    u32 first, list_code;  /* the list's first row shown */
    u32 selected;          /* last drawn */
    u32 depth;             /* for the way a scene comes in */
    int pill_y, pill_from, pill_to;
    u64 pill_start, wipe_start, next, rest_due;
    u32 wipe_done;         /* of 256 */
    u32 wipe_way;          /* 0 none, then LO_FROM_* */
    u32 art_item;          /* whose art and facts are in picture_blocks */
    u32 rest_item;
    u32 art_w, art_h;
    int facts;
} lo = {.art_item = ITEM_NONE, .rest_item = ITEM_NONE};

enum { LO_FROM_RIGHT = 1, LO_FROM_LEFT, LO_FROM_BOTTOM, LO_FROM_TOP };

static struct art_about lo_about;

/* ---- drawing ---- */

static int lo_x0, lo_y0, lo_x1 = LO_W, lo_y1 = LO_H; /* the clip */

static void lo_clip(int x0, int y0, int x1, int y1) {
    lo_x0 = x0 < 0 ? 0 : x0, lo_y0 = y0 < 0 ? 0 : y0;
    lo_x1 = x1 > LO_W ? LO_W : x1, lo_y1 = y1 > LO_H ? LO_H : y1;
}
static void lo_unclip(void) { lo_clip(0, 0, LO_W, LO_H); }

static void lo_fill(int x, int y, int w, int h, u32 colour) {
    int x1 = x + w, y1 = y + h;
    if (x < lo_x0) x = lo_x0;
    if (y < lo_y0) y = lo_y0;
    if (x1 > lo_x1) x1 = lo_x1;
    if (y1 > lo_y1) y1 = lo_y1;
    for (; y < y1; y++)
        for (int at = x; at < x1; at++) lo_canvas[y * LO_W + at] = colour;
}

/* A box with rounded corners. */
static void lo_round(int x, int y, int w, int h, int r, u32 colour) {
    for (int row = 0; row < h; row++) {
        int from = row < r ? r - row : row >= h - r ? r - (h - 1 - row) : 0, in = 0;
        if (from) {
            int left = r * r - from * from + r; /* how far the circle reaches */
            while ((in + 1) * (in + 1) <= left) in++;
            in = r - in;
        }
        lo_fill(x + in, y + row, w - 2 * in, 1, colour);
    }
}

static u32 lo_mix(u32 under, u32 over, u32 part) { /* part of 256 */
    u32 rb = ((under & 0xff00ffU) * (256U - part) + (over & 0xff00ffU) * part) >> 8 & 0xff00ffU;
    u32 g = ((under & 0x00ff00U) * (256U - part) + (over & 0x00ff00U) * part) >> 8 & 0x00ff00U;
    return rb | g;
}

static int lo_advance(u32 size, u8 c) {
    if (language_byte((char)c)) {
        if (c < 0x20U) return c > menu_glyphs[0] ? 0 : (int)(lo_cap[size] / 7U) * 6;
        return (int)(lo_cap[size] / 7U) * 11;
    }
    if (c < 32U || c > 126U) return (int)lo_cap[size] / 3;
    int advance = lo_glyphs[size][c - 32U].advance;
    return advance ? advance : (int)lo_cap[size] / 3;
}

static int lo_width(u32 size, const char *text, u32 length) {
    int width = 0;
    for (u32 i = 0U; i < length; i++) width += lo_advance(size, (u8)text[i]);
    return width;
}

/* Letters on whatever is there; y is the top of the capitals. */
static int lo_put(u32 size, int x, int y, const char *text, u32 length, u32 colour) {
    u32 lead = 0U;
    for (u32 i = 0U; i < length; i++) {
        u8 c = (u8)text[i];
        if (language_byte((char)c)) {
            /* A language with letters of its own, drawn from their dots. */
            int dot = (int)lo_cap[size] / 7, wide = 0, tall = 8;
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
                    wide = 12, tall = 12, dot = (int)lo_cap[size] / 10;
            }
            for (int row = 0; dots && row < tall; row++) {
                u32 bits = wide == 5 ? dots[row] : (u32)(dots[row * 2] | dots[row * 2 + 1] << 8);
                for (int column = 0; column < wide; column++)
                    if (bits >> (wide - 1 - column) & 1U)
                        lo_fill(x + column * dot, y + row * dot - (wide == 5 ? dot : 0), dot, dot,
                                colour);
            }
        } else if (c >= 32U && c <= 126U) {
            const struct lo_glyph *glyph = &lo_glyphs[size][c - 32U];
            int left = x + glyph->left, top = y + glyph->top;
            if (glyph->width && top < lo_y1 && top + glyph->height > lo_y0) {
                const u8 *ink = lo_ink + glyph->at;
                u32 count = (u32)glyph->width * glyph->height, column = 0U;
                for (u32 done = 0U; done < count; ink++) {
                    u32 run = (u32)(*ink >> 4) + 1U, level = (*ink & 15U) / 5U;
                    done += run;
                    while (run--) {
                        int px = left + (int)column;
                        if (level && top >= lo_y0 && top < lo_y1 && px >= lo_x0 && px < lo_x1) {
                            u32 *to = &lo_canvas[top * LO_W + px];
                            *to = level == 3U ? colour : lo_mix(*to, colour, level * 85U);
                        }
                        if (++column == glyph->width) column = 0U, top++;
                    }
                }
            }
        }
        x += lo_advance(size, c);
    }
    return x;
}

static int lo_word(u32 size, int x, int y, const char *text, u32 colour) {
    return lo_put(size, x, y, text, (u32)string_length(text), colour);
}

/* One line, no wider than room. A name that is too long loses its middle: the
 * end tells two discs of a game apart. */
static int lo_line(u32 size, int x, int y, const char *text, int room, u32 colour) {
    u32 length = (u32)string_length(text);
    if (lo_width(size, text, length) <= room) return lo_put(size, x, y, text, length, colour);
    int dots = lo_width(size, "...", 3U);
    u32 tail = length < 9U ? length / 3U : 9U, head = 0U;
    int end = lo_width(size, text + length - tail, tail), width = 0;
    while (head + tail < length) {
        int advance = lo_advance(size, (u8)text[head]);
        if (width + advance + dots + end > room) break;
        width += advance;
        head++;
    }
    while (head && text[head - 1U] == ' ') head--;
    x = lo_put(size, x, y, text, head, colour);
    x = lo_put(size, x, y, "...", 3U, colour);
    return lo_put(size, x, y, text + length - tail, tail, colour);
}

/* A name on up to `most` lines, broken between words. Returns the next y. */
static int lo_wrapped(u32 size, int x, int y, const char *text, int room, u32 most, int pitch,
                      u32 colour) {
    u32 at = 0U, length = (u32)string_length(text);
    for (u32 line = 0U; line < most && at < length; line++, y += pitch) {
        u32 end = at, space = 0U;
        int width = 0;
        while (end < length && width + lo_advance(size, (u8)text[end]) <= room) {
            width += lo_advance(size, (u8)text[end]);
            if (text[end] == ' ') space = end;
            end++;
        }
        if (end < length && line + 1U == most) {
            (void)lo_line(size, x, y, text + at, room, colour);
            return y + pitch;
        }
        if (end < length && space > at) end = space;
        if (end == at) break;
        (void)lo_put(size, x, y, text + at, end - at, colour);
        at = end;
        while (at < length && text[at] == ' ') at++;
    }
    return y;
}

/* ---- colours ---- */

static u32 lo_luminance(u32 colour) {
    /* Squares stand in for the sRGB curve: only used to pick an ink. */
    u32 r = colour >> 16 & 255U, g = colour >> 8 & 255U, b = colour & 255U;
    return r * r * 54U + g * g * 183U + b * b * 19U;
}

/* White on the deep colours, near black on the bright ones: whichever stands
 * out more. The test holds this to the true contrast of every colour. */
static u32 lo_ink_on(u32 colour) { return lo_luminance(colour) > 3400000U ? LO_DARK : LO_WHITE; }

static int lo_system_row(u32 system) {
    const char *title = catalog_system_name(system);
    for (u32 i = 0U; i < sizeof(lo_systems) / sizeof(lo_systems[0]); i++)
        if (string_equal(title, lo_systems[i].title)) return (int)i;
    return -1;
}

/* A console without a row keeps one of these, always the same one. */
static u32 lo_system_colour(u32 system) {
    static const u32 others[] = {0x8e2c6bU, 0x25608aU, 0x7a5200U, 0x2f6b3cU, 0x5b3fa8U, 0x9c3b23U};
    int row = lo_system_row(system);
    u32 sum = 0U;
    if (row >= 0) return lo_systems[row].colour;
    for (const char *at = catalog_system_name(system); *at; at++) sum = sum * 31U + (u8)*at;
    return others[sum % (sizeof(others) / sizeof(others[0]))];
}

/* Each root of the tree has a colour as well, for the places that are no console. */
static u32 lo_root_colour(u32 node) {
    static const u32 colours[] = {
        0x1565c0U /* Play */, 0xc2185bU /* Listen */, 0x6d4c33U /* Read */, 0xbf360cU /* Watch */,
        0x2e7d32U /* Create */, 0x5e35b1U /* Tools */, 0x455a64U /* Recent */,
        0x00695cU /* Manage */, 0xa31515U /* Quit */};
    u32 place = 0U;
    while (node && menu_parent(node)) node = menu_parent(node);
    for (u32 i = 1U; i <= node && i < menu_node_count; i++)
        if (!menu_parent(i)) place++;
    return place && place <= 9U ? colours[place - 1U] : 0x1565c0U;
}

static int lo_game_view(void) {
    return view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
           view == VIEW_COLLECTION;
}

/* The console the screen stands for, or ITEM_NONE. */
static u32 lo_console(void) {
    u32 item = item_on_row(selection);
    if (view == VIEW_GAMES) return active_system;
    if (view == VIEW_CHOICES) item = choices.item;
    else if (view == VIEW_ADD) item = add_item;
    if (item < ITEM_MEDIA) return catalog_entry_system(item);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return item & ITEM_INDEX;
    return ITEM_NONE;
}

static u32 lo_colour(void) {
    u32 console = lo_console(), node = view_node();
    if (console != ITEM_NONE && console < catalog.system_count) return lo_system_colour(console);
    if (!node && view == VIEW_MENU) {
        u32 item = item_on_row(selection);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = item & ITEM_INDEX;
    }
    return lo_root_colour(node);
}

/* ---- what is on screen ---- */

static int lo_detail_shown(void) {
    return lo.detail && lo_game_view() && lo.detail_code == view_code() &&
           selection < current_count() && item_on_row(selection) < ITEM_MEDIA;
}

/* The list shares the screen with a panel where its rows are consoles or games. */
static int lo_split(void) {
    if (view == VIEW_GAMES || view == VIEW_SYSTEMS || view == VIEW_FAVORITES ||
        view == VIEW_RECENT || view == VIEW_COLLECTION)
        return current_count() != 0U;
    return 0;
}

static u64 lo_hash(u64 key, u64 value) { return (key ^ value) * 1099511628211UL; }
static u64 lo_hash_text(u64 key, const char *text) {
    while (text && *text) key = lo_hash(key, (u8)*text++);
    return lo_hash(key, 0U);
}

/* A setting's or a fact's value, and the row's name without it. */
static const char *lo_value(u32 item, const char **name, int *changes) {
    const struct menu_node *node;
    const char *text;
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_SETTING && node->kind != MENU_KIND_INFO) return 0;
    text = node->kind == MENU_KIND_SETTING ? setting_text[node->target] : info_text[node->target];
    if (!text[0] || string_length(node->label) >= string_length(text)) return 0;
    *name = node->label;
    *changes = node->kind == MENU_KIND_SETTING;
    text += string_length(node->label);
    while (*text == ' ') text++;
    return text;
}

/* ---- the header and the footer ---- */

BAR_PUT(lorikeet_mark_put, { if (x >= lo_x0 && x < lo_x1 && y >= lo_y0 && y < lo_y1) lo_canvas[y * LO_W + x] = lo_mix(lo_canvas[y * LO_W + x], colour, share); })

static void lo_header(u32 colour) {
    u32 ink = lo_ink_on(colour), count = current_count(), length = 0U;
    const char *title, *note = selected_note();
    char at[24], charge[8];
    int end = LO_W - 20;
    u64 key;
    u32 charge_length = 0U;
    title = view == VIEW_CHOICES ? item_name(choices.item)
            : view == VIEW_SEARCH ? menu_node[view_node()].label
#ifdef BIRD_GOODBYE
            : view == VIEW_MENU ? (menu_page ? menu_node[menu_page].label : LOOK_SAYS("HOME"))
#else
            : view == VIEW_MENU ? (menu_page ? menu_node[menu_page].label : menu_node[MENU_NODE_HOME].label)
#endif
                                : current_sidebar_label();
    if (!title) title = "";
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        title = pending_launch_name(&pending_launch);
        note = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM ? WORD_REPLACE
                                                                          : WORD_QUEUED];
    }
    if (view != VIEW_CHOICES && count > 1U && selection < count &&
        !(view == VIEW_SEARCH && selection == SEARCH_KEYS)) {
        length = append_number(at, 0U, selection + 1U);
        at[length++] = '/';
        length = append_number(at, length, count);
    }
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        charge_length = append_number(charge, 0U, (u32)battery_percent);
        charge[charge_length++] = '%';
        if (charging_state == 1) charge[charge_length++] = '+';
    }
    charge[charge_length] = 0, at[length] = 0;
    key = lo_hash_text(lo_hash_text(lo_hash_text(lo_hash_text(colour + 1U, title), note), at), charge) ^ menu_marks << 24;
    if (key == lo_head_key) return;
    lo_head_key = key;
    lo_clip(0, 0, LO_W, LO_HEAD);
    lo_fill(0, 0, LO_W, LO_HEAD, colour);
    end -= lo_width(LO_ROW, charge, charge_length);
    (void)lo_put(LO_ROW, end, 18, charge, charge_length, ink);
    end = draw_bar_smooth(lorikeet_mark_put, end - 8, 15, ink, BAR_BOLD);
    if (length) {
        end -= lo_width(LO_ROW, at, length) + 22;
        (void)lo_put(LO_ROW, end, 18, at, length, ink);
    }
    (void)lo_line(LO_TITLE, 20, note ? 9 : 20, title, end - 44, ink);
    if (note) (void)lo_line(LO_SMALL, 20, 51, note, LO_W - 40, ink);
    lo_fill(20, LO_HEAD - 4, LO_W - 40, 3, ink);
    lo_unclip();
}

static void lo_dot(int x, int y, int w, int h, u32 tone) { lo_round(x, y, w, h, 0, tone); }
/* A button in a circle, or a longer tag, then what it does. */
static int lo_hint(int x, const char *button, const char *word, u32 colour, u32 ink) {
    int wide = lo_width(LO_SMALL, button, (u32)string_length(button)) + 14;
    if (wide < 26) wide = 26;
    lo_round(x, LO_FOOT + 8, wide, 26, 13, bird_key_fill(button, ink));
    (void)lo_word(LO_SMALL, x + (wide - lo_width(LO_SMALL, button, (u32)string_length(button))) / 2,
                  LO_FOOT + 13, bird_key_mark(button), bird_key_ink(button, colour));
    bird_key_over(button, x + wide / 2, LO_FOOT + 21, 24, bird_key_ink(button, colour), lo_dot);
    return lo_word(LO_SMALL, x + wide + 7, LO_FOOT + 13, word, ink) + 20;
}

static void lo_footer(u32 colour) {
    u32 ink = lo_ink_on(colour);
    const char *button[5], *word[5], *action = selected_action();
    u32 count = 0U;
    u64 key = lo_hash(colour + 1U, button_layout);
    int x = 16;
#define LO_HINT(b, w) (button[count] = (b), word[count] = (w), count++)
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        LO_HINT("A", menu_word[WORD_REPLACE]);
        LO_HINT("B", menu_word[WORD_KEEP]);
    } else {
        int detail = lo_detail_shown();
        if (action) LO_HINT("A", action);
        if (detail || view != VIEW_MENU || menu_page)
            LO_HINT("B", menu_word[view == VIEW_SEARCH && search_length &&
                                   selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (selected_can_be_favorite())
            LO_HINT("Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE) LO_HINT("X", menu_word[WORD_RANDOM]);
        if (!detail && lo_game_view() && selection < current_count() &&
            item_on_row(selection) < ITEM_MEDIA)
            LO_HINT(">", "INFO");
    }
#undef LO_HINT
    for (u32 i = 0U; i < count; i++) key = lo_hash_text(lo_hash_text(key, button[i]), word[i]);
    if (key == lo_foot_key) return;
    lo_foot_key = key;
    lo_clip(0, LO_FOOT, LO_W, LO_H);
    lo_fill(0, LO_FOOT, LO_W, LO_H - LO_FOOT, colour);
    for (u32 i = 0U; i < count && x < LO_W - 60; i++)
        x = lo_hint(x, button[i], word[i], colour, ink);
    lo_unclip();
}

/* ---- the list ---- */

static void lo_row_text(u32 row, int top, int width, u32 ink, u32 under) {
    u32 item = item_on_row(row);
    const char *name = item_name(item), *value;
    int changes = 0, end = width - 22, y = top + 12;
    u32 tone = ink;
    if (!name) return;
    if (view == VIEW_MENU && row_is_muted(row)) tone = lo_mix(under, ink, 176U);
    if (view == VIEW_ADD ? add_row_is_member(row)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        lo_round(end - 10, top + LO_PITCH / 2 - 5, 10, 10, 5, tone);
        end -= 22;
    }
    value = lo_value(item, &name, &changes);
    if (value) {
        int chosen = row == selection && changes;
        int wide = lo_width(LO_ROW, value, (u32)string_length(value));
        if (wide > 320) wide = 320;
        if (chosen) (void)lo_word(LO_ROW, end - 10, y, ">", tone), end -= 24;
        (void)lo_line(LO_ROW, end - wide, y, value, wide, tone);
        end -= wide + 14;
        if (chosen) (void)lo_word(LO_ROW, end - 10, y, "<", tone), end -= 24;
    } else if (view == VIEW_MENU && item >= ITEM_NODE && item < ITEM_SYSTEM &&
               (menu_node[item & ITEM_INDEX].kind == MENU_KIND_PAGE ||
                menu_node[item & ITEM_INDEX].kind == MENU_KIND_LIST)) {
        (void)lo_word(LO_ROW, end - 8, y, ">", tone);
        end -= 24;
    }
    (void)lo_line(LO_ROW, 30, y, name, end - 30, tone);
}

/* One place of the list: its row and whatever part of the highlight lies on it.
 * The name is drawn again in the console's colour where the highlight is. */
static void lo_row(u32 place, u32 colour, int width) {
    u32 ink = lo_ink_on(colour), count = current_count(), row = lo.first + place;
    int top = LO_TOP + (int)place * LO_PITCH, over = lo.pill_y - top, on;
    u32 item = row < count ? item_on_row(row) : ITEM_NONE;
    const char *name = item == ITEM_NONE ? 0 : item_name(item), *value = 0;
    int changes = 0;
    u64 key;
    if (row == selection) look_chosen(top, top + LO_PITCH);
    on = count && selection < count && over > -LO_PITCH && over < LO_PITCH;
    key = lo_hash(lo_hash(colour + 1U, width), on ? (u64)(over + 100) : 0U);
    key = lo_hash(lo_hash(key, item), row == selection);
    if (name) {
        value = lo_value(item, &name, &changes);
        key = lo_hash_text(lo_hash_text(key, name), value);
        key = lo_hash(key, (u64)(view == VIEW_ADD ? add_row_is_member(row) : is_item_favorite(item)) |
                               (u64)(view == VIEW_MENU && row_is_muted(row)) << 1);
    }
    if (!place && !count) key = lo_hash(key, view + 2U);
    if (key == lo_row_key[place]) return;
    lo_row_key[place] = key;
    lo_clip(0, top, width, top + LO_PITCH);
    lo_fill(0, top, width, LO_PITCH, colour);
    if (name) lo_row_text(row, top, width, ink, colour);
    else if (!place && !count && view != VIEW_MENU)
        (void)lo_word(LO_ROW, 30, top + 12, menu_word[WORD_LOADING], ink);
    if (on) {
        int y = lo.pill_y + 2;
        lo_round(16, y, width - 24, LO_PITCH - 4, 12, ink);
        lo_clip(16, y > top ? y : top, width - 8,
                y + LO_PITCH - 4 < top + LO_PITCH ? y + LO_PITCH - 4 : top + LO_PITCH);
        if (name) lo_row_text(row, top, width, colour, ink);
    }
    lo_unclip();
}

static void lo_list(u32 colour) {
    int width = lo_split() ? LO_SPLIT : LO_W;
    for (u32 place = 0U; place < LO_ROWS; place++) lo_row(place, colour, width);
}

/* ---- art ---- */

/* The game whose art the screen wants, or ITEM_NONE. */
static u32 lo_wanted(void) {
    u32 item;
    if (!lo_game_view() || selection >= current_count()) return ITEM_NONE;
    item = item_on_row(selection);
    return item < ITEM_MEDIA ? item : ITEM_NONE;
}

static int lo_art_allowed(void) {
    return look_may_animate() && pictures_installed && pictures_mode < PICTURES_OFF;
}

static void lo_load(u32 item) {
    const struct art_entry *entry = entry_of_game(item);
    lo.art_item = item;
    lo.art_w = lo.art_h = 0U;
    lo.facts = 0;
    if (!entry) return;
    if (entry->width && entry->height &&
        look_read_picture(item, 0, picture_blocks, &lo.art_w, &lo.art_h) == 0)
        lo.art_w = lo.art_h = 0U;
    if (entry->about)
        lo.facts = read_exact(art_pix_fd, &lo_about, sizeof(lo_about),
                              (u64)entry->about * ART_UNIT) == 0;
    /* What is on screen now came from the launcher's buffer. */
    picture_item = PICTURE_NOT_READ;
}

/* A short word for a console or a root, in large letters. */
static const char *lo_badge(void) {
    u32 console = lo_console();
    int row;
    if (console == ITEM_NONE || console >= catalog.system_count) return "";
    row = lo_system_row(console);
    return row >= 0 ? lo_systems[row].code : "";
}

/* The box art on its card, or the console's badge where there is none. */
static void lo_art_box(int x, int y, int w, int h, u32 item, u32 colour) {
    int have = item != ITEM_NONE && lo.art_item == item && lo.art_w && lo_art_allowed();
    lo_round(x, y, w, h, 16, LO_CARD);
    if (have && (int)lo.art_w <= w && (int)lo.art_h <= h) {
        int ax = x + (w - (int)lo.art_w) / 2, ay = y + (h - (int)lo.art_h) / 2;
        art_draw(lo_canvas + ay * LO_W + ax, LO_W, picture_blocks, lo.art_w, lo.art_h);
    } else {
        const char *code = lo_badge();
        u32 length = (u32)string_length(code);
        int wide = lo_width(LO_HUGE, code, length);
        u32 size = wide <= w - 24 ? LO_HUGE : LO_TITLE;
        wide = lo_width(size, code, length);
        (void)lo_put(size, x + (w - wide) / 2, y + (h - lo_cap[size]) / 2, code, length,
                     lo_mix(colour, LO_WHITE, 96U));
    }
}

/* "1994  MAKER", "GENRE  2 PLAYERS". Returns the length. */
static u32 lo_fact(u32 which, char *out, u32 room) {
    u32 length = 0U;
    const char *text = 0;
    u32 size = 0U;
    if (which == 0U && lo_about.year) {
        length = append_number(out, 0U, lo_about.year % 10000U);
    } else if (which == 1U) {
        text = lo_about.developer, size = sizeof(lo_about.developer);
    } else if (which == 2U) {
        text = lo_about.publisher, size = sizeof(lo_about.publisher);
    } else if (which == 3U) {
        text = lo_about.genre, size = sizeof(lo_about.genre);
    } else if (which == 4U && lo_about.players) {
        const char *word = menu_word[lo_about.players == 1U ? WORD_PLAYER : WORD_PLAYERS];
        length = append_number(out, 0U, lo_about.players);
        out[length++] = ' ';
        while (*word && length + 1U < room) out[length++] = *word++;
    }
    /* The index's words are plain ASCII, in small letters too: the menu has
     * capitals, and its small letters stand for marks. */
    for (u32 i = 0U; i < size && text[i] && length + 1U < room; i++)
        out[length++] = text[i] >= 'a' && text[i] <= 'z' ? (char)(text[i] - 32) : text[i];
    out[length] = 0;
    return length;
}

static void lo_panel(u32 colour) {
    u32 ink = lo_ink_on(colour), item = lo_wanted();
    int have = item != ITEM_NONE && lo.art_item == item && lo_art_allowed();
    u64 key;
    char line[64];
    int y;
    if (!lo_split()) {
        lo_panel_key = 0U;
        return;
    }
    key = lo_hash(lo_hash(lo_hash(colour + 1U, item), have), lo_console());
    if (key == lo_panel_key) return;
    lo_panel_key = key;
    lo_clip(LO_SPLIT, LO_TOP, LO_W, LO_FOOT);
    lo_fill(LO_SPLIT, LO_TOP, LO_W - LO_SPLIT, LO_FOOT - LO_TOP, colour);
    /* Beside the consoles: the chosen one's badge. Beside games: the art. */
    lo_art_box(LO_PANEL_X, LO_TOP + 2, LO_PANEL_W, view == VIEW_SYSTEMS ? 348 : 284, item, colour);
    y = LO_TOP + 296;
    if (view == VIEW_SYSTEMS) {
        /* Nothing more. */
    } else if (have && lo.facts) {
        static const u8 pairs[] = {0, 1, 3, 4};
        for (u32 row = 0U; row < 2U; row++) {
            u32 length = lo_fact(pairs[row * 2U], line, sizeof(line));
            if (length && length + 2U < sizeof(line)) line[length++] = ' ', line[length++] = ' ';
            (void)lo_fact(pairs[row * 2U + 1U], line + length, (u32)sizeof(line) - length);
            if (line[0]) {
                (void)lo_line(LO_SMALL, LO_PANEL_X + 4, y, line, LO_PANEL_W - 8, ink);
                y += 26;
            }
        }
    }
    lo_unclip();
}

/* ---- the whole screens ---- */

/* A game's page: the art large on the left, its name and what is known. */
static void lo_details(u32 colour) {
    u32 ink = lo_ink_on(colour), item = lo_wanted();
    int have = item != ITEM_NONE && lo.art_item == item && lo_art_allowed();
    const char *name = item_name(item);
    u64 key = lo_hash(lo_hash(lo_hash(colour + 1U, item), have), is_item_favorite(item));
    char line[64];
    int y;
    if (key == lo_panel_key) return;
    lo_panel_key = key;
    lo_clip(0, LO_TOP, LO_W, LO_FOOT);
    lo_fill(0, LO_TOP, LO_W, LO_FOOT - LO_TOP, colour);
    lo_art_box(20, LO_TOP + 6, 320, 346, item, colour);
    if (name) {
        y = lo_wrapped(LO_TITLE, 364, LO_TOP + 14, name, 336, 4U, 44, ink) + 6;
        lo_fill(364, y, 56, 4, ink);
        y += 20;
        u32 console = catalog_entry_system(item);
        (void)lo_line(LO_ROW, 364, y, catalog_system_name(console), 336, ink);
        y += 32;
        for (u32 which = 0U; have && lo.facts && which < 5U && y < LO_FOOT - 20; which++) {
            if (!lo_fact(which, line, sizeof(line))) continue;
            (void)lo_line(LO_ROW, 364, y, line, 336, ink);
            y += 32;
        }
        if (view != VIEW_FAVORITES && is_item_favorite(item) && y < LO_FOOT - 20) {
            lo_round(364, y + 5, 10, 10, 5, ink);
            (void)lo_line(LO_ROW, 382, y, menu_node[MENU_NODE_FAVORITES].label, 318, ink);
        }
    }
    lo_unclip();
}

/* The emulator and power of a game or a console: two rows of choices. */
static void lo_choose(u32 colour) {
    u32 ink = lo_ink_on(colour);
    const char *note = choices_note();
    lo_fill(0, LO_TOP, LO_W, LO_FOOT - LO_TOP, colour);
    for (u32 row = 0U; row < current_count(); row++) {
        int top = LO_TOP + 16 + (int)row * 140, lit = row == selection, fixed = !row && !choices.emulators;
        u32 back = lit ? ink : lo_mix(colour, LO_DARK, 40U);
        u32 tone = lit ? colour : ink;
        const char *value = row ? choices_power_text() : choices_core_text();
        lo_round(20, top, LO_W - 40, 124, 18, back);
        (void)lo_line(LO_ROW, 44, top + 18, menu_word[row ? WORD_POWER : WORD_EMULATOR], 600, tone);
        (void)lo_line(LO_TITLE, 90, top + 64, value, 540, fixed ? lo_mix(back, tone, 176U) : tone);
        if (!fixed) {
            (void)lo_word(LO_TITLE, 44, top + 64, "<", tone);
            (void)lo_word(LO_TITLE, LO_W - 66, top + 64, ">", tone);
        }
    }
    if (note) (void)lo_line(LO_SMALL, 24, LO_TOP + 304, note, LO_W - 48, ink);
}

/* Typing: what was typed, the best match and the keys. */
static void lo_typing(u32 colour) {
    u32 ink = lo_ink_on(colour);
    char text[SEARCH_MAX + 2U];
    u32 length = 0U;
    const char *name = search_count ? item_name(item_on_row(0U)) : 0;
    lo_fill(0, LO_TOP, LO_W, LO_FOOT - LO_TOP, colour);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)lo_line(LO_TITLE, 24, LO_TOP + 10, text, LO_W - 48, ink);
    (void)lo_line(LO_ROW, 24, LO_TOP + 62,
                  name ? name : menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT],
                  LO_W - 48, ink);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = key == search_key;
        int x = 10 + (int)search_key_column(key) * 70, y = LO_TOP + 112 + (int)search_key_row(key) * 58;
        int width = wide ? 140 : 70;
        u32 back = lit ? ink : lo_mix(colour, LO_DARK, 48U);
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        const char *word = wide ? menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE] : letter;
        lo_round(x + 3, y, width - 6, 52, 10, back);
        (void)lo_word(LO_ROW, x + (width - lo_width(LO_ROW, word, (u32)string_length(word))) / 2,
                      y + 15, word, lit ? colour : LO_WHITE);
    }
}

/* ---- composing and copying ---- */

/* What makes a screen another screen: the place, its colour and its shape. */
static u64 lo_scene_now(u32 colour) {
    u32 kind = view == VIEW_CHOICES ? 1U : view == VIEW_SEARCH && selection == SEARCH_KEYS ? 2U
               : lo_detail_shown() ? 3U : lo_split() ? 4U : 5U;
    return lo_hash(lo_hash(lo_hash(1U, view_code()), colour), kind) | 1U;
}

static void lo_forget(void) {
    lo_head_key = lo_panel_key = lo_foot_key = lo_scene = 0U;
    for (u32 i = 0U; i < LO_ROWS; i++) lo_row_key[i] = 0U;
}

static void lo_copy(int x, int y, int w, int h) {
    int x1 = (x + w + 1) & ~1;
    x &= ~1;
    for (int row = y; row < y + h; row++) {
        const u64 *from = (const u64 *)(lo_canvas + row * LO_W + x);
        volatile u64 *to = (volatile u64 *)(fb + (u64)row * RG34XX_FB_STRIDE + (u64)x * 4U);
        for (int i = 0; i < (x1 - x) / 2; i++) to[i] = from[i];
    }
    BIRD_PROFILE_RECTANGLE(x, y, x1 - x, h);
}

/* Composes the screen. `copy`: send the parts that changed to the panel. */
static void lo_compose(u32 colour, int copy) {
    u64 head = lo_head_key, panel = lo_panel_key, foot = lo_foot_key, row[LO_ROWS];
    int special = view == VIEW_CHOICES || (view == VIEW_SEARCH && selection == SEARCH_KEYS);
    int width = lo_split() ? LO_SPLIT : LO_W;
    for (u32 i = 0U; i < LO_ROWS; i++) row[i] = lo_row_key[i];
    lo_header(colour);
    lo_footer(colour);
    if (special) {
        /* These change in too many places to follow: composed whole. */
        u64 key = lo_hash(lo_hash(lo_hash(colour + 1U, selection), search_key), search_count);
        key = lo_hash(key, search_length);
        if (view == VIEW_CHOICES) {
            key = lo_hash_text(lo_hash_text(key, choices_core_text()), choices_power_text());
            key = lo_hash_text(key, choices_note());
        } else if (search_length) {
            key = lo_hash(key, (u8)search_query[search_length - 1U]);
        }
        if (key != lo_panel_key) {
            lo_panel_key = key;
            if (view == VIEW_CHOICES) lo_choose(colour);
            else lo_typing(colour);
            if (copy) lo_copy(0, LO_TOP, LO_W, LO_FOOT - LO_TOP);
        }
    } else if (lo_detail_shown()) {
        lo_details(colour);
        if (copy && lo_panel_key != panel) lo_copy(0, LO_TOP, LO_W, LO_FOOT - LO_TOP);
    } else {
        /* The strips between the list's parts, once for each scene. */
        lo_list(colour);
        lo_panel(colour);
        for (u32 i = 0U; copy && i < LO_ROWS; i++)
            if (lo_row_key[i] != row[i]) lo_copy(0, LO_TOP + (int)i * LO_PITCH, width, LO_PITCH);
        if (copy && lo_panel_key != panel && lo_split())
            lo_copy(LO_SPLIT, LO_TOP, LO_W - LO_SPLIT, LO_FOOT - LO_TOP);
    }
    if (copy && lo_head_key != head) lo_copy(0, 0, LO_W, LO_HEAD);
    if (copy && lo_foot_key != foot) lo_copy(0, LO_FOOT, LO_W, LO_H - LO_FOOT);
}

/* Ease out: quick at first. */
static u32 lo_eased(u64 since, u32 lasts) {
    u32 left;
    if (!lasts || since >= lasts) return 256U;
    left = 256U - (u32)since * 256U / lasts;
    return 256U - left * left / 256U;
}

/* Uncovers the new scene up to `to` of 256, with an edge in the ink ahead. */
static void lo_reveal(u32 to) {
    u32 done = lo.wipe_done, colour = lo_colour(), ink = lo_ink_on(colour);
    int across = lo.wipe_way == LO_FROM_RIGHT || lo.wipe_way == LO_FROM_LEFT;
    int size = across ? LO_W : LO_H;
    int from = (int)(done * (u32)size / 256U) & ~1, until = (int)(to * (u32)size / 256U) & ~1;
    int edge = until + 8 <= size ? 8 : size - until;
    if (until > from) {
        if (lo.wipe_way == LO_FROM_RIGHT) lo_copy(size - until, 0, until - from, LO_H);
        else if (lo.wipe_way == LO_FROM_LEFT) lo_copy(from, 0, until - from, LO_H);
        else if (lo.wipe_way == LO_FROM_BOTTOM) lo_copy(0, size - until, LO_W, until - from);
        else lo_copy(0, from, LO_W, until - from);
    }
    if (edge > 0 && to < 256U) {
        int x = 0, y = 0, w = LO_W, h = LO_H;
        if (across) x = lo.wipe_way == LO_FROM_RIGHT ? size - until - edge : until, w = edge;
        else y = lo.wipe_way == LO_FROM_BOTTOM ? size - until - edge : until, h = edge;
        for (int row = y; row < y + h; row++) {
            volatile u32 *out = (volatile u32 *)(fb + (u64)row * RG34XX_FB_STRIDE);
            for (int at = x; at < x + w; at++) out[at] = ink;
        }
    }
    lo.wipe_done = to;
    if (to >= 256U) lo.wipe_way = 0U;
    framebuffer_barrier();
}

/* Keeps the chosen row among those shown, moving the list no more than needed. */
static void lo_window(void) {
    u32 count = current_count(), code = view_code();
    if (code != lo.list_code) lo.list_code = code, lo.first = 0U, lo.selected = ITEM_NONE;
    if (selection < lo.first) lo.first = selection;
    if (selection >= lo.first + LO_ROWS) lo.first = selection - LO_ROWS + 1U;
    if (count <= LO_ROWS) lo.first = 0U;
    else if (lo.first > count - LO_ROWS) lo.first = count - LO_ROWS;
}

static u32 lo_depth(void) {
    u32 depth = lo_detail_shown() ? 8U : 0U, node = view_node();
    if (view == VIEW_GAMES || view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION) depth++;
    if (view == VIEW_CHOICES || view == VIEW_ADD) depth += 4U;
    while (node && menu_parent(node)) node = menu_parent(node), depth++;
    if (view != VIEW_MENU || menu_page) depth++;
    return depth;
}

/* The screen as it stands now. The first step of a movement is drawn here, so a
 * press shows at once. */
static void lo_show(void) {
    u64 now = boot_ms(), scene;
    u32 colour, previous = lo.selected;
    int moving = look_may_animate(), target, scrolled;
    u32 first = lo.first, code = lo.list_code;
    static const char *library;
    /* The card's library has taken over: the same numbers are other games. */
    if (library != catalog.pool) {
        library = catalog.pool;
        lo.art_item = lo.rest_item = ITEM_NONE;
        lo.rest_due = 0U;
        lo_forget();
    }
    lo_window();
    scrolled = lo.first != first || lo.list_code != code;
    colour = lo_colour();
    scene = lo_scene_now(colour);
    target = LO_TOP + (int)(selection - lo.first) * LO_PITCH;
    if (scene != lo_scene) {
        u32 depth = lo_depth();
        int had = lo_scene != 0U;
        u32 way = depth > lo.depth ? LO_FROM_RIGHT : depth < lo.depth ? LO_FROM_LEFT
                  : previous != ITEM_NONE && selection < previous ? LO_FROM_TOP : LO_FROM_BOTTOM;
        lo_forget();
        lo_scene = scene;
        lo.depth = depth;
        lo.pill_y = lo.pill_to = target;
        lo.pill_start = 0U;
        lo_fill(0, LO_HEAD, LO_W, LO_FOOT - LO_HEAD, colour);
        lo_compose(colour, 0);
        lo.wipe_way = way;
        lo.wipe_done = 0U;
        if (had && moving && LO_WIPE_MS != 0U) {
            lo.wipe_start = now - LO_STEP_MS;
            lo_reveal(lo_eased(LO_STEP_MS, LO_WIPE_MS));
            lo.next = now + LO_STEP_MS;
        } else {
            lo_reveal(256U);
        }
    } else {
        if (lo.wipe_way) lo_reveal(256U);
        if (previous != selection) {
            /* One row on, in a list that stands still: the highlight glides. */
            if (moving && LO_PILL_MS != 0U && !scrolled && previous != ITEM_NONE &&
                (previous + 1U == selection || selection + 1U == previous)) {
                lo.pill_from = lo.pill_y;
                lo.pill_start = now - LO_STEP_MS;
                lo.pill_y = lo.pill_from + (target - lo.pill_from) *
                                (int)lo_eased(LO_STEP_MS, LO_PILL_MS) / 256;
                lo.next = now + LO_STEP_MS;
            } else {
                lo.pill_y = target;
                lo.pill_start = 0U;
            }
        } else if (!lo.pill_start) {
            lo.pill_y = target;
        }
        lo.pill_to = target;
        lo_compose(colour, 1);
    }
    lo.selected = selection;
    /* The art follows once the list rests; on a game's page at once. */
    {
        u32 wanted = lo_wanted();
        if (wanted != lo.rest_item) {
            lo.rest_item = wanted;
            lo.rest_due = wanted != ITEM_NONE && wanted != lo.art_item ? now + LO_REST_MS : 0U;
        }
    }
    framebuffer_barrier();
}

static int look_frame(void) {
    if (!look_screen()) return 0;
    lo_show();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before the buttons work: Home on a colour. After, the whole frame follows
 * at once. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    lo_forget();
    if (input_fd >= 0) return 1;
    lo_fill(0, 0, LO_W, LO_H, lo_root_colour(0U));
#ifdef BIRD_GOODBYE
    (void)lo_word(LO_TITLE, 20, 20, LOOK_SAYS("HOME"), LO_WHITE);
#else
    (void)lo_word(LO_TITLE, 20, 20, menu_node[MENU_NODE_HOME].label, LO_WHITE);
#endif
    lo_copy(0, 0, LO_W, LO_H);
    framebuffer_barrier();
    pending_render_invalid = 0U;
    return 1;
}

static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (!lo_game_view()) return 0;
    if (code == BTN_DPAD_RIGHT) {
        if (selection < current_count() && item_on_row(selection) < ITEM_MEDIA && !lo_detail_shown()) {
            lo.detail = 1;
            lo.detail_code = view_code();
            chime(CHIME_SELECT);
            *redraw = 1;
        }
        return 1;
    }
    if (code == BTN_DPAD_LEFT || (code == BTN_SOUTH && lo_detail_shown() &&
                                  pending_replacement != PENDING_REPLACEMENT_CONFIRM)) {
        if (lo_detail_shown()) {
            lo.detail = 0;
            chime(CHIME_BACK);
            *redraw = 1;
        }
        return 1;
    }
    return 0;
}

static void look_input(void) {}

static u64 lo_until(u64 due, u64 now, u64 timeout_ms) {
    u64 wait = due > now ? due - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms();
    if (lo.wipe_way || lo.pill_start) timeout_ms = lo_until(lo.next, now, timeout_ms);
    if (lo.rest_due && lo_art_allowed() && !lo.wipe_way) timeout_ms = lo_until(lo.rest_due, now, timeout_ms);
    return look_hold_timeout(now, timeout_ms);
}

static void look_service(void) {
    u64 now = boot_ms();
    if (look_hold_over(now) && lo.rest_item != ITEM_NONE && lo.rest_item != lo.art_item)
        lo.rest_due = now;
    if ((lo.wipe_way || lo.pill_start) && now >= lo.next) {
        lo.next = now + LO_STEP_MS;
        if (lo.wipe_way) {
            lo_reveal(lo_eased(now - lo.wipe_start, LO_WIPE_MS));
        } else {
            u32 at = lo_eased(now - lo.pill_start, LO_PILL_MS);
            lo.pill_y = lo.pill_from + (lo.pill_to - lo.pill_from) * (int)at / 256;
            if (at >= 256U) lo.pill_start = 0U;
            lo_compose(lo_colour(), 1);
            framebuffer_barrier();
        }
    }
    if (lo.rest_due && now >= lo.rest_due && lo_art_allowed() && !lo.wipe_way) {
        lo.rest_due = 0U;
        if (lo.rest_item != ITEM_NONE && lo.rest_item == lo_wanted()) {
            lo_load(lo.rest_item);
            lo_compose(lo_colour(), 1);
            framebuffer_barrier();
        }
    }
}

/* For counting a whole frame's cost (tools/look/film.c). */
static void lo_redraw(void) {
    u32 colour = lo_colour();
    lo_forget();
    lo_fill(0, 0, LO_W, LO_H, colour);
    lo_compose(colour, 0);
    lo_copy(0, 0, LO_W, LO_H);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* One strong colour for each thing, edge to edge; the chosen one grows and
 * turns white. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 hue[QUICK_ROWS] = {0xd8344aU, 0x0f8f6aU, 0xd97a00U, 0x2f62c9U, 0x7a3fb0U, 0x4f6d7aU};
    int h = 112 + v->count * 50, x0 = 150, x1 = 570, top = (LO_H - h) / 2, bottom = top + h;
    lo_x0 = 0, lo_y0 = 0, lo_x1 = LO_W, lo_y1 = LO_H;
    lo_fill(x0, top, x1 - x0, h, LO_DARK);
    (void)lo_word(LO_TITLE, x0 + 22, top + 14, v->title, LO_WHITE);
    if (v->battery[0])
        (void)lo_word(LO_SMALL, x1 - 22 - lo_width(LO_SMALL, v->battery, (u32)string_length(v->battery)),
                      top + 24, v->battery, LO_WHITE);
    for (int row = 0; row < v->count; row++) {
        int y = top + 66 + row * 50, lit = row == v->at;
        int left = lit ? x0 - 20 : x0, right = lit ? x1 + 20 : x1, end = x1 - 22;
        u32 tone = lit ? hue[row] : LO_WHITE;
        lo_fill(left, y, right - left, 50, lit ? LO_WHITE : hue[row]);
        if (lit) lo_fill(left, y, 14, 50, hue[row]);
        if (row == v->light) {
            (void)lo_word(LO_ROW, end - 12, y + 15, ">", tone), end -= 26;
            end -= lo_width(LO_ROW, v->value, (u32)string_length(v->value));
            (void)lo_word(LO_ROW, end, y + 15, v->value, tone);
            (void)lo_word(LO_ROW, end - 22, y + 15, "<", tone), end -= 36;
        }
        (void)lo_line(LO_ROW, x0 + 30, y + 15, v->label[row], end - x0 - 30, tone);
    }
    int x = x0 + 22, y = bottom - 30;
    x = lo_word(LO_SMALL, x, y, "A ", LO_WHITE) + 4;
    x = lo_word(LO_SMALL, x, y, v->open, 0xb8b8c4U) + 26;
    x = lo_word(LO_SMALL, x, y, "B ", LO_WHITE) + 4;
    (void)lo_word(LO_SMALL, x, y, v->back, 0xb8b8c4U);
    struct quick_rect at = {x0 - 20, top, x1 + 20, bottom};
    quick_swap(lo_canvas, at);
    return at;
}
