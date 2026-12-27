/* SPDX-License-Identifier: GPL-2.0-or-later
 * Jotter: a look for the menu in the manner of a pocket organizer (apps/jotter/
 * README.md). Black ink on pale green, the roots as tabs, a ruled list, small
 * sketched icons and a bird where the page has room. Our own art and code.
 *
 * Nothing moves. A press that only moves the lit row draws the two rows it
 * touched and the hint line; nothing wakes up while nobody presses. */

#include "assets.generated.h"
#include "helpers.h"

#define JW 720
#define JH 480
#define JOT_PAPER 0xc8d3b2U
#define JOT_INK 0x1b2418U
#define JOT_PENCIL 0x6d7a5fU
#define JOT_RULE 0xaab795U
#ifndef JOTTER_MINUTE_CLOCK
#define JOTTER_MINUTE_CLOCK 0 /* 1: the time in the title, one wake a minute */
#endif
/* Art pixels: the screen is 360 by 240 of them, two screen pixels each. */
#ifndef JOTTER_ALWAYS_FULL
#define JOTTER_ALWAYS_FULL 0 /* 1: every press draws the whole page, to compare */
#endif
#define JOT_ROWS 9
#define JOT_ROW_H 20
#define JOT_LIST_Y 37
#define JOT_TEXT_X 26
#define JOT_FOOT_Y 219

static u32 jot_back[JW * JH] __attribute__((aligned(4096)));
static int jot_top, jot_bottom = JH / 2; /* art rows being drawn */
static struct { u32 root, level, view, place, first, count, selection, valid; } jot_at;
static u32 jot_minute = 99U;

/* ---- ink ---- */

static void jot_fill(int x, int y, int w, int h, u32 tone) {
    if (x < 0) w += x, x = 0;
    if (x + w > JW / 2) w = JW / 2 - x;
    if (y < jot_top) h -= jot_top - y, y = jot_top;
    if (y + h > jot_bottom) h = jot_bottom - y;
    if (w <= 0 || h <= 0) return;
    for (int row = y * 2; row < (y + h) * 2; row++) {
        u32 *out = jot_back + (u32)row * JW + (u32)x * 2U;
        for (int i = 0; i < w * 2; i++) out[i] = tone;
    }
}

/* A 1-bit picture, each bit `scale` art pixels wide. */
static void jot_bits(int x, int y, const u8 *bits, int w, int h, int scale, u32 tone) {
    int stride = (w + 7) / 8;
    if (y >= jot_bottom || y + h * scale <= jot_top) return;
    for (int row = 0; row < h; row++)
        for (int column = 0; column < w; column++)
            if (bits[row * stride + column / 8] & (0x80U >> (column & 7)))
                jot_fill(x + column * scale, y + row * scale, scale, scale, tone);
}

static void jot_icon(int x, int y, u32 icon, u32 tone) {
    jot_bits(x, y, jot_icons + icon * 24U, 12, 12, 1, tone);
}

/* A dotted rule, as on squared paper. */
static void jot_dots(int x, int y, int w) {
    for (int at = x; at < x + w; at += 3) jot_fill(at, y, 1, 1, JOT_RULE);
}

static void jot_box(int x, int y, int w, int h, u32 tone) {
    jot_fill(x, y, w, 1, tone), jot_fill(x, y + h - 1, w, 1, tone);
    jot_fill(x, y, 1, h, tone), jot_fill(x + w - 1, y, 1, h, tone);
}

/* ---- letters ---- */

static int jot_width(const char *text) {
    int n = 0;
    if (jot_coded(text)) return (int)string_length(text) * 6;
    text = look_said(text);
    while (*text) (void)jot_utf8(&text), n++;
    return n * JOT_CELL_W;
}

/* Draws from x, the letters' top at y. Returns where it ended; past limit the
 * last letter is two dots. */
