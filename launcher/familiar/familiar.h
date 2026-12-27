/* SPDX-License-Identifier: GPL-2.0-or-later
 * Familiar: a look for the menu laid out like the handheld's maker's own system,
 * for someone who comes from it (apps/familiar/README.md): the row of four
 * pictures on the main page, the cards of the systems, the long rows of a list
 * with the box art at the right, and the three hints at the bottom. Pictures,
 * colours and code are our own; nothing of theirs is in here.
 *
 * A press that only moves the lit row of a list draws the two rows it touched
 * and the two bars. */

#include "assets.generated.h"
/* Words, time, a setting's value and where the menu stands, as Jotter has them.
 * Its helpers.h also holds Jotter's own buttons, which are renamed out of the way. */
#define look_press jot_press_unused
#include "../jotter/helpers.h"
#undef look_press

static void move_selection(int direction, u32 steps);

#define FW 720
#define FH 480
#define FAM_TOP_H 34
#define FAM_FOOT_Y 440
#define FAM_LIST_Y 40
#define FAM_ROW_H 40
#define FAM_ROWS 10
#define FAM_PER 4       /* roots in sight on the main page, cards in a row */
#define FAM_CARDS 8
#define FAM_SLOT 170    /* one root's share of the row */
#define FAM_ROW_X 20
#define FAM_ART_Y 158
#define FAM_WHITE 0xf2f1edU
#define FAM_SOFT 0xa8a6aeU
#define FAM_FAINT 0x66646cU
#define FAM_LINE 0x45434aU
#define FAM_LIT 0x4a8fe8U    /* the bar under the chosen picture */
#define FAM_CHOSEN 0xc67c38U /* the chosen card and row */
#define FAM_CARD 0x57534cU
#ifndef FAMILIAR_MINUTE_CLOCK
#define FAMILIAR_MINUTE_CLOCK 1 /* 0: the time changes only with a press */
#endif
#ifndef FAMILIAR_SLIDE_MS
#define FAMILIAR_SLIDE_MS 0U /* more: the bar under the pictures slides there */
#endif
#ifndef FAMILIAR_ALWAYS_FULL
#define FAMILIAR_ALWAYS_FULL 0 /* 1: every press draws the whole page, to compare */
#endif

static u32 fam_back[FW * FH] __attribute__((aligned(4096)));
static int fam_top, fam_bottom = FH; /* rows being drawn */
static struct { u32 root, level, view, place, first, count, selection, valid; } fam_at;
static u32 fam_minute = 99U;
static u32 fam_first_root; /* the leftmost root in sight */
static int fam_bar_x = -1, fam_bar_from, fam_bar_to;
static u64 fam_bar_start;

/* ---- paint ---- */

static u32 fam_mix(u32 under, u32 over, u32 share) { /* share of 256 */
    u32 rb = (under & 0xff00ffU) * (256U - share) + (over & 0xff00ffU) * share;
    u32 g = (under & 0x00ff00U) * (256U - share) + (over & 0x00ff00U) * share;
    return (rb >> 8 & 0xff00ffU) | (g >> 8 & 0x00ff00U);
}

static void fam_fill(int x, int y, int w, int h, u32 tone) {
    if (x < 0) w += x, x = 0;
    if (x + w > FW) w = FW - x;
    if (y < fam_top) h -= fam_top - y, y = fam_top;
    if (y + h > fam_bottom) h = fam_bottom - y;
    if (w <= 0 || h <= 0) return;
    for (int row = y; row < y + h; row++)
        for (int i = x; i < x + w; i++) fam_back[row * FW + i] = tone;
}

static void fam_blend(int x, int y, u32 tone, u32 alpha) { /* alpha of 255 */
    if (x < 0 || x >= FW || y < fam_top || y >= fam_bottom || !alpha) return;
    u32 *at = fam_back + y * FW + x;
    *at = alpha >= 255U ? tone : fam_mix(*at, tone, alpha + (alpha >> 7));
}

/* A box with its corners rounded off. */
static void fam_round(int x, int y, int w, int h, int r, u32 tone) {
    for (int row = 0; row < h; row++) {
        int edge = row < r ? r - row : row >= h - r ? row - (h - r - 1) : 0, in = 0;
        /* in: how far this line starts inside the box. */
        while (edge && (r - in) * (r - in) + edge * edge > r * r + r) in++;
        fam_fill(x + in, y + row, w - 2 * in, 1, tone);
    }
}

/* A picture from the generator; share of 255 fades it. */
static void fam_picture_art(int x, int y, const u8 *art, int w, int h, u32 share) {
    int first = x < 0 ? -x : 0, last = x + w > FW ? FW - x : w;
    int top = y < fam_top ? fam_top - y : 0, bottom = y + h > fam_bottom ? fam_bottom - y : h;
    if (first >= last || top >= bottom || !share) return;
    /* Fade palette entries once, rather than the same colour per pixel. */
    u32 faded[sizeof(fam_palette) / sizeof(*fam_palette)];
    const u32 *palette = fam_palette;
    if (share != 255U) {
        for (u32 i = 0; i < sizeof(fam_palette) / sizeof(*fam_palette); i++) {
            u32 color = fam_palette[i], alpha = (color >> 24) * share / 255U;
            faded[i] = (color & 0xffffffU) | (alpha << 24);
        }
        palette = faded;
    }
    for (int row = top; row < bottom; row++) {
        const u8 *line = art + row * w;
        u32 *out = fam_back + (y + row) * FW + (x + first);
        for (int column = first; column < last; column++) {
            u32 color = palette[line[column]], alpha = color >> 24;
            if (alpha) out[column - first] = alpha == 255U ? color & 0xffffffU
                : fam_mix(out[column - first], color & 0xffffffU, alpha + (alpha >> 7));
        }
    }
}

static void fam_mark(int x, int y, u32 mark, u32 tone) {
    const u8 *bits = fam_marks + mark * FAM_MARK * FAM_MARK;
    for (int row = 0; row < FAM_MARK; row++)
        for (int column = 0; column < FAM_MARK; column++)
            fam_blend(x + column, y + row, tone, bits[row * FAM_MARK + column]);
}

/* ---- letters ---- */

struct fam_font {
    const struct fam_glyph *glyphs;
    const u8 *bits;
    int middle, old_scale;
};

static const struct fam_font fam_font_big = {fam_big_glyphs, fam_big_bits, FAM_BIG_MIDDLE, 3};
static const struct fam_font fam_font_mid = {fam_mid_glyphs, fam_mid_bits, FAM_MID_MIDDLE, 2};
static const struct fam_font fam_font_small = {fam_small_glyphs, fam_small_bits, FAM_SMALL_MIDDLE, 2};

static const struct fam_glyph *fam_next(const struct fam_font *font, const char **text) {
    u32 code = jot_utf8(text);
    u32 index = code >= 32U && code < 127U ? code - 32U
                : code >= 160U && code < 256U ? code - 160U + 95U
                : code == 0x2019U ? (u32)('\'' - 32) : (u32)('?' - 32);
    return &font->glyphs[index];
}

static int fam_width(const struct fam_font *font, const char *text) {
    int width = 0;
    if (jot_coded(text)) return (int)string_length(text) * 6 * font->old_scale;
    while (*text) width += fam_next(font, &text)->advance;
    return width;
}

/* Draws from x, the middle of the letters at y. Returns where it ended; cuts
 * with three dots what would pass limit. */
static int fam_text(const struct fam_font *font, int x, int y, const char *text,
                    u32 tone, int limit) {
    int top = y - font->middle, end = x + limit, pen = x, cut;
    if (limit <= 0 || y + 20 <= fam_top || y - 20 >= fam_bottom) return x;
    if (jot_coded(text)) { /* other languages: the menu's own letters */
        u32 fits = (u32)(limit / (6 * font->old_scale));
        if (y - 4 * font->old_scale < fam_top || y + 4 * font->old_scale >= fam_bottom) return x;
        draw_text_limited(x, y - 7 * font->old_scale / 2, text, font->old_scale, tone, fits);
        return x + fam_width(font, text) < end ? x + fam_width(font, text) : end;
    }
    cut = fam_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct fam_glyph *g = fam_next(font, &text);
        if (pen + g->advance > end) break;
        for (int row = 0; row < g->height; row++)
            for (int column = 0; column < g->width; column++)
                fam_blend(pen + g->left + column, top + g->top + row, tone,
                          font->bits[g->at + (u32)(row * g->width + column)]);
        pen += g->advance;
    }
    if (cut) pen = fam_text(font, pen, y, "...", tone, 3 * font->glyphs['.' - 32].advance);
    return pen;
}

static void fam_centred(const struct fam_font *font, int x, int y, const char *text,
                        u32 tone, int limit) {
    int width = fam_width(font, text);
    if (width > limit) width = limit;
    (void)fam_text(font, x - width / 2, y, text, tone, limit);
}

static void fam_right(const struct fam_font *font, int right, int y, const char *text, u32 tone) {
    int width = fam_width(font, text);
    (void)fam_text(font, right - width, y, text, tone, width);
}

/* ---- what a row is ---- */

static const char *fam_item_name(u32 item, const char *name, char *out, u32 size) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) return jot_title(name, out, size);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) return jot_system(name, out, size);
    return jot_name(name, out, size);
}

static u32 fam_root_art(u32 node) {
    static const struct { const char *key; u8 art; } table[] = {
        {"menu-play", FA_PLAY}, {"menu-listen", FA_LISTEN}, {"menu-read", FA_READ},
        {"menu-watch", FA_WATCH}, {"menu-create", FA_CREATE}, {"menu-tools", FA_TOOLS},
        {"menu-recent", FA_RECENT}, {"menu-manage", FA_MANAGE}, {"menu-quit", FA_QUIT},
        {"menu-favorites", FA_FAVORITE},
    };
    const struct menu_node *at = &menu_node[node];
    for (u32 i = 0U; at->key && i < sizeof(table) / sizeof(table[0]); i++)
        if (string_starts_with(at->key, table[i].key)) return table[i].art;
    return at->kind == MENU_KIND_PAGE || at->kind == MENU_KIND_LIST ? FA_FOLDER : FA_GAMES;
}

static u32 fam_item_mark(u32 item) {
    u32 index = item & ITEM_INDEX;
    if (item < ITEM_MEDIA) return FM_GAME;
    if (item < ITEM_NODE) {
        u32 section = catalog_media_category_section(catalog_media_entry_category(index));
        return section == CATALOG_MEDIA_SECTION_LISTEN ? FM_SONG
               : section == CATALOG_MEDIA_SECTION_LISTEN + 1U ? FM_PAGE : FM_FILM;
    }
    if (item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[index];
        if (node->kind == MENU_KIND_PAGE || node->kind == MENU_KIND_LIST) return FM_FOLDER;
        return node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO ? FM_GEAR : FM_APP;
    }
    return item < ITEM_CATEGORY ? FM_GAME : FM_FOLDER;
}