static int jot_text(int x, int y, const char *text, u32 tone, int limit) {
    int pen = x, end = x + limit;
    if (jot_coded(text)) { /* other languages: the menu's own letters */
        if (y < jot_top || y + 8 > jot_bottom || limit < 6) return x;
        draw_text_limited(x * 2, y * 2 + 6, text, 2, tone, (u32)(limit / 6));
        return x + jot_width(text) < end ? x + jot_width(text) : end;
    }
    text = look_said(text);
    while (*text) {
        const char *next = text;
        u32 code = jot_utf8(&next);
        u32 index = code >= 32U && code < 127U ? code - 32U
                    : code >= 160U && code < 256U ? code - 160U + 95U
                    : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
        if (pen + JOT_CELL_W > end) break;
        if (*next && pen + 2 * JOT_CELL_W > end) {
            jot_fill(pen + 1, y + 9, 2, 2, tone), jot_fill(pen + 4, y + 9, 2, 2, tone);
            return pen + JOT_CELL_W;
        }
        jot_bits(pen, y, jot_letters + index * JOT_CELL_H, JOT_CELL_W, JOT_CELL_H, 1, tone);
        pen += JOT_CELL_W;
        text = next;
    }
    return pen;
}

static void jot_right(int right, int y, const char *text, u32 tone) {
    int width = jot_width(text);
    (void)jot_text(right - width, y, text, tone, width);
}

/* ---- the parts of a page ---- */

/* A row's name as a title is written. */
static const char *jot_item_name(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return jot_title(name, out, size);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return jot_system(name, out, size);
    return jot_name(name, out, size);
}

static u32 jot_key_icon(const char *key) {
    static const struct { const char *start; u8 icon; } table[] = {
        {"menu-play-search", JI_SEARCH}, {"menu-play", JI_PLAY}, {"menu-listen", JI_LISTEN},
        {"menu-read", JI_READ}, {"menu-watch", JI_WATCH}, {"menu-create", JI_CREATE},
        {"menu-tools", JI_TOOLS}, {"menu-recent", JI_RECENT}, {"menu-manage", JI_MANAGE},
        {"menu-quit", JI_QUIT}, {"menu-favorites", JI_STAR}, {"menu-collections", JI_FOLDER},
    };
    for (u32 i = 0U; key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(key, table[i].start)) return table[i].icon;
    return JI_APP;
}

static u32 jot_node_icon(u32 node) {
    const struct menu_node *at = &menu_node[node];
    return at->app && !at->key ? JI_APP : jot_key_icon(at->key);
}

/* A row's own sketch: under a root the rows share its sign, so they get none
 * of it and take the plain folder or app. */
static u32 jot_item_icon(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return JI_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? JI_SONG
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? JI_PAGE : JI_WATCH;
    }
    if (item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[index];
        if (node->kind == MENU_KIND_PAGE || node->kind == MENU_KIND_LIST) return JI_FOLDER;
        if (node->key && string_starts_with(node->key, "menu-quit")) return JI_QUIT;
        return node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO ? JI_MANAGE : JI_APP;
    }
    return item < ITEM_CATEGORY ? JI_GAME : JI_FOLDER;
}

/* The marks are drawn in the panel's own pixels; this screen is drawn doubled. */
static void jot_mark_fill(int x, int y, int w, int h, u32 colour) { jot_fill(x / 2, y / 2, (w + 1) / 2, (h + 1) / 2, colour); }