/* A system's card: its picture and the short name the maker's system writes. */
static u32 fam_system(const char *name, const char **short_name) {
    static const struct { const char *name, *brief; u8 art; } table[] = {
        {"GAME BOY ADVANCE", "GBA", FC_GBA}, {"GAME BOY COLOR", "GBC", FC_GBC},
        {"SUPER GAME BOY", "SGB", FC_GB}, {"GAME BOY", "GB", FC_GB},
        {"SUPER NINTENDO", "SFC", FC_SFC}, {"SNES", "SFC", FC_SFC},
        {"NINTENDO 64", "N64", FC_N64}, {"NINTENDO DS", "NDS", FC_GBA},
        {"NINTENDO", "FC", FC_FC}, {"NES", "FC", FC_FC}, {"FAMICOM", "FC", FC_FC},
        {"GAME GEAR", "GG", FC_GG}, {"MASTER SYSTEM", "SMS", FC_SMS},
        {"SEGA CD", "MD-CD", FC_DISC}, {"MEGA CD", "MD-CD", FC_DISC},
        {"MEGA DRIVE", "MD", FC_MD}, {"GENESIS", "MD", FC_MD}, {"32X", "32X", FC_MD},
        {"PLAYSTATION PORTABLE", "PSP", FC_GG}, {"PSP", "PSP", FC_GG},
        {"PLAYSTATION", "PS", FC_PS}, {"DREAMCAST", "DC", FC_DISC}, {"SATURN", "SATURN", FC_DISC},
        {"ARCADE", "ARCADE", FC_ARCADE}, {"MAME", "MAME", FC_ARCADE},
        {"FBNEO", "FBNEO", FC_ARCADE}, {"CPS", "CPS", FC_ARCADE},
        {"NEO GEO POCKET", "NGP", FC_GG}, {"NEO GEO CD", "NEOCD", FC_DISC},
        {"NEO GEO", "NEOGEO", FC_ARCADE}, {"NEOGEO", "NEOGEO", FC_ARCADE},
        {"ATOMISWAVE", "AW", FC_ARCADE}, {"PORTS", "PORTS", FC_PORTS}, {"LYNX", "LYNX", FC_GG},
        {"COMMODORE", "C64", FC_COMPUTER}, {"AMIGA", "AMIGA", FC_COMPUTER},
        {"DOS", "DOS", FC_COMPUTER}, {"MSX", "MSX", FC_COMPUTER},
        {"AMSTRAD", "CPC", FC_COMPUTER}, {"SPECTRUM", "ZXS", FC_COMPUTER},
        {"ATARI ST", "ST", FC_COMPUTER}, {"X68000", "X68000", FC_COMPUTER},
        {"ZX81", "ZX81", FC_COMPUTER}, {"SCUMMVM", "SCUMMVM", FC_COMPUTER},
    };
    for (u32 i = 0U; i < sizeof(table) / sizeof(table[0]); i++) {
        const char *at = name;
        for (; *at; at++)
            if (string_starts_with(at, table[i].name)) break;
        if (*at) {
            *short_name = table[i].brief;
            return table[i].art;
        }
    }
    *short_name = name;
    return FC_CARTRIDGE;
}

/* ---- the two bars ---- */

BAR_PUT(familiar_mark_put, fam_blend(x, y, colour, share))

static void fam_battery(int right, int y) {
    char text[8];
    u32 length;
    int x = right;
    if (battery_percent >= 0 && battery_percent <= 100) {
        if (bar_battery_icon()) {
            x -= 30;
            fam_fill(x, y - 8, 26, 2, FAM_WHITE), fam_fill(x, y + 6, 26, 2, FAM_WHITE);
            fam_fill(x, y - 8, 2, 16, FAM_WHITE), fam_fill(x + 24, y - 8, 2, 16, FAM_WHITE);
            fam_fill(x + 26, y - 4, 3, 8, FAM_WHITE);
            fam_fill(x + 4, y - 4, battery_percent * 18 / 100, 8,
                     charging_state == 1 ? 0x5cc878U : FAM_WHITE);
            x -= 8;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            fam_right(&fam_font_small, x, y, text, FAM_WHITE);
            x -= fam_width(&fam_font_small, text) + 8;
        }
    }
    (void)draw_bar_smooth(familiar_mark_put, x - 2, y - 9, FAM_WHITE, BAR_REGULAR);
}

/* The title at the left, the time in the middle, the battery at the right. */
static void fam_top_bar(const char *title) {
    char text[8];
    if (title) (void)fam_text(&fam_font_small, 14, 17, title, FAM_WHITE, 290);
    /* Not before the Clock app's zone is read: the time would be UTC. */
    if (jot_clock.known && bar_clock()) {
        struct jot_date now = jot_now();
        u32 hour = jot_clock.twelve ? (now.hour % 12U ? now.hour % 12U : 12U) : now.hour;
        u32 length = 0U;
        if (hour < 10U && !jot_clock.twelve) text[length++] = '0';
        length = append_number(text, length, hour);
        text[length++] = ':';
        if (now.minute < 10U) text[length++] = '0';
        length = append_number(text, length, now.minute);
        text[length] = 0;
        fam_centred(&fam_font_small, FW / 2, 17, text, FAM_WHITE, 80);
        fam_minute = now.minute;
    }
    fam_battery(FW - 12, 17);
    fam_fill(0, FAM_TOP_H, FW, 1, FAM_LINE);
}

/* A button's letter in a ring and what it does, from the left. */
static int fam_hint(int x, const char *button, const char *word) {
    char title[48];
    const char *name = jot_note(word, title, sizeof(title));
    /* The opaque ring is exactly 100 <= x*x + y*y <= 152.
     * Its two spans in each row do not depend on the button layout. */
    static const u8 inner[13] = {10, 10, 10, 10, 10, 9, 8, 8, 6, 5, 0, 0, 0};
    static const u8 outer[13] = {12, 12, 12, 11, 11, 11, 10, 10, 9, 8, 7, 5, 2};
    const u32 tone = bird_key_fill(button, FAM_WHITE);
    for (int row = -12; row <= 12; row++) {
        int n = row < 0 ? -row : row, lo = inner[n], hi = outer[n];
        if (!lo) fam_fill(x + 12 - hi, 460 + row, 2 * hi + 1, 1, tone);
        else {
            fam_fill(x + 12 - hi, 460 + row, hi - lo + 1, 1, tone);
            fam_fill(x + 12 + lo, 460 + row, hi - lo + 1, 1, tone);
        }
    }
    fam_centred(&fam_font_small, x + 12, 460, bird_key_mark(button), FAM_WHITE, 24);
    bird_key_over(button, x + 12, 460, 24, FAM_WHITE, fam_fill);
    return fam_text(&fam_font_small, x + 31, 460, name, FAM_WHITE, 160) + 22;
}

static void fam_bottom_bar(int home) {
    const char *action = selected_action();
    int x = 14;
    fam_fill(0, FAM_FOOT_Y, FW, 1, FAM_LINE);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = fam_hint(x, "A", menu_word[WORD_REPLACE]);
        (void)fam_hint(x, "B", menu_word[WORD_KEEP]);
        return;
    }
    if (action) x = fam_hint(x, "A", action);
    /* The maker's system shows Return on its main page too, where it does
     * nothing. Here it is shown where B goes somewhere. */
    if (!home)
        x = fam_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                       selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    if (selected_can_be_favorite())
        x = fam_hint(x, "Y", menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
    if (random_scope() != RANDOM_NONE) x = fam_hint(x, "X", menu_word[WORD_RANDOM]);
    if (pending_launch.kind != PENDING_LAUNCH_NONE && x < 560) {
        int end = fam_text(&fam_font_small, x, 460, ">", FAM_LIT, 14);
        (void)fam_text(&fam_font_small, end + 8, 460, pending_launch_name(&pending_launch), FAM_LIT,
                       FW - end - 20);
    }
}

/* ---- the main page ---- */

static u32 fam_window(void) {
    u32 count = current_count(), first = fam_first_root;
    if (selection < first) first = selection;
    if (selection >= first + FAM_PER) first = selection - FAM_PER + 1U;
    if (first + FAM_PER > count) first = count > FAM_PER ? count - FAM_PER : 0U;
    return first;
}

static int fam_slot_x(u32 n) { return FAM_ROW_X + (int)n * FAM_SLOT; }

static void fam_home(void) {
    u32 count = current_count(), first;
    char title[48];
    first = fam_first_root = fam_window();
    for (u32 n = 0U; n < FAM_PER && first + n < count; n++) {
        u32 row = first + n, node = menu_row[row]; /* a root or a tile, on Home */
        int x = fam_slot_x(n);
        u32 lit = row == selection;
        fam_picture_art(x + (FAM_SLOT - FAM_BIG_W) / 2, FAM_ART_Y - (lit ? 8 : 0),
                        fam_big + fam_root_art(node) * FAM_BIG_W * FAM_BIG_H, FAM_BIG_W,
                        FAM_BIG_H, row_is_muted(row) ? 90U : 255U);
        if (lit) {
            const char *name = item_name(item_on_row(row));
            if (name)
                fam_centred(&fam_font_big, FW / 2, 76, jot_title(name, title, sizeof(title)),
                            FAM_WHITE, 600);
        }
    }
    if (fam_bar_x < 0 || !(FAMILIAR_SLIDE_MS > 0U)) fam_bar_x = fam_slot_x(selection - first);
    fam_round(fam_bar_x + 20, 328, FAM_SLOT - 40, 8, 4, FAM_LIT);
    /* Our addition: which of the roots these four are. */
    if (count > FAM_PER)
        for (u32 i = 0U; i < count; i++) {
            int x = FW / 2 - (int)count * 8 + (int)i * 16;
            fam_round(x, 390, 8, 8, 4,
                      i == selection ? FAM_WHITE : i >= first && i < first + FAM_PER ? FAM_SOFT
                                                                                    : FAM_LINE);
        }
}

/* ---- the systems, as cards ---- */