static void jot_title_bar(u32 root, u32 level) {
    char text[64], title[64];
    struct jot_date now = jot_now();
    u32 length = 0U;
    int right = 354;
    jot_fill(0, 0, JW / 2, 17, JOT_INK);
    const char *name = jot_title(menu_node[root].label, title, sizeof(title));
    int end = jot_text(6, 2, name, JOT_PAPER, 110);
    if (level) {
        u32 node = view == VIEW_MENU ? menu_page : view_node();
        const char *under = 0;
        char words[64];
        if (view == VIEW_GAMES && active_system != ports_system(&catalog))
            under = jot_system(catalog_system_name(active_system), words, sizeof(words));
        else if (node != root)
            under = jot_title(menu_node[node].label, words, sizeof(words));
        if (under) {
            end = jot_text(end + 3, 2, "/", JOT_PENCIL, 7);
            (void)jot_text(end + 3, 2, under, JOT_PAPER, 224 - end);
        }
    }
    if (battery_percent >= 0 && battery_percent <= 100 && bar_battery()) {
        if (bar_battery_icon()) {
            int x = right - 17;
            jot_box(x, 5, 15, 8, JOT_PAPER);
            jot_fill(x + 15, 7, 2, 4, JOT_PAPER);
            jot_fill(x + 2, 7, battery_percent * 11 / 100, 4, JOT_PAPER);
            if (charging_state == 1) (void)jot_text(x - 9, 2, "+", JOT_PAPER, 7);
            right = x - (charging_state == 1 ? 12 : 4);
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            jot_right(right, 2, text, JOT_PAPER);
            right -= jot_width(text) + 4;
        }
        right -= 6;
    }
    right = draw_bar_marks(jot_mark_fill, right * 2, 8, JOT_PAPER) / 2;
    if (menu_marks & (MARK_SHOWN)) right -= 4;
    length = append_number(text, 0U, now.month);
    text[length++] = '/';
    length = append_number(text, length, now.day);
    if (JOTTER_MINUTE_CLOCK) {
        u32 hour = jot_clock.twelve ? (now.hour % 12U ? now.hour % 12U : 12U) : now.hour;
        text[length++] = ' ';
        length = append_number(text, length, hour);
        text[length++] = ':';
        if (now.minute < 10U) text[length++] = '0';
        length = append_number(text, length, now.minute);
        jot_minute = now.minute;
    }
    text[length] = 0;
    if (bar_clock()) jot_right(right, 2, text, JOT_PAPER);
}

/* The roots as tabs along the top of the page. The open one has its name. */
static void jot_tabs(u32 root) {
    u8 row[MENU_ROWS_MAX];
    u32 muted, count = jot_categories(row, &muted), lit = 0U, first = 0U, last;
    char title[32];
    int x = 4, open_width;
    while (lit + 1U < count && row[lit] != root) lit++;
    const char *name = jot_title(menu_node[root].label, title, sizeof(title));
    open_width = 26 + jot_width(name);
    if (open_width > 130) open_width = 130;
    /* What does not fit scrolls: the open tab stays on screen. */
    last = count;
    while (last - first > 1U && (int)(last - first - 1U) * 24 + open_width > 344) {
        if (lit - first > last - 1U - lit) first++;
        else last--;
    }
    jot_fill(0, 34, JW / 2, 1, JOT_INK);
    if (first) (void)jot_text(-1, 19, "<", JOT_INK, 7);
    if (last < count) (void)jot_text(353, 19, ">", JOT_INK, 7);
    for (u32 i = first; i < last; i++) {
        int width = i == lit ? open_width : 22;
        if (i == lit) {
            jot_box(x, 19, width, 16, JOT_INK);
            jot_fill(x + 1, 34, width - 2, 1, JOT_PAPER); /* joined to the page */
            jot_icon(x + 5, 21, jot_node_icon(row[i]), JOT_INK);
            (void)jot_text(x + 21, 20, name, JOT_INK, width - 24);
        } else {
            jot_box(x, 21, width, 14, JOT_PENCIL);
            jot_icon(x + 5, 22, jot_node_icon(row[i]), muted >> i & 1U ? JOT_RULE : JOT_PENCIL);
        }
        x += width + 2;
    }
}

/* What is known of the game, in two short lines under its picture's place. */
static int jot_told_high(void) {
    struct look_lines told;
    return view != VIEW_ADD && look_lines(&told, in_small) ? told.what[0] ? 32 : 17 : 0;
}