static void fam_cards(void) {
    u32 count = current_count(), first = selection / FAM_CARDS * FAM_CARDS;
    char text[24];
    for (u32 n = 0U; n < FAM_CARDS && first + n < count; n++) {
        u32 row = first + n, item = item_on_row(row);
        int x = 24 + (int)(n % FAM_PER) * 172, y = 50 + (int)(n / FAM_PER) * 188;
        const char *name = item_name(item), *brief = "";
        u32 art = name ? fam_system(name, &brief) : FC_CARTRIDGE;
        fam_round(x, y, 156, 172, 10, row == selection ? FAM_CHOSEN : FAM_CARD);
        fam_picture_art(x + 22, y + 34, fam_card + art * FAM_CARD_W * FAM_CARD_H, FAM_CARD_W,
                        FAM_CARD_H, 255U);
        fam_centred(&fam_font_mid, x + 78, y + 144, brief, FAM_WHITE, 144);
    }
    if (count > FAM_CARDS) {
        u32 length = append_number(text, 0U, selection / FAM_CARDS + 1U);
        text[length++] = '/';
        length = append_number(text, length, (count + FAM_CARDS - 1U) / FAM_CARDS);
        text[length] = 0;
        fam_right(&fam_font_small, FW - 16, 425, text, FAM_WHITE);
    }
}

/* ---- a list ---- */

static u32 fam_first_row(void) { return selection / FAM_ROWS * FAM_ROWS; }

static int fam_picture_place(int *x, int *y) {
    if (!view_takes_pictures() || !picture_width || picture_item != selected_game()) return 0;
    *x = FW - 24 - (int)picture_width;
    *y = 232 - (int)picture_height / 2;
    return 1;
}

static void fam_list(void) {
    u32 count = current_count(), first = fam_first_row();
    int px = 0, py = 0, picture = fam_picture_place(&px, &py);
    int width = count > FAM_ROWS ? 696 : 708;
    if (!count) {
        if (view != VIEW_MENU)
            (void)fam_text(&fam_font_mid, 24, FAM_LIST_Y + 20, menu_word[WORD_LOADING], FAM_SOFT, 300);
        return;
    }
    struct look_lines told;
    if (!look_lines(&told, in_small)) told.who[0] = told.what[0] = 0;
    if (picture && px - 16 < width) width = px - 16;
    else if (told.who[0] && width > 440) width = 440;
    for (u32 n = 0U; n < FAM_ROWS && first + n < count; n++) {
        u32 i = first + n, item;
        int y = FAM_LIST_Y + (int)n * FAM_ROW_H, mid = y + 20, lit = i == selection;
        int right = 6 + width - 12;
        char title[96], words[64], system[48];
        const char *name, *value;
        u32 tone = lit ? FAM_WHITE : 0xd6d4ceU;
        if (lit) look_chosen(y, y + FAM_ROW_H);
        if (y >= fam_bottom || y + FAM_ROW_H <= fam_top) continue;
        item = item_on_row(i);
        name = item_name(item);
        if (!name) continue;
        if (row_is_muted(i)) tone = FAM_FAINT;
        value = jot_row_value(item, &name);
        name = fam_item_name(item, name, title, sizeof(title));
        if (lit) fam_round(6, y + 1, width, FAM_ROW_H - 2, 6, FAM_CHOSEN);
        fam_mark(18, mid - 12, fam_item_mark(item),
                 lit ? FAM_WHITE : item >= ITEM_SYSTEM || fam_item_mark(item) == FM_FOLDER
                                       ? 0xf0c43cU : FAM_SOFT);
        if (value) {
            const char *shown = jot_title(value, words, sizeof(words));
            int w = fam_width(&fam_font_mid, shown);
            if (w > 260) w = 260;
            if (lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING) {
                fam_right(&fam_font_mid, right, mid, ">", tone);
                (void)fam_text(&fam_font_mid, right - 26 - w, mid, shown, tone, w);
                fam_right(&fam_font_mid, right - 38 - w, mid, "<", tone);
                right -= w + 62;
            } else {
                (void)fam_text(&fam_font_mid, right - w, mid, shown, lit ? FAM_WHITE : FAM_SOFT, w);
                right -= w + 14;
            }
        } else if (view != VIEW_FAVORITES && is_item_favorite(item)) {
            right -= 28;
            fam_mark(right + 4, mid - 12, FM_HEART, lit ? FAM_WHITE : 0xe86a96U);
        }
        if (item < ITEM_MEDIA && view != VIEW_GAMES) {
            const char *of = jot_system(catalog_system_name(catalog_entry_system(item)), system,
                                        sizeof(system));
            int w = fam_width(&fam_font_small, of);
            if (w > 190) w = 190;
            (void)fam_text(&fam_font_small, right - w, mid, of, lit ? FAM_WHITE : FAM_FAINT, w);
            right -= w + 14;
        }
        (void)fam_text(&fam_font_mid, 52, mid, name, tone, right - 52);
    }
    if (count > FAM_ROWS) { /* the bar at the right edge */
        int height = FAM_ROWS * FAM_ROW_H - 4;
        int thumb = (int)((u32)height * FAM_ROWS / count), at;
        u32 pages = (count - 1U) / FAM_ROWS;
        if (thumb < 16) thumb = 16;
        at = FAM_LIST_Y + 2 + (int)((u32)(height - thumb) * (selection / FAM_ROWS) / pages);
        fam_fill(709, FAM_LIST_Y + 2, 5, height, 0x2a2930U);
        fam_fill(709, at, 5, thumb, FAM_CHOSEN);
    }
    if (picture) {
        fam_fill(px - 4, py - 4, (int)picture_width + 8, (int)picture_height + 8, 0x08080aU);
        /* art_draw writes whole pictures: draw it when the frame covers it. */
        if (py < fam_bottom && py + (int)picture_height > fam_top)
            art_draw(fam_back + py * FW + px, FW, picture_blocks, picture_width, picture_height);
    }
    /* What is known of the game, under its picture or in its place. */
    if (told.who[0]) {
        int cx = picture ? px + (int)picture_width / 2 : 576;
        int y = picture ? py + (int)picture_height + 26 : 222;
        const char *lines[2] = {told.who, told.what};
        for (int i = 0; i < 2; i++) {
            int w = fam_width(&fam_font_small, lines[i]);
            if (w > 244) w = 244;
            (void)fam_text(&fam_font_small, cx - w / 2, y + i * 24, lines[i],
                           i ? FAM_SOFT : FAM_WHITE, w);
        }
    }
}

/* ---- the sheets over a page: search, a game's choices, "Add to" ---- */

static void fam_sheet(int x, int y, int w, int h) {
    fam_round(x - 2, y - 2, w + 4, h + 4, 14, FAM_LINE);
    fam_round(x, y, w, h, 12, 0x232228U);
}

static void fam_sheet_title(u32 item, int y) {
    char title[96];
    const char *name = item_name(item);
    if (name)
        fam_centred(&fam_font_mid, FW / 2, y, fam_item_name(item, name, title, sizeof(title)),
                    FAM_WHITE, 520);
}

static void fam_add(void) {
    u32 count = add_rows(), first = selection > 6U ? selection - 6U : 0U;
    fam_sheet(90, 56, 540, 370);
    fam_sheet_title(add_item, 82);
    for (u32 i = first; i < count && i < first + 7U; i++) {
        char label[96];
        u32 item = item_on_row(i);
        const char *name = item_name(item);
        int y = 108 + (int)(i - first) * 44, mid = y + 20;
        if (i == selection) fam_round(102, y + 1, 516, 40, 6, FAM_CHOSEN);
        fam_round(118, mid - 10, 20, 20, 4, FAM_SOFT);
        fam_round(120, mid - 8, 16, 16, 3, add_row_is_member(i) ? FAM_LIT : 0x232228U);
        if (name)
            (void)fam_text(&fam_font_mid, 154, mid, fam_item_name(item, name, label, sizeof(label)),
                           FAM_WHITE, 450);
    }
}

static void fam_choices(void) {
    const char *note;
    fam_sheet(90, 70, 540, 340);
    fam_sheet_title(choices.item, 100);
    for (u32 row = 0U; row < current_count(); row++) {
        char words[64], head[32];
        const char *value = jot_title(row ? choices_power_text() : choices_core_text(),
                                      words, sizeof(words));
        int y = 160 + (int)row * 84, fixed = !row && !choices.emulators;
        (void)fam_text(&fam_font_small, 120, y - 24,
                       jot_note(menu_word[row ? WORD_POWER : WORD_EMULATOR], head, sizeof(head)),
                       FAM_SOFT, 300);
        fam_round(102, y - 4, 516, 40, 6, row == selection ? FAM_CHOSEN : 0x302f36U);
        fam_centred(&fam_font_mid, FW / 2, y + 16, value, fixed ? FAM_SOFT : FAM_WHITE, 420);
        if (!fixed) {
            (void)fam_text(&fam_font_mid, 120, y + 16, "<", FAM_WHITE, 20);
            fam_right(&fam_font_mid, 600, y + 16, ">", FAM_WHITE);
        }
    }
    note = choices_note();
    if (note) {
        char words[96];
        fam_centred(&fam_font_small, FW / 2, 370, jot_note(note, words, sizeof(words)), FAM_SOFT, 500);
    }
}

static void fam_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length] = 0;
    fam_round(24, 46, 672, 40, 8, 0xf2f1edU);
    if (length) {
        int end = fam_text(&fam_font_mid, 40, 66, text, 0x222126U, 500);
        fam_fill(end + 2, 54, 2, 24, 0x222126U);
        u32 digits = append_number(text, 0U, search_count);
        text[digits] = 0;
        fam_right(&fam_font_mid, 680, 66, text, FAM_FAINT);
    } else {
        char hint[48];
        (void)fam_text(&fam_font_mid, 40, 66, jot_note(menu_word[WORD_SEARCH_HINT], hint, sizeof(hint)),
                       FAM_FAINT, 600);
    }
    if (length && !search_count) {
        char words[48];
        (void)fam_text(&fam_font_mid, 40, 110, jot_note(menu_word[WORD_NO_MATCH], words, sizeof(words)),
                       FAM_SOFT, 300);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++) {
        char title[96];
        u32 row = first + i, item = item_on_row(row);
        const char *name = item_name(item);
        int y = 92 + (int)i * 36;
        if (row == selection) fam_round(24, y + 1, 672, 34, 6, FAM_CHOSEN);
        fam_mark(36, y + 6, FM_GAME, FAM_WHITE);
        if (name)
            (void)fam_text(&fam_font_mid, 70, y + 18, fam_item_name(item, name, title, sizeof(title)),
                           FAM_WHITE, 610);
    }
    fam_sheet(78, 240, 564, 192);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS;
        int x = 86 + (int)search_key_column(key) * 55;
        int y = 248 + (int)search_key_row(key) * 36;
        int width = wide ? 108 : 53;
        int lit = selection == SEARCH_KEYS && key == search_key;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        char word[32];
        const char *label = !wide ? letter
                            : jot_note(menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                                       word, sizeof(word));
        fam_round(x, y, width, 32, 5, lit ? FAM_CHOSEN : 0x3a3940U);
        fam_centred(&fam_font_mid, x + width / 2, y + 16, label, FAM_WHITE, width - 4);
    }
}