static void jot_told(void) {
    struct look_lines told;
    if (view == VIEW_ADD || !look_lines(&told, in_small)) return;
    const char *word[2] = {told.who, told.what};
    int y = JOT_FOOT_Y - jot_told_high() - 1;
    for (int i = 0; i < 2 && word[i][0]; i++, y += 15) {
        int wide = jot_width(word[i]);
        if (wide > 170) wide = 170;
        jot_fill(342 - wide - 4, y, wide + 8, 15, JOT_PAPER);
        (void)jot_text(342 - wide, y + 2, word[i], i ? JOT_PENCIL : JOT_INK, wide);
    }
}

/* Where the list and a game's picture go. */
static int jot_picture_place(int *x, int *y, int *w, int *h) {
    if (!view_takes_pictures() || !picture_width || picture_item != selected_game()) return 0;
    *w = (int)(picture_width + 1U) / 2;
    *h = (int)(picture_height + 1U) / 2;
    *x = 342 - *w;
    *y = JOT_FOOT_Y - 8 - *h - jot_told_high();
    return 1;
}

/* The box art in four shades of ink. */
static void jot_picture(int x, int y, int w, int h) {
    static const u32 shade[4] = {JOT_INK, JOT_PENCIL, JOT_RULE, JOT_PAPER};
    if (y - 3 >= jot_bottom || y + h + 3 <= jot_top) return;
    jot_fill(x - 3, y - 3, w + 6, h + 6, JOT_PAPER);
    jot_box(x - 3, y - 3, w + 6, h + 6, JOT_INK);
    art_draw(jot_back + (u32)y * 2U * JW + (u32)x * 2U, JW, picture_blocks, picture_width,
             picture_height);
    for (u32 row = (u32)y * 2U; row < (u32)y * 2U + picture_height; row++)
        for (u32 column = (u32)x * 2U; column < (u32)x * 2U + picture_width; column++) {
            u32 p = jot_back[row * JW + column];
            u32 light = ((p >> 16 & 255U) * 2U + (p >> 8 & 255U) * 5U + (p & 255U)) >> 3;
            /* A 2 by 2 pattern between the shades. */
            u32 step = (row & 1U) * 2U + ((column ^ row) & 1U);
            u32 level = (light * 3U + step * 64U + 32U) >> 8;
            jot_back[row * JW + column] = shade[level > 3U ? 3U : level];
        }
}

static u32 jot_first_row(void) {
    u32 count = current_count();
    if (count <= JOT_ROWS || selection < JOT_ROWS / 2) return 0U;
    u32 first = selection - JOT_ROWS / 2;
    return first + JOT_ROWS > count ? count - JOT_ROWS : first;
}

static void jot_list(u32 root) {
    u32 count = current_count(), first = jot_first_row();
    int px = 0, py = 0, pw = 0, ph = 0;
    int picture = jot_picture_place(&px, &py, &pw, &ph);
    if (!count) {
        if (view != VIEW_MENU)
            (void)jot_text(JOT_TEXT_X, JOT_LIST_Y + 4, menu_word[WORD_LOADING], JOT_PENCIL, 300);
        return;
    }
    for (u32 n = 0U; n < JOT_ROWS && first + n < count; n++) {
        u32 i = first + n, item;
        int y = JOT_LIST_Y + (int)n * JOT_ROW_H, lit = i == selection, right = 344;
        char title[96], system[48], words[64];
        const char *name, *value;
        u32 tone = lit ? JOT_PAPER : JOT_INK;
        if (lit) look_chosen(2 * y, 2 * (y + JOT_ROW_H));
        if (y >= jot_bottom || y + JOT_ROW_H <= jot_top) continue;
        item = item_on_row(i);
        name = item_name(item);
        if (!name) continue;
        if (view == VIEW_MENU && row_is_muted(i)) tone = lit ? JOT_RULE : JOT_PENCIL;
        value = jot_row_value(item, &name);
        name = jot_item_name(item, name, title, sizeof(title));
        if (picture && y + JOT_ROW_H > py - 4) right = px - 8;
        jot_fill(2, y, right + 4, JOT_ROW_H - 1, lit ? JOT_INK : JOT_PAPER);
        jot_dots(4, y + JOT_ROW_H - 1, right);
        jot_icon(8, y + 3, jot_item_icon(item), tone);
        if (value) {
            const char *shown = jot_title(value, words, sizeof(words));
            int width = jot_width(shown);
            if (width > 130) width = 130;
            if (lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
                jot_right(right, y + 3, ">", tone);
                (void)jot_text(right - 14 - width, y + 3, shown, tone, width);
                jot_right(right - 20 - width, y + 3, "<", tone);
                right -= width + 32;
            } else {
                (void)jot_text(right - width, y + 3, shown, tone, width);
                right -= width + 8;
            }
        } else if (view != VIEW_FAVORITES && is_item_favorite(item)) {
            right -= 14;
            jot_icon(right + 2, y + 3, JI_STAR, tone);
        }
        if (item < ITEM_MEDIA && view != VIEW_GAMES) {
            const char *of = jot_system(catalog_system_name(catalog_entry_system(item)),
                                        system, sizeof(system));
            int width = jot_width(of);
            if (width > 140) width = 140;
            (void)jot_text(right - width, y + 3, of, lit ? JOT_RULE : JOT_PENCIL, width);
            right -= width + 8;
        }
        (void)jot_text(JOT_TEXT_X, y + 3, name, tone, right - JOT_TEXT_X);
    }
    /* The scroll bar: two arrows and where this page is. */
    if (count > JOT_ROWS) {
        int top = JOT_LIST_Y, height = JOT_ROWS * JOT_ROW_H - 3;
        int thumb = (int)((u32)(height - 20) * JOT_ROWS / count), at;
        if (thumb < 6) thumb = 6;
        at = top + 10 + (int)((u32)(height - 20 - thumb) * first / (count - JOT_ROWS));
        jot_fill(353, top + 10, 1, height - 20, JOT_PENCIL);
        jot_fill(351, at, 5, thumb, JOT_INK);
        for (int i = 0; i < 4; i++) {
            jot_fill(353 - i, top + 2 + i, 2 * i + 1, 1, first ? JOT_INK : JOT_RULE);
            jot_fill(353 - i, top + height - 3 - i, 2 * i + 1, 1,
                     first + JOT_ROWS < count ? JOT_INK : JOT_RULE);
        }
    }
    jot_told();
    if (picture) jot_picture(px, py, pw, ph);
    else if (count <= 5U && !jot_told_high()) /* room for a bird */
        jot_bits(274, JOT_FOOT_Y - 56, jot_birds + root % JOT_BIRDS * 384U, 64, 48, 1,
                 JOT_PENCIL);
}

static int jot_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = jot_note(word, title, sizeof(title));
    int width = jot_width(name);
    x -= width;
    (void)jot_text(x, JOT_FOOT_Y + 4, name, JOT_INK, width);
    x -= 17;
    jot_fill(x + 1, JOT_FOOT_Y + 3, 11, 15, bird_key_fill(button, JOT_INK));
    jot_fill(x, JOT_FOOT_Y + 4, 13, 13, bird_key_fill(button, JOT_INK));
    (void)jot_text(x + 3, JOT_FOOT_Y + 4, bird_key_mark(button), bird_key_ink(button, JOT_PAPER), 7);
    bird_key_over(button, x + 6, JOT_FOOT_Y + 10, 13, bird_key_ink(button, JOT_PAPER), jot_fill);
    return x - 10;
}

/* What the buttons do, and what is queued. */
static void jot_footer(u32 level) {
    const char *action = selected_action();
    int x = 354;
    jot_fill(0, JOT_FOOT_Y - 1, JW / 2, JH / 2 - JOT_FOOT_Y + 1, JOT_PAPER);
    jot_fill(0, JOT_FOOT_Y, JW / 2, 1, JOT_INK);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = jot_hint(x, "B", menu_word[WORD_KEEP]);
        (void)jot_hint(x, "A", menu_word[WORD_REPLACE]);
    } else {
        if (random_scope() != RANDOM_NONE) x = jot_hint(x, "X", menu_word[WORD_RANDOM]);
        if (selected_can_be_favorite())
            x = jot_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (action) x = jot_hint(x, "A", action);
        if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH || level)
            x = jot_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                           selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE && x > 60) {
        int end = jot_text(6, JOT_FOOT_Y + 4, ">", JOT_INK, 7);
        (void)jot_text(end + 4, JOT_FOOT_Y + 4, pending_launch_name(&pending_launch), JOT_INK,
                       x - end - 4);
    }
}