/* ---- the frame ---- */

static void fam_compose(int top, int bottom) {
    u32 root, level;
    char title[64];
    const char *head = 0;
    fam_top = top, fam_bottom = bottom;
    jot_where(&root, &level);
    /* A dark page, a little lighter towards the bottom. */
    for (int y = top; y < bottom; y++) {
        u32 shade = 14U + (u32)y * 14U / FH;
        u32 tone = shade << 16 | shade << 8 | (shade + 4U);
        for (int x = 0; x < FW; x++) fam_back[y * FW + x] = tone;
    }
    volatile u8 *display = fb;
    fb = (volatile u8 *)fam_back; /* the menu's own letters, for other languages */
    int home = view == VIEW_MENU && !menu_page;
    if (!home) {
        u32 node = view == VIEW_MENU ? menu_page : view_node();
        if (view == VIEW_GAMES && active_system != ports_system(&catalog))
            head = jot_system(catalog_system_name(active_system), title, sizeof(title));
        else if (view == VIEW_SYSTEMS && item_name(item_on_row(selection)))
            head = jot_system(item_name(item_on_row(selection)), title, sizeof(title));
        else
            head = jot_title(menu_node[node].label, title, sizeof(title));
        if (view == VIEW_ADD) head = jot_note(menu_word[WORD_ADD_TO], title, sizeof(title));
        if (view == VIEW_MEDIA_ENTRIES && item_name(ITEM_CATEGORY | active_media_category))
            head = jot_name(item_name(ITEM_CATEGORY | active_media_category), title, sizeof(title));
    }
    fam_top_bar(head);
    if (view == VIEW_SEARCH) fam_search();
    else if (view == VIEW_CHOICES) fam_choices();
    else if (view == VIEW_ADD) fam_add();
    else if (home) fam_home();
    else if (view == VIEW_SYSTEMS) fam_cards();
    else fam_list();
    fam_bottom_bar(home);
    fb = display;
    {
        const u64 *from = (const u64 *)(fam_back + (u32)top * FW);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)top * RG34XX_FB_STRIDE);
        BIRD_PROFILE_RECTANGLE(0, top, FW, bottom - top);
        for (u32 n = (u32)(bottom - top) * FW / 2U; n; n -= 4U, from += 4, to += 4) {
            xrgb_quad a = ((const xrgb_quad *)from)[0], b = ((const xrgb_quad *)from)[1];
            ((volatile xrgb_quad *)to)[0] = a;
            ((volatile xrgb_quad *)to)[1] = b;
        }
    }
    framebuffer_barrier();
    fam_top = 0, fam_bottom = FH;
}

static u64 fam_ms(void) {
    struct timespec now = {0, 0};
    (void)syscall6(113, 1 /* CLOCK_MONOTONIC */, (long)&now, 0, 0, 0, 0);
    return (u64)now.sec * 1000U + (u64)now.nsec / 1000000U;
}

/* After anything changed. Only the lit row moved on the same page of a list:
 * draw the two rows and the bars. 0: not the handheld's framebuffer. */
static int look_frame(void) {
    u32 root, level, place, first, count;
    int home;
    if (!look_screen()) return 0;
    jot_read_clock();
    jot_where(&root, &level);
    home = view == VIEW_MENU && !menu_page;
    place = view == VIEW_MENU ? menu_page : view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : media_section;
    first = fam_first_row();
    count = current_count();
    if (home && FAMILIAR_SLIDE_MS > 0U && fam_at.valid && fam_at.view == VIEW_MENU && !fam_at.place) {
        /* The pictures are drawn in their new place at once; only the bar travels. */
        fam_bar_from = fam_bar_x;
        fam_bar_to = fam_slot_x(selection - fam_window());
        fam_bar_start = fam_ms();
    } else {
        fam_bar_x = -1, fam_bar_start = 0U;
    }
    if (!FAMILIAR_ALWAYS_FULL && fam_at.valid && fam_at.root == root && fam_at.level == level &&
        fam_at.view == view && fam_at.place == place && fam_at.first == first &&
        fam_at.count == count && fam_at.selection != selection && !home &&
        view != VIEW_SEARCH && view != VIEW_ADD && view != VIEW_CHOICES && view != VIEW_SYSTEMS &&
        !view_takes_pictures() && fam_at.selection / FAM_ROWS * FAM_ROWS == first) {
        int y = FAM_LIST_Y + (int)(fam_at.selection - first) * FAM_ROW_H;
        fam_compose(y, y + FAM_ROW_H);
        y = FAM_LIST_Y + (int)(selection - first) * FAM_ROW_H;
        fam_compose(y, y + FAM_ROW_H);
        if (count > FAM_ROWS) fam_compose(FAM_LIST_Y, FAM_LIST_Y + 2); /* the edge bar */
        fam_compose(FAM_FOOT_Y, FH);
    } else {
        fam_compose(0, FH);
    }
    fam_at.root = root, fam_at.level = level, fam_at.view = view, fam_at.place = place;
    fam_at.first = first, fam_at.count = count, fam_at.selection = selection, fam_at.valid = 1;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: a dark page. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    const u64 pair = ((u64)0x0e0e12U << 32) | 0x0e0e12U;
    const xrgb_quad dark = ((xrgb_quad)pair << 64) | pair;
    xrgb_quad *back = (xrgb_quad *)fam_back;
    volatile xrgb_quad *to = (volatile xrgb_quad *)fb;
    /* The same dark page in both buffers; no need to read it back. */
    for (u32 i = 0U; i < FW * FH / 4U; i += 2U) {
        back[i] = dark; back[i + 1U] = dark;
        to[i] = dark; to[i + 1U] = dark;
    }
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* On the systems page Up and Down go a row of cards. */
static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (view != VIEW_SYSTEMS || code_state) return 0;
    if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) return 0;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) dismiss_pending_replacement();
    if (current_count() > FAM_PER) move_selection(code == BTN_DPAD_UP ? -1 : 1, FAM_PER);
    return 1;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    if (FAMILIAR_SLIDE_MS > 0U && fam_bar_start) return timeout_ms < 16U ? timeout_ms : 16U;
    if (FAMILIAR_MINUTE_CLOCK && fam_at.valid && jot_clock.known && !menu_dim_level && !saver) {
        struct timespec now = {0, 0};
        (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
        u64 wait = (u64)(60 - (long)now.sec % 60) * 1000U;
        if (wait < timeout_ms) return wait;
    }
    return timeout_ms;
}