/* ---- the other pages ---- */

static void jot_sheet_head(u32 item, const char *head) {
    char title[96];
    const char *name = item_name(item);
    jot_fill(0, 17, JW / 2, 1, JOT_INK);
    jot_icon(8, 24, jot_item_icon(item), JOT_INK);
    if (name)
        (void)jot_text(JOT_TEXT_X, 24, jot_item_name(item, name, title, sizeof(title)), JOT_INK, 320);
    (void)jot_text(JOT_TEXT_X, 42, head, JOT_PENCIL, 200);
    jot_fill(4, 58, 352, 1, JOT_INK);
}

static void jot_add(void) {
    u32 count = add_rows(), first = selection > 6U ? selection - 6U : 0U;
    jot_sheet_head(add_item, "Add to");
    for (u32 i = first; i < count && i < first + 7U; i++) {
        char label[96];
        u32 item = item_on_row(i), tone = i == selection ? JOT_PAPER : JOT_INK;
        const char *name = item_name(item);
        int y = 62 + (int)(i - first) * JOT_ROW_H;
        if (i == selection) jot_fill(2, y, 352, JOT_ROW_H - 1, JOT_INK);
        jot_dots(4, y + JOT_ROW_H - 1, 350);
        jot_box(8, y + 4, 11, 11, tone);
        if (add_row_is_member(i)) /* a tick */
            for (int k = 0; k < 7; k++)
                jot_fill(10 + k, y + (k < 3 ? 9 + k : 13 - k), 1, 2, tone);
        if (name)
            (void)jot_text(JOT_TEXT_X, y + 3,
                           jot_item_name(item, name, label, sizeof(label)), tone, 320);
    }
}

static void jot_choices(void) {
    jot_sheet_head(choices.item, "");
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = jot_title(row ? choices_power_text() : choices_core_text(),
                                      words, sizeof(words));
        int y = 76 + (int)row * 48, fixed = !row && !choices.emulators;
        u32 tone = row == selection ? JOT_PAPER : fixed ? JOT_PENCIL : JOT_INK;
        (void)jot_text(12, y - 14,
                       jot_note(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                       JOT_PENCIL, 200);
        if (row == selection) jot_fill(2, y, 352, JOT_ROW_H - 1, JOT_INK);
        jot_dots(4, y + JOT_ROW_H - 1, 350);
        (void)jot_text(JOT_TEXT_X, y + 3, value, tone, 300);
        if (!fixed) {
            (void)jot_text(10, y + 3, "<", tone, 7);
            jot_right(350, y + 3, ">", tone);
        }
    }
    const char *note = choices_note();
    if (note) {
        char words[96];
        (void)jot_text(12, 180, jot_note(note, words, sizeof(words)), JOT_INK, 340);
    }
}

static void jot_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    jot_fill(0, 17, JW / 2, 1, JOT_INK);
    jot_icon(8, 24, JI_SEARCH, JOT_INK);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    if (length) {
        int end = jot_text(JOT_TEXT_X, 24, text, JOT_INK, 260);
        jot_fill(end + 1, 24, 1, 12, JOT_INK);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        jot_right(350, 24, text, JOT_PENCIL);
    } else {
        char hint[48];
        (void)jot_text(JOT_TEXT_X, 24, jot_note(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint)),
                       JOT_PENCIL, 300);
    }
    jot_fill(JOT_TEXT_X, 38, 324, 1, JOT_INK);
    if (length && !search_count) {
        char words[48];
        (void)jot_text(JOT_TEXT_X, 46, jot_note(menu_word[WORD_NO_MATCH], words, sizeof(words)),
                       JOT_PENCIL, 300);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        u32 row = first + i, item = item_on_row(row);
        u32 tone = row == selection ? JOT_PAPER : JOT_INK;
        const char *name = item_name(item);
        int y = 42 + (int)i * 18;
        if (row == selection) jot_fill(2, y, 356, 17, JOT_INK);
        jot_dots(4, y + 17, 352);
        jot_icon(8, y + 2, JI_GAME, tone);
        if (name)
            (void)jot_text(JOT_TEXT_X, y + 2,
                           jot_item_name(item, name, title, sizeof(title)), tone, 324);
    }
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 40 + (int)search_key_column(key) * 28;
        int y = 134 + (int)search_key_row(key) * 21;
        int width = wide ? 56 : 28;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : jot_note(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                       word, sizeof(word));
        if (lit) jot_fill(x + 1, y, width - 2, 19, JOT_INK);
        else jot_box(x + 1, y, width - 2, 19, JOT_RULE);
        (void)jot_text(x + (width - jot_width(label)) / 2, y + 3, label,
                       lit ? JOT_PAPER : JOT_INK, width);
    }
}

/* ---- the frame ---- */

static void jot_compose(int top, int bottom) {
    u32 root, level;
    jot_top = top, jot_bottom = bottom;
    jot_where(&root, &level);
    for (int y = top * 2; y < bottom * 2; y++)
        for (u32 x = 0U; x < JW; x++) jot_back[(u32)y * JW + x] = JOT_PAPER;
    volatile u8 *display = fb;
    fb = (volatile u8 *)jot_back; /* the menu's own letters, for other languages */
    jot_title_bar(root, view == VIEW_ADD || view == VIEW_CHOICES ? 0U : level);
    if (view == VIEW_SEARCH) jot_search();
    else if (view == VIEW_CHOICES) jot_choices();
    else if (view == VIEW_ADD) jot_add();
    else {
        jot_tabs(root);
        if (view != VIEW_MENU || menu_page) jot_list(root);
        else
            jot_bits(116, 92, jot_birds, 64, 48, 2, JOT_PENCIL);
    }
    jot_footer(level);
    fb = display;
    {
        const u64 *from = (const u64 *)(jot_back + (u32)top * 2U * JW);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)top * 2U * RG34XX_FB_STRIDE);
        BIRD_PROFILE_RECTANGLE(0, top * 2, JW, (bottom - top) * 2);
        for (u32 n = (u32)(bottom - top) * 2U * JW / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
    jot_top = 0, jot_bottom = JH / 2;
}

/* After anything changed. Only the lit row moved on the same page: draw the two
 * rows and the hints. 0: not the handheld's framebuffer. */