static void look_service(void) {
    if (!fam_at.valid || menu_dim_level || saver) return;
    if (FAMILIAR_SLIDE_MS > 0U && fam_bar_start) {
        u64 spent = fam_ms() - fam_bar_start;
        u32 share = spent >= FAMILIAR_SLIDE_MS ? 256U
                    : (u32)spent * 256U / (FAMILIAR_SLIDE_MS ? FAMILIAR_SLIDE_MS : 1U);
        u32 left = 256U - share;
        /* Fast away from the old place, slow into the new one. */
        share = 256U - left * left / 256U;
        fam_bar_x = fam_bar_from + (fam_bar_to - fam_bar_from) * (int)share / 256;
        if (spent >= FAMILIAR_SLIDE_MS) fam_bar_start = 0U;
        fam_compose(324, 340);
    }
    if (FAMILIAR_MINUTE_CLOCK && jot_clock.known && jot_now().minute != fam_minute)
        fam_compose(0, FAM_TOP_H);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* The handheld's own style: a dark sheet, plain rows, the chosen one in its
 * orange with the blue bar under it. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    char text[64];
    int h = 108 + v->count * FAM_ROW_H, x0 = 150, x1 = 570, top = (FH - h) / 2, bottom = top + h;
    fam_top = 0, fam_bottom = FH;
    fam_round(x0 - 2, top - 2, x1 - x0 + 4, h + 4, 12, FAM_LINE);
    fam_round(x0, top, x1 - x0, h, 10, 0x1d1c20U);
    (void)fam_text(&fam_font_big, x0 + 22, top + 28,
                   jot_title(v->title, text, sizeof(text)), FAM_WHITE, 240);
    if (v->battery[0]) fam_right(&fam_font_small, x1 - 22, top + 28, v->battery, FAM_SOFT);
    fam_fill(x0 + 16, top + 54, x1 - x0 - 32, 1, FAM_LINE);
    for (int row = 0; row < v->count; row++) {
        int y = top + 62 + row * FAM_ROW_H, mid = y + FAM_ROW_H / 2, lit = row == v->at, end = x1 - 30;
        u32 tone = lit ? FAM_WHITE : FAM_SOFT;
        if (lit) {
            fam_round(x0 + 12, y + 1, x1 - x0 - 24, FAM_ROW_H - 4, 8, FAM_CHOSEN);
            fam_fill(x0 + 30, y + FAM_ROW_H - 3, 90, 3, FAM_LIT);
        }
        if (row == v->light) {
            fam_right(&fam_font_mid, end, mid, ">", tone), end -= 20;
            fam_right(&fam_font_mid, end, mid, v->value, tone), end -= fam_width(&fam_font_mid, v->value) + 8;
            fam_right(&fam_font_mid, end, mid, "<", tone), end -= 24;
        }
        (void)fam_text(&fam_font_mid, x0 + 30, mid,
                       jot_title(v->label[row], text, sizeof(text)), tone, end - x0 - 30);
    }
    int x = x0 + 24, y = bottom - 20;
    x = fam_text(&fam_font_small, x, y, "A  ", FAM_LIT, 40);
    x = fam_text(&fam_font_small, x, y, jot_note(v->open, text, sizeof(text)), FAM_SOFT, 130) + 24;
    x = fam_text(&fam_font_small, x, y, "B  ", FAM_LIT, 40);
    (void)fam_text(&fam_font_small, x, y, jot_note(v->back, text, sizeof(text)), FAM_SOFT, 130);
    struct quick_rect at = {x0 - 2, top - 2, x1 + 2, bottom + 2};
    quick_swap(fam_back, at);
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_take(fam_back);
    fam_centred(&fam_font_big, 360, 250, goodbye_title(), 0xffffffU, 600);
    goodbye_give(fam_back);
}
#endif