static int look_frame(void) {
    u32 root, level, place, first, count;
    if (!look_screen()) return 0;
    jot_settle();
    jot_read_clock();
    jot_where(&root, &level);
    place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    first = jot_first_row();
    count = current_count();
    if (!JOTTER_ALWAYS_FULL && jot_at.valid && jot_at.root == root && jot_at.level == level && jot_at.view == view &&
        jot_at.place == place && jot_at.first == first && jot_at.count == count &&
        jot_at.selection != selection && view != VIEW_SEARCH && view != VIEW_ADD &&
        view != VIEW_CHOICES && !(view == VIEW_MENU && !menu_page) && !view_takes_pictures() &&
        jot_at.selection >= first && jot_at.selection < first + JOT_ROWS) {
        u32 old = jot_at.selection;
        int y = JOT_LIST_Y + (int)(old - first) * JOT_ROW_H;
        jot_compose(y, y + JOT_ROW_H);
        y = JOT_LIST_Y + (int)(selection - first) * JOT_ROW_H;
        jot_compose(y, y + JOT_ROW_H);
        jot_compose(JOT_FOOT_Y - 1, JH / 2);
    } else {
        jot_compose(0, JH / 2);
    }
    jot_at.root = root, jot_at.level = level, jot_at.view = view, jot_at.place = place;
    jot_at.first = first, jot_at.count = count, jot_at.selection = selection, jot_at.valid = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: a clean page. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    for (u32 i = 0U; i < JW * JH; i++) jot_back[i] = JOT_PAPER;
    for (u32 i = 0U; i < JW * JH; i += 2U)
        *(volatile u64 *)(fb + i * 4U) = *(const u64 *)(jot_back + i);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    if (JOTTER_MINUTE_CLOCK && jot_at.valid && !menu_dim_level && !saver) {
        struct timespec now = {0, 0};
        (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
        u64 wait = (u64)(60 - (long)now.sec % 60) * 1000U;
        if (wait < timeout_ms) return wait;
    }
    return timeout_ms;
}

static void look_service(void) {
    if (!JOTTER_MINUTE_CLOCK || !jot_at.valid || menu_dim_level || saver) return;
    if (jot_now().minute != jot_minute) jot_compose(0, 17);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A page of the organizer laid on top, in its own big pixels: ringed at the
 * left, a ruled line a row, the chosen one inked. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    char text[48];
    int h = 56 + v->count * 24, x0 = 66, x1 = 294, top = (JH / 2 - h) / 2, bottom = top + h;
    volatile u8 *display = fb;
    jot_top = 0, jot_bottom = JH / 2;
    fb = (volatile u8 *)jot_back; /* the menu's own letters, for other languages */
    jot_fill(x0, top, x1 - x0, h, JOT_INK);
    jot_fill(x0 + 2, top + 2, x1 - x0 - 4, h - 4, JOT_PAPER);
    for (int y = top + 10; y < bottom - 8; y += 14) { /* the rings */
        jot_fill(x0 + 8, y, 4, 4, JOT_INK);
        jot_fill(x0 - 5, y + 1, 15, 2, JOT_PENCIL);
    }
    jot_fill(x0 + 18, top + 2, 1, h - 4, JOT_RULE);
    (void)jot_text(x0 + 26, top + 8, v->title, JOT_INK, 130);
    if (v->battery[0]) jot_right(x1 - 10, top + 8, v->battery, JOT_PENCIL);
    jot_fill(x0 + 22, top + 24, x1 - x0 - 30, 2, JOT_INK);
    for (int row = 0; row < v->count; row++) {
        int y = top + 29 + row * 24, lit = row == v->at;
        u32 tone = lit ? JOT_PAPER : JOT_INK;
        if (lit) jot_fill(x0 + 22, y + 1, x1 - x0 - 30, 21, JOT_INK);
        else jot_dots(x0 + 24, y + 22, x1 - x0 - 36);
        (void)jot_text(x0 + 30, y + 6, jot_note(v->label[row], text, sizeof(text)), tone, 140);
        if (row == v->light) {
            jot_right(x1 - 20, y + 6, v->value, tone);
            (void)jot_text(x1 - 26 - jot_width(v->value) - 8, y + 6, "<", tone, 8);
            (void)jot_text(x1 - 18, y + 6, ">", tone, 8);
        }
    }
    int x = x0 + 26, y = bottom - 18;
    x = jot_text(x, y, "A ", JOT_INK, 16);
    x = jot_text(x, y, jot_note(v->open, text, sizeof(text)), JOT_PENCIL, 80) + 12;
    x = jot_text(x, y, "B ", JOT_INK, 16);
    (void)jot_text(x, y, jot_note(v->back, text, sizeof(text)), JOT_PENCIL, 80);
    fb = display;
    struct quick_rect at = {(x0 - 5) * 2, top * 2, x1 * 2, bottom * 2};
    quick_swap(jot_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(jot_back);
    jot_top = 0, jot_bottom = JH / 2;
    (void)jot_text(JW / 4 - jot_width(goodbye_word) / 2, JH / 4, goodbye_word, JOT_INK, JW / 2);
    goodbye_give(jot_back);
}
#endif
