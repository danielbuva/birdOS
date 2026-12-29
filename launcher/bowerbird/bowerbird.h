/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Bowerbird: the menu as an early-1990s desktop (apps/bowerbird/README.md). A
 * teal ground with the nine roots as icons, and every page below them a
 * platinum window that opens from its icon in stepped outlines. The idea is
 * Linux Retroism's (github.com/diinki/linux-retroism, MIT); no code, icon or
 * picture of theirs is used. Built only as a look (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: tree, lists, settings, search, launches,
 * and every button does what it does there, except that the desktop's icons are
 * a grid. The screen is composed a band of 16 lines at a time in a small
 * buffer, and only bands whose contents changed are composed and copied, so a
 * press writes the rows it changes and nothing else: no second screen and no
 * wallpaper in memory. A press is on the screen at once; the outlines of a
 * window are drawn over it afterwards. At rest nothing wakes up. Part of
 * bird-launcher.c. */

#include "../xmbird/zones.generated.h" /* for the clock */
#include "icons.generated.h"

/* One step of an opening or closing window. 0: no outlines. */
#ifndef BW_STEP_MS
#define BW_STEP_MS 22U
#endif
#define BW_STEPS 6U

#define BW_W 720
#define BW_H 480
#define BW_BAND 16
#define BW_BANDS (BW_H / BW_BAND)

#define BW_TEAL 0x2a8486U
#define BW_TEAL_DOT 0x227476U
#define BW_FACE 0xd8d8d8U
#define BW_PAPER 0xf7f5efU
#define BW_INK 0x101018U
#define BW_WHITE 0xffffffU
#define BW_GREY 0x808088U
#define BW_DIM 0xa0a0a8U
#define BW_NAVY 0x26357cU
#define BW_GOLD 0xf0c030U

/* The window a page is in. */
#define BW_WIN_X 24
#define BW_WIN_Y 38
#define BW_WIN_W 672
#define BW_WIN_H 408
#define BW_TITLE_H 28
#define BW_HEAD_H 24
#define BW_ROW_H 35
#define BW_LIST_Y (BW_WIN_Y + BW_TITLE_H + BW_HEAD_H + 2)

/* The desktop's grid. */
#define BW_COLS 3U
#define BW_CELLS 9U
#define BW_CELL_W 240
#define BW_CELL_H 138
#define BW_GRID_Y 34

struct bw_rect { int x, y, w, h; };

static u32 bw_band[BW_W * BW_BAND] __attribute__((aligned(8)));

/* A game on the desktop is its cover: small ones, read when nothing is pressed
 * and copied into whatever band they cross. */
#define INK_PAPER BW_PAPER
#define INK_TEXT BW_INK
#define INK_SOFT BW_GREY
#define INK_BACK BW_FACE
#include "../fantail/draw.h"
static union { u32 art[288 * 272]; } bw_scratch;
#define CV_W 112
#define CV_H 90
#define CV_SLOTS 12U
#define CV_SMALL 1
#define CV_SCRATCH bw_scratch.art
#include "../flock/covers.h"
static u32 bw_hash[BW_BANDS];  /* of what each band on the screen holds */
static u32 bw_next[BW_BANDS];  /* and of what it should */
static u8 bw_known;            /* the screen holds what bw_hash says */
static u8 bw_marking;          /* composing to learn what changed */
static int bw_top;             /* the band being drawn */
static u32 bw_depth_seen;
static struct bw_rect bw_selected; /* where the chosen icon or row is */

static struct {
    u32 step; /* 0: none */
    struct bw_rect from, to, drawn[3];
    u32 count;
    u64 next_ms;
} bw_zoom;

/* The picture pane: copied around, drawn once, straight to the screen. */
static struct {
    struct bw_rect at; /* w 0: none */
    u32 item;
} bw_pic, bw_pic_seen;

static struct {
    char zone[64];
    u8 known, twelve;
} bw_clock;

/* ---- drawing into a band ---- */

/* Nothing of these lines is in the band being drawn. */
static int bw_off(int y, int h) { return !bw_marking && (y + h <= bw_top || y >= bw_top + BW_BAND); }

/* While marking, a primitive only adds itself to the bands it touches. */
static void bw_mark(int y, int h, u32 key) {
    int first = y < 0 ? 0 : y / BW_BAND, last = (y + h - 1) / BW_BAND;
    if (h <= 0 || y >= BW_H) return;
    if (last >= BW_BANDS) last = BW_BANDS - 1;
    for (int i = first; i <= last; i++) bw_next[i] = (bw_next[i] ^ key) * 16777619U;
}

static u32 bw_key(u32 a, u32 b, u32 c, u32 d) {
    u32 key = 2166136261U;
    key = (key ^ a) * 16777619U;
    key = (key ^ b) * 16777619U;
    key = (key ^ c) * 16777619U;
    return (key ^ d) * 16777619U;
}

/* Pixels of one rectangle into the band, no marking. */
static void bw_paint(int x, int y, int w, int h, u32 colour) {
    int end_y = y + h, end_x = x + w;
    if (x < 0) x = 0;
    if (end_x > BW_W) end_x = BW_W;
    if (y < bw_top) y = bw_top;
    if (end_y > bw_top + BW_BAND) end_y = bw_top + BW_BAND;
    for (; y < end_y; y++) {
        u32 *at = bw_band + (y - bw_top) * BW_W;
        for (int i = x; i < end_x; i++) at[i] = colour;
    }
}

static void bw_fill(int x, int y, int w, int h, u32 colour) {
    if (bw_marking) {
        bw_mark(y, h, bw_key((u32)x | (u32)y << 16, (u32)w | (u32)h << 16, colour, 1U));
        return;
    }
    bw_paint(x, y, w, h, colour);
}

static void bw_frame_rect(int x, int y, int w, int h, int line, u32 colour) {
    bw_fill(x, y, w, line, colour);
    bw_fill(x, y + h - line, w, line, colour);
    bw_fill(x, y + line, line, h - 2 * line, colour);
    bw_fill(x + w - line, y + line, line, h - 2 * line, colour);
}

/* A raised or pressed platinum box. */
static void bw_box(int x, int y, int w, int h, u32 face, int pressed) {
    bw_fill(x, y, w, h, face);
    bw_fill(x, y, w, 2, pressed ? BW_GREY : BW_WHITE);
    bw_fill(x, y, 2, h, pressed ? BW_GREY : BW_WHITE);
    bw_fill(x, y + h - 2, w, 2, pressed ? BW_WHITE : BW_GREY);
    bw_fill(x + w - 2, y, 2, h, pressed ? BW_WHITE : BW_GREY);
}

/* ---- letters: the launcher's 5x7, each as wide as it is ---- */

/* A character's mark row and seven rows of five points. */
static void bw_rows(u32 code, u8 *rows) {
    for (u32 i = 0U; i < 8U; i++) rows[i] = 0U;
    if (code == ' ' || code > 0xffU) return;
    if (language_byte((char)code)) {
        if (code < 0x20U && code <= menu_glyphs[0])
            for (u32 i = 0U; i < 8U; i++) rows[i] = menu_glyphs[1U + (code - 1U) * 8U + i];
        return;
    }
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

/* The next character: its points, and in *width how many columns of them. A
 * wide glyph is 12 by 12 points, drawn at half the scale. */
static const u8 *bw_next_char(const char **text, u8 *rows, u32 *width, int *wide) {
    u32 code = (u8)*(*text)++;
    *wide = 0;
    if (language_byte((char)code) && code < 0x20U && code > menu_glyphs[0] &&
        (u8)**text >= 0x80U) {
        u32 glyph = (code - menu_glyphs[0] - 1U) * 128U + ((u8)*(*text)++ - 0x80U);
        *wide = 1;
        *width = 7U;
        return glyph < menu_wide_glyphs
                   ? menu_glyphs + 1U + menu_glyphs[0] * 8U + glyph * 24U : 0;
    }
    bw_rows(code, rows);
    u32 all = 0U;
    for (u32 i = 0U; i < 8U; i++) all |= rows[i];
    if (!all) {
        *width = 3U;
        return rows;
    }
    /* Trim the empty columns on both sides. */
    u32 left = (u32)__builtin_clz(all) - 27U;
    for (u32 i = 0U; i < 8U; i++) rows[i] = (u8)((u32)rows[i] << left & 31U);
    all = all << left & 31U;
    *width = 5U - (u32)__builtin_ctz(all);
    return rows;
}

/* How wide a text is, in pixels, at a scale. */
static int bw_width(const char *text, int scale) {
    u8 rows[8];
    u32 width;
    int wide, total = 0;
    while (*text) {
        (void)bw_next_char(&text, rows, &width, &wide);
        total += (int)(width + 1U) * scale;
    }
    return total ? total - scale : 0;
}

/* Text with its seven rows from y down, at most limit pixels, ".." where it is
 * cut. bold: each point one pixel wider. Returns the x after it. */
static int bw_text(int x, int y, const char *text, int scale, u32 colour, int limit, int bold) {
    int cut = bw_width(text, scale) > limit, end = x + (cut ? limit - 4 * scale : limit);
    if (bw_marking) {
        u32 key = bw_key((u32)x | (u32)y << 16, colour, (u32)limit | (u32)scale << 16, (u32)bold);
        for (const char *at = text; *at; at++) key = (key ^ (u8)*at) * 16777619U;
        bw_mark(y - scale, 9 * scale, key);
    }
    while (*text) {
        u8 rows[8];
        u32 width;
        int wide;
        const u8 *points = bw_next_char(&text, rows, &width, &wide);
        if (x + (int)width * scale > end + scale) break;
        if (!bw_marking && y + 8 * scale > bw_top && y - 2 * scale < bw_top + BW_BAND) {
            if (wide) {
                int dot = scale / 2 ? scale / 2 : 1;
                for (int row = 0; points && row < 12; row++) {
                    u32 bits = (u32)points[row * 2] | (u32)points[row * 2 + 1] << 8;
                    for (int column = 0; column < 12; column++)
                        if (bits >> (11 - column) & 1U)
                            bw_paint(x + column * dot, y + row * dot - scale, dot + bold, dot,
                                     colour);
                }
            } else {
                for (int row = 0; row < 8; row++)
                    for (u32 bits = points[row], column = 0U; column < 5U; column++)
                        if (bits >> (4U - column) & 1U)
                            bw_paint(x + (int)column * scale, y + (row - 1) * scale,
                                     scale + bold, scale, colour);
            }
        }
        x += (int)(width + 1U) * scale;
    }
    if (cut) x = bw_text(x, y, "..", scale, colour, 4 * scale, bold);
    return x;
}

static void bw_text_right(int end, int y, const char *text, u32 colour, int limit) {
    int width = bw_width(text, 2);
    if (width > limit) width = limit;
    (void)bw_text(end - width, y, text, 2, colour, width, 0);
}

static void bw_text_middle(int x, int w, int y, const char *text, u32 colour, int bold) {
    int width = bw_width(text, 2);
    if (width > w) width = w;
    (void)bw_text(x + (w - width) / 2, y, text, 2, colour, width, bold);
}

/* ---- icons ---- */

#define BW_ICON_PLAIN 0U
#define BW_ICON_CHOSEN 1U /* darkened, as a selected icon was */
#define BW_ICON_FAINT 2U  /* every other pixel: a row that does nothing */

static void bw_icon(int x, int y, u32 icon, int scale, u32 how) {
    if (bw_marking) {
        bw_mark(y, 32 * scale, bw_key((u32)x | (u32)y << 16, icon, (u32)scale, how | 0x100U));
        return;
    }
    int first = (bw_top - y) / scale, last = (bw_top + BW_BAND - 1 - y) / scale;
    if (first < 0) first = 0;
    if (last > 31) last = 31;
    for (int row = first; row <= last; row++)
        for (int column = 0; column < 32; column++) {
            u32 index = bw_icon_bits[icon][row * 16 + column / 2] >> (column & 1 ? 4 : 0) & 15U;
            if (!index || (how == BW_ICON_FAINT && ((row ^ column) & 1))) continue;
            u32 colour = bw_icon_colour[index];
            if (how == BW_ICON_CHOSEN)
                colour = ((colour >> 1) & 0x7f7f7fU) + ((BW_NAVY >> 1) & 0x7f7f7fU);
            bw_paint(x + column * scale, y + row * scale, scale, scale, colour);
        }
}

/* Which icon stands for a row's item. */
static u32 bw_item_icon(u32 item) {
    if (item == ITEM_NONE) return BW_ICON_DOCUMENT;
    if (item >= ITEM_NEW_COLLECTION) return BW_ICON_FOLDER;
    if (item >= ITEM_COLLECTION) return BW_ICON_COLLECTIONS;
    if (item >= ITEM_SYSTEM) return BW_ICON_FOLDER;
    if (item < ITEM_MEDIA) return BW_ICON_GAME;
    if (item < ITEM_NODE) return BW_ICON_DOCUMENT;
    u32 node = item & ITEM_INDEX;
    /* The roots' icons are first, in the order of their nodes. */
    if (node && node <= MENU_NODE_COLLECTIONS) return node - 1U;
    if (menu_node[node].app) return BW_ICON_PROGRAM;
    if (menu_node[node].parent == MENU_NODE_QUIT) return BW_ICON_QUIT;
    if (node == MENU_NODE_PLAY_SEARCH) return BW_ICON_SEARCH;
    switch (menu_node[node].kind) {
    case MENU_KIND_SETTING: return BW_ICON_SETTING;
    case MENU_KIND_INFO: return BW_ICON_NOTE;
    case MENU_KIND_POWER: return BW_ICON_QUIT;
    case MENU_KIND_OPEN: return BW_ICON_PROGRAM;
    default: return BW_ICON_FOLDER;
    }
}

/* ---- the clock ---- */

struct bw_date { u32 weekday, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct bw_date bw_date_of(long seconds, u32 *year) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct bw_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.weekday = (u32)((days + 4) % 7);
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    *year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    return date;
}

static long bw_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long bw_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = bw_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? bw_days((long)year + 1, 1, 1) : bw_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long bw_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]), year;
    const struct xmb_rule *rule;
    long start, end;
    int summer;
    for (const char *at = bw_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    (void)bw_date_of(utc + rule->std * 60L, &year);
    start = bw_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = bw_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void bw_read_clock(void) {
    char text[1024];
    long count;
    if (bw_clock.known || !storage_ready) return;
    bw_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(bw_clock.zone) && line[5 + n] > ' ') {
                bw_clock.zone[n] = line[5 + n];
                n++;
            }
            bw_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) bw_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* ---- where we are ---- */

/* The views that are a dialog of their own. */
static int bw_panel(void) { return view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD; }

static int bw_desktop(void) { return view == VIEW_MENU && !menu_page; }

/* How far in the page on the screen is; 0 is the desktop. */
static u32 bw_depth(void) {
    u32 at = view == VIEW_MENU ? menu_page : view_node(), depth = 0U;
    while (at) at = menu_parent(at), depth++;
    if ((view == VIEW_GAMES && active_system != ports_system(&catalog)) ||
        view == VIEW_MEDIA_ENTRIES || view == VIEW_COLLECTION)
        depth++;
    if (bw_panel()) depth += 8U;
    return depth;
}

/* ---- the desktop ---- */

static void bw_ground(void) {
    if (bw_marking) return;
    for (int y = 0; y < BW_BAND; y++) {
        u32 *at = bw_band + y * BW_W;
        for (int x = 0; x < BW_W; x++) at[x] = BW_TEAL;
        if (!((bw_top + y) & 3))
            for (int x = (bw_top + y) & 4 ? 4 : 0; x < BW_W; x += 8) at[x] = BW_TEAL_DOT;
    }
}

static void bw_menu_bar(const char *where) {
    struct timespec now = {0, 0};
    char text[16];
    u32 length, year;
    bw_fill(0, 0, BW_W, 28, BW_FACE);
    bw_fill(0, 0, BW_W, 2, BW_WHITE);
    bw_fill(0, 28, BW_W, 2, BW_INK);
    bw_icon(8, -3, BW_ICON_BIRD, 1, BW_ICON_PLAIN);
#ifdef BIRD_GOODBYE
    if (where) (void)bw_text(46, 7, where, 2, BW_GREY, 420, 0);
#else
    (void)bw_text(46, 7, where ? where : menu_node[MENU_NODE_HOME].label, 2, BW_INK, 420, 1);
#endif
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    struct bw_date date = bw_date_of((long)now.sec + bw_offset((long)now.sec), &year);
    if (bw_clock.twelve) date.hour = date.hour % 12U ? date.hour % 12U : 12U;
    length = append_number(text, 0U, date.hour);
    text[length++] = ':';
    if (date.minute < 10U) text[length++] = '0';
    length = append_number(text, length, date.minute);
    text[length] = 0;
    int x = 708;
    if (bar_clock()) {
        bw_text_right(x, 7, text, BW_INK, 100);
        x -= bw_width(text, 2) + 20;
    }
    if (battery_percent >= 0 && battery_percent <= 100) {
        if (bar_battery_icon()) {
            x -= 34;
            bw_frame_rect(x, 8, 30, 13, 2, BW_INK);
            bw_fill(x + 30, 11, 3, 7, BW_INK);
            bw_fill(x + 3, 11, battery_percent * 24 / 100, 7,
                    charging_state == 1 ? 0x2f8f4fU : battery_percent <= 15 ? 0xc03030U : BW_INK);
            x -= 8;
        }
        if (bar_battery_percent()) {
            length = append_number(text, 0U, (u32)battery_percent);
            text[length++] = '%';
            text[length] = 0;
            bw_text_right(x, 7, text, BW_INK, 80);
            x -= bw_width(text, 2) + 10;
        }
    }
    (void)draw_bar_marks(bw_fill, x, 6, BW_INK);
}

/* A button's letter and what it does, in the bar at the bottom. */
static int bw_hint(int x, const char *button, const char *word) {
    bw_fill(x + 2, 456, 16, 20, bird_key_fill(button, BW_INK));
    bw_fill(x, 458, 20, 16, bird_key_fill(button, BW_INK));
    bw_text_middle(x, 20, 459, bird_key_mark(button), bird_key_ink(button, BW_WHITE), 0);
    bird_key_over(button, x + 10, 466, 18, bird_key_ink(button, BW_WHITE), bw_fill);
    return bw_text(x + 26, 459, word, 2, BW_INK, 180, 0) + 22;
}

static void bw_bottom_bar(void) {
    const char *action = selected_action();
    int x = 14;
    bw_fill(0, 452, BW_W, 28, BW_FACE);
    bw_fill(0, 450, BW_W, 2, BW_INK);
    bw_fill(0, 452, BW_W, 2, BW_WHITE);
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        x = bw_hint(x, "B", menu_word[WORD_KEEP]);
        (void)bw_hint(x, "A", menu_word[WORD_REPLACE]);
        return;
    }
    if (!bw_desktop())
        x = bw_hint(x, "B", menu_word[view == VIEW_SEARCH && search_length &&
                                      selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
    if (action) x = bw_hint(x, "A", action);
    if (selected_can_be_favorite())
        x = bw_hint(x, "Y", menu_word[on_collection_row() ? WORD_EDIT : WORD_ADD_TO]);
    if (view != VIEW_CHOICES && random_scope() != RANDOM_NONE) (void)bw_hint(x, "X", menu_word[WORD_RANDOM]);
}

/* What is queued, or the note about the selected row. 0: nothing to say. */
static int bw_status(int x, int y, int w, u32 colour) {
    if (pending_launch.kind != PENDING_LAUNCH_NONE &&
        pending_replacement != PENDING_REPLACEMENT_CONFIRM) {
        int at = bw_text(x, y, menu_word[WORD_QUEUED], 2, colour, 160, 1);
        (void)bw_text(at + 14, y, pending_launch_name(&pending_launch), 2, colour,
                      x + w - at - 14, 0);
        return 1;
    }
    const char *note = selected_note();
    if (note) (void)bw_text(x, y, note, 2, colour, w, 0);
    return note != 0;
}

/* A label under an icon, on two lines when the name needs them. */
static void bw_label(int x, int y, const char *name, int lit, int muted) {
    char first[96];
    u32 n = 0U, cut = 0U;
    int limit = BW_CELL_W - 20;
    for (; name[n] && n + 1U < sizeof(first); n++) first[n] = name[n];
    first[n] = 0;
    if (bw_width(first, 2) > limit)
        for (u32 i = 1U; first[i]; i++) {
            if (first[i] != ' ') continue;
            first[i] = 0;
            if (bw_width(first, 2) <= limit) cut = i;
            first[i] = ' ';
        }
    if (cut) first[cut] = 0;
    for (int k = 0; k < (cut ? 2 : 1); k++, y += 20) {
        const char *line = k ? name + cut + 1U : first;
        int width = bw_width(line, 2);
        if (width > limit) width = limit;
        int left = x + (BW_CELL_W - width) / 2;
        bw_fill(left - 6, y, width + 12, 20, lit ? BW_NAVY : BW_PAPER);
        (void)bw_text(left, y + 4, line, 2, lit ? BW_WHITE : muted ? BW_DIM : BW_INK, width, 0);
    }
}

/* A game's cover as its icon, on a white card. 0: not read yet, or none. */
static int bw_cover(int x, int y, u32 item, int lit, struct bw_rect *at) {
    const struct cv_cover *art = cv_get(item);
    if (!art || !art->w) return 0;
    *at = (struct bw_rect){x + (BW_CELL_W - art->w) / 2, y + 4 + (CV_H - art->h), art->w, art->h};
    if (bw_marking) {
        bw_mark(at->y - 3, at->h + 6, bw_key((u32)at->x | (u32)at->y << 16, item, (u32)lit, 0x300U));
        return 1;
    }
    bw_fill(at->x - 3, at->y - 3, at->w + 6, at->h + 6, lit ? BW_NAVY : BW_PAPER);
    ink_into(bw_band, BW_W, BW_BAND);
    cv_put(art, at->x, at->y - bw_top);
    return 1;
}

static void bw_icons(void) {
    u32 count = current_count(), first = selection / BW_CELLS * BW_CELLS;
    for (u32 i = 0U; i < BW_CELLS && first + i < count; i++) {
        u32 row = first + i, item = item_on_row(row);
        const char *name = item_name(item);
        int x = (int)(i % BW_COLS) * BW_CELL_W, y = BW_GRID_Y + (int)(i / BW_COLS) * BW_CELL_H;
        int lit = row == selection, muted = row_is_muted(row);
        if (!name) continue;
        struct bw_rect icon = {x + (BW_CELL_W - 64) / 2, y + 30, 64, 64};
        if (lit) look_chosen(y + 4, y + BW_CELL_H);
        if (bw_off(y, BW_CELL_H)) {
            if (lit) {
                if (item < ITEM_MEDIA) (void)bw_cover(x, y, item, 1, &icon);
                bw_selected = icon;
            }
            continue;
        }
        if (item >= ITEM_MEDIA || !bw_cover(x, y, item, lit, &icon))
            bw_icon(icon.x, icon.y, bw_item_icon(item), 2,
                    muted ? BW_ICON_FAINT : lit ? BW_ICON_CHOSEN : BW_ICON_PLAIN);
        if (lit) bw_selected = icon;
        bw_label(x, y + 98, name, lit, muted);
    }
}

/* ---- windows ---- */

static void bw_window(const char *title, u32 depth) {
    int width = bw_width(title, 2);
    if (width > 440) width = 440;
    /* The windows it was opened from, one behind the other. */
    for (u32 i = depth > 2U ? 2U : depth ? depth - 1U : 0U; i; i--) {
        int off = (int)i * 7;
        bw_fill(BW_WIN_X - off, BW_WIN_Y - off / 2 - 1, BW_WIN_W, BW_WIN_H, BW_FACE);
        bw_frame_rect(BW_WIN_X - off, BW_WIN_Y - off / 2 - 1, BW_WIN_W, BW_WIN_H, 2, BW_INK);
    }
    bw_fill(BW_WIN_X + 6, BW_WIN_Y + 6, BW_WIN_W, BW_WIN_H, 0x14484aU);
    bw_fill(BW_WIN_X, BW_WIN_Y, BW_WIN_W, BW_WIN_H, BW_FACE);
    bw_frame_rect(BW_WIN_X, BW_WIN_Y, BW_WIN_W, BW_WIN_H, 2, BW_INK);
    bw_fill(BW_WIN_X + 2, BW_WIN_Y + 2, BW_WIN_W - 4, 2, BW_WHITE);
    /* The title bar's grip: rows of raised dots. */
    for (int y = BW_WIN_Y + 8; y < BW_WIN_Y + BW_TITLE_H - 5; y += 5)
        for (int x = BW_WIN_X + 44; x < BW_WIN_X + BW_WIN_W - 12; x += 5) {
            if (x > BW_WIN_X + (BW_WIN_W - width) / 2 - 18 &&
                x < BW_WIN_X + (BW_WIN_W + width) / 2 + 12)
                continue;
            bw_fill(x, y, 2, 2, BW_WHITE);
            bw_fill(x + 1, y + 1, 2, 2, BW_GREY);
        }
    /* The close box, which B stands for. */
    bw_box(BW_WIN_X + 12, BW_WIN_Y + 6, 18, 18, BW_FACE, 0);
    bw_frame_rect(BW_WIN_X + 11, BW_WIN_Y + 5, 20, 20, 1, BW_INK);
    (void)bw_text(BW_WIN_X + (BW_WIN_W - width) / 2, BW_WIN_Y + 8, title, 2, BW_INK, width, 1);
    bw_fill(BW_WIN_X + 2, BW_WIN_Y + BW_TITLE_H, BW_WIN_W - 4, 2, BW_GREY);
}

/* The window's white inside. */
static void bw_paper(void) {
    int y = BW_LIST_Y - 2, h = BW_WIN_Y + BW_WIN_H - 28 - y;
    bw_fill(BW_WIN_X + 8, y, BW_WIN_W - 16, h, BW_PAPER);
    bw_frame_rect(BW_WIN_X + 7, y - 1, BW_WIN_W - 14, h + 2, 1, BW_INK);
}

/* One row of a list. */
static void bw_row(u32 index, int y, int x, int w, int height) {
    u32 item = item_on_row(index);
    const char *name = item_name(item), *value = 0;
    int lit = index == selection, end = x + w - 12, changes = 0;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 ink = lit ? BW_WHITE : muted ? BW_DIM : BW_INK, soft = lit ? BW_WHITE : BW_GREY;
    char label[64];
    if (!name) return;
    if (lit) bw_selected = (struct bw_rect){x, y, w, height};
    if (bw_off(y - 2, height + 4)) return;
    if (lit) {
        bw_fill(x, y, w, height, BW_NAVY);
    }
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
                changes = node->kind == MENU_KIND_SETTING;
            }
        }
    }
    bw_icon(x + 8, y + (height - 32) / 2, bw_item_icon(item), 1,
            muted ? BW_ICON_FAINT : BW_ICON_PLAIN);
    int middle = y + (height - 14) / 2;
    if (value) {
        if (changes) {
            bw_text_right(end, middle, ">", soft, 20);
            end -= 18;
        }
        int width = bw_width(value, 2);
        bw_text_right(end, middle, value, soft, 260);
        end -= width > 260 ? 260 : width;
        if (changes) {
            bw_text_right(end - 8, middle, "<", soft, 20);
            end -= 18;
        }
        end -= 12;
    } else if (view == VIEW_MENU && !muted && item >= ITEM_NODE && item < ITEM_SYSTEM &&
               (menu_node[item & ITEM_INDEX].kind == MENU_KIND_PAGE ||
                menu_node[item & ITEM_INDEX].kind == MENU_KIND_LIST)) {
        bw_text_right(end, middle, ">", soft, 20);
        end -= 22;
    }
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        bw_icon(end - 32, y + (height - 32) / 2, BW_ICON_FAVORITES, 1, BW_ICON_PLAIN);
        end -= 38;
    }
    (void)bw_text(x + 50, middle, name, 2, ink, end - x - 50, 0);
}

/* A scroll bar that says where in the list the page is. */
static void bw_scroll(int x, int y, int h, u32 first, u32 count) {
    u32 shown = count - first < MENU_PAGE_ROWS ? count - first : MENU_PAGE_ROWS;
    int thumb = (int)((u32)h * shown / count);
    if (thumb < 16) thumb = 16;
    int top = (int)((u32)(h - thumb) * first / (count - shown ? count - shown : 1U));
    bw_box(x, y, 14, h, 0xb8b8bcU, 1);
    bw_box(x, y + top, 14, thumb, BW_FACE, 0);
}

static void bw_list(void) {
    u32 count = current_count(), first = viewport_first(view, selection), length;
    int x = BW_WIN_X + 9, w = BW_WIN_W - 18;
    int picture = view_takes_pictures() && picture_width && picture_item == selected_game() &&
                  view != VIEW_ADD;
    struct game_facts facts;
    int told = view != VIEW_ADD && look_facts(&facts);
    char text[24];
    bw_paper();
    if (count) {
        length = append_number(text, 0U, selection + 1U);
        text[length++] = '/';
        length = append_number(text, length, count);
        text[length] = 0;
        bw_text_right(BW_WIN_X + BW_WIN_W - 14, BW_WIN_Y + BW_TITLE_H + 6, text, BW_INK, 160);
    } else if (view != VIEW_MENU) {
        (void)bw_text(x + 50, BW_LIST_Y + 12, menu_word[WORD_LOADING], 2, BW_GREY, 500, 0);
    }
    if (picture) {
        int pane = (int)picture_width + 16;
        w -= pane;
        bw_pic.at = (struct bw_rect){(x + w + 8) & ~1, BW_LIST_Y + 8, (int)picture_width,
                                     (int)picture_height};
        bw_pic.item = picture_item;
        bw_fill(x + w, BW_LIST_Y - 2, 1, (int)(MENU_PAGE_ROWS * BW_ROW_H), BW_GREY);
        if (bw_marking)
            bw_mark(bw_pic.at.y, bw_pic.at.h, bw_key(picture_item, picture_width,
                                                     (u32)bw_pic.at.x, 0x200U));
        bw_frame_rect(bw_pic.at.x - 2, bw_pic.at.y - 2, bw_pic.at.w + 4, bw_pic.at.h + 4, 2,
                      BW_INK);
    } else if (told) {
        /* No cover: the game's own icon stands in its place. */
        w -= 256;
        bw_fill(x + w, BW_LIST_Y - 2, 1, (int)(MENU_PAGE_ROWS * BW_ROW_H), BW_GREY);
        bw_icon(x + w + 96, BW_LIST_Y + 24, BW_ICON_GAME, 2, BW_ICON_PLAIN);
    }
    if (told) {
        int left = x + w + 10, wide = (picture ? (int)picture_width : 240) - 4;
        int at = picture ? BW_LIST_Y + (int)picture_height + 18 : BW_LIST_Y + 108;
        int end = BW_LIST_Y - 2 + (int)(MENU_PAGE_ROWS * BW_ROW_H);
        char first[32];
        raise_facts(&facts);
        const char *line[3] = {join_facts(first, sizeof(first), facts.year, "  ", facts.players),
                               facts.maker, facts.genre};
        for (u32 i = 0U; i < 3U; i++) {
            if (!line[i][0] || at + 16 > end) continue;
            (void)bw_text(left, at, line[i], 2, i ? BW_GREY : BW_INK, wide, 0);
            at += 19;
        }
    }
    if (count > MENU_PAGE_ROWS) {
        w -= 18;
        bw_scroll(x + w + 3, BW_LIST_Y - 1, (int)(MENU_PAGE_ROWS * BW_ROW_H), first, count);
    }
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        bw_row(first + i, BW_LIST_Y + (int)i * BW_ROW_H, x, w, BW_ROW_H);
}

/* What was typed, four finds and the keys. */
static void bw_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    int y = BW_LIST_Y;
    bw_paper();
    bw_box(BW_WIN_X + 20, y + 4, BW_WIN_W - 40, 28, BW_WHITE, 1);
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    (void)bw_text(BW_WIN_X + 30, y + 11, text, 2, BW_INK, 500, 0);
    if (search_length && search_count) {
        length = append_number(text, 0U, search_count);
        text[length] = 0;
        bw_text_right(BW_WIN_X + BW_WIN_W - 30, y + 11, text, BW_GREY, 100);
    } else {
        (void)bw_text(BW_WIN_X + 30, y + 46,
                      menu_word[search_length ? WORD_NO_MATCH : WORD_SEARCH_HINT], 2, BW_GREY,
                      600, 0);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        bw_row(first + i, y + 36 + (int)i * 34, BW_WIN_X + 9, BW_WIN_W - 18, 34);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int x = BW_WIN_X + 36 + (int)search_key_column(key) * 60;
        int top = y + 176 + (int)search_key_row(key) * 35;
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        struct bw_rect cap = {x, top, wide ? 116 : 56, 31};
        if (lit) bw_selected = cap;
        if (bw_off(cap.y - 2, cap.h + 4)) continue;
        bw_box(cap.x, cap.y, cap.w, cap.h, lit ? BW_NAVY : BW_FACE, lit);
        bw_text_middle(cap.x, cap.w, cap.y + 9,
                       !wide ? letter : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                       lit ? BW_WHITE : BW_INK, 0);
    }
}

/* A game's or a system's emulator and power. */
static void bw_choices(void) {
    const char *name = item_name(choices.item);
    bw_paper();
    if (name) bw_text_middle(BW_WIN_X + 20, BW_WIN_W - 40, BW_LIST_Y + 20, name, BW_INK, 1);
    for (u32 row = 0U; row < current_count(); row++) {
        int top = BW_LIST_Y + 80 + (int)row * 74, lit = row == selection;
        int fixed = !row && !choices.emulators;
        struct bw_rect field = {BW_WIN_X + 236, top, 380, 34};
        (void)bw_text(BW_WIN_X + 40, top + 10, menu_word[row ? WORD_POWER : WORD_EMULATOR], 2,
                      BW_INK, 190, 0);
        bw_fill(field.x + 4, field.y + 4, field.w, field.h, BW_GREY);
        bw_box(field.x, field.y, field.w, field.h, lit ? BW_NAVY : BW_FACE, lit);
        bw_text_middle(field.x + 30, field.w - 60, top + 10,
                       row ? choices_power_text() : choices_core_text(),
                       lit ? BW_WHITE : fixed ? BW_DIM : BW_INK, 0);
        if (!fixed) {
            (void)bw_text(field.x + 12, top + 10, "<", 2, lit ? BW_WHITE : BW_INK, 20, 0);
            (void)bw_text(field.x + field.w - 20, top + 10, ">", 2, lit ? BW_WHITE : BW_INK, 20, 0);
        }
        if (lit) bw_selected = field;
    }
}

/* "Replace what is queued?", over whatever is on the screen. */
static void bw_alert(void) {
    bw_fill(150, 176, 436, 144, 0x303038U);
    bw_fill(142, 168, 436, 144, BW_FACE);
    bw_frame_rect(142, 168, 436, 144, 2, BW_INK);
    bw_frame_rect(148, 174, 424, 132, 2, BW_INK);
    bw_icon(164, 190, BW_ICON_NOTE, 2, BW_ICON_PLAIN);
    (void)bw_text(244, 196, menu_word[WORD_REPLACE], 2, BW_INK, 300, 1);
    (void)bw_text(244, 224, pending_launch_name(&pending_launch), 2, BW_INK, 310, 0);
    bw_box(244, 262, 130, 32, BW_FACE, 0);
    bw_text_middle(244, 130, 271, menu_word[WORD_KEEP], BW_INK, 0);
    bw_box(410, 262, 150, 32, BW_NAVY, 0);
    bw_text_middle(410, 150, 271, menu_word[WORD_REPLACE], BW_WHITE, 0);
}

/* ---- the screen ---- */

static int bw_bare; /* before the buttons work: nothing to press is shown */

/* The whole screen, clipped to the band, or only noted while marking. */
static void bw_scene(void) {
    bw_ground();
    bw_pic.at.w = 0;
    if (bw_bare) {
        bw_menu_bar(0);
        return;
    }
    u32 depth = bw_depth();
    if (bw_desktop()) {
        bw_menu_bar(0);
        bw_icons();
        (void)bw_status(16, 432, BW_W - 32, BW_WHITE);
    } else {
        char path[64];
        u32 length = current_breadcrumb(path, sizeof(path));
        path[length < sizeof(path) ? length : sizeof(path) - 1U] = 0;
        bw_menu_bar(path);
        const char *title = view == VIEW_MENU ? menu_node[menu_page].label
                            : bw_panel() && view != VIEW_ADD ? menu_node[view_node()].label
                                                             : current_sidebar_label();
        bw_window(title, depth & 7U);
        if (view == VIEW_SEARCH) bw_search();
        else if (view == VIEW_CHOICES) bw_choices();
        else bw_list();
        (void)bw_status(BW_WIN_X + 14, BW_WIN_Y + BW_WIN_H - 20, BW_WIN_W - 28, BW_INK);
    }
    bw_bottom_bar();
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        bw_alert();
        bw_pic.at.w = 0;
    }
}

/* A band to the screen, around the picture. */
static void bw_copy(int top) {
    for (int y = 0; y < BW_BAND; y++) {
        const u64 *from = (const u64 *)(const void *)(bw_band + y * BW_W);
        volatile u64 *to = (volatile u64 *)(fb + (u64)(u32)(top + y) * RG34XX_FB_STRIDE);
        int skip = BW_W / 2, past = BW_W / 2;
        if (bw_pic.at.w && top + y >= bw_pic.at.y && top + y < bw_pic.at.y + bw_pic.at.h) {
            skip = bw_pic.at.x / 2;
            past = (bw_pic.at.x + bw_pic.at.w) / 2;
        }
        for (int x = 0; x < skip; x++) to[x] = from[x];
        for (int x = past; x < BW_W / 2; x++) to[x] = from[x];
    }
    BIRD_PROFILE_RECTANGLE(0, top, BW_W, BW_BAND);
}

/* Composes what changed and writes it. */
static void bw_draw(void) {
    for (u32 i = 0U; i < BW_BANDS; i++) bw_next[i] = 2166136261U;
    bw_marking = 1;
    bw_top = 0;
    bw_scene();
    bw_marking = 0;
    for (u32 i = 0U; i < BW_BANDS; i++) {
        if (bw_known && bw_next[i] == bw_hash[i]) continue;
        bw_hash[i] = bw_next[i];
        bw_top = (int)i * BW_BAND;
        bw_scene();
        bw_copy(bw_top);
    }
    if (bw_pic.at.w &&
        (!bw_known || bw_pic.item != bw_pic_seen.item || bw_pic.at.x != bw_pic_seen.at.x ||
         bw_pic.at.w != bw_pic_seen.at.w || bw_pic.at.h != bw_pic_seen.at.h || !bw_pic_seen.at.w))
        art_draw((u32 *)(fb + (u64)(u32)bw_pic.at.y * RG34XX_FB_STRIDE) + bw_pic.at.x,
                 RG34XX_FB_WIDTH, picture_blocks, picture_width, picture_height);
    bw_pic_seen = bw_pic;
    bw_known = 1;
    framebuffer_barrier();
}

/* ---- the outlines of a window that opens or closes ---- */

/* Turns a two-pixel outline inside out. Twice puts the screen back. */
static void bw_flip(struct bw_rect at) {
    if (at.x < 0) at.x = 0;
    if (at.x + at.w > BW_W) at.w = BW_W - at.x;
    for (int y = at.y; y < at.y + at.h; y++) {
        if (y < 0 || y >= BW_H) continue;
        volatile u32 *line = (volatile u32 *)(fb + (u64)(u32)y * RG34XX_FB_STRIDE);
        if (y < at.y + 2 || y >= at.y + at.h - 2) {
            for (int x = at.x; x < at.x + at.w; x++) line[x] ^= 0x00ffffffU;
        } else {
            line[at.x] ^= 0x00ffffffU;
            line[at.x + 1] ^= 0x00ffffffU;
            line[at.x + at.w - 2] ^= 0x00ffffffU;
            line[at.x + at.w - 1] ^= 0x00ffffffU;
        }
    }
}

static void bw_zoom_erase(void) {
    while (bw_zoom.count) bw_flip(bw_zoom.drawn[--bw_zoom.count]);
}

/* The outlines of this step: the newest and the two it left behind. */
static void bw_zoom_show(void) {
    for (u32 back = 0U; back < 3U && back < bw_zoom.step; back++) {
        int k = (int)(bw_zoom.step - back), n = (int)BW_STEPS + 1;
        struct bw_rect a = bw_zoom.from, b = bw_zoom.to;
        struct bw_rect at = {a.x + (b.x - a.x) * k / n, a.y + (b.y - a.y) * k / n,
                             a.w + (b.w - a.w) * k / n, a.h + (b.h - a.h) * k / n};
        bw_zoom.drawn[bw_zoom.count++] = at;
        bw_flip(at);
    }
    framebuffer_barrier();
}

/* The page again, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    static const struct bw_rect window = {BW_WIN_X, BW_WIN_Y, BW_WIN_W, BW_WIN_H};
    struct bw_rect was = bw_selected;
    u32 depth;
    if (!look_screen()) return 0;
    if (!bw_clock.known) bw_read_clock();
    depth = bw_depth();
    /* Any change shows the page as it is: outlines that run are taken off. */
    bw_zoom_erase();
    bw_zoom.step = 0U;
    bw_bare = 0;
    cv_want = ITEM_NONE; /* this frame says what it lacks */
    bw_selected = window;
    bw_draw();
    if (BW_STEP_MS && depth != bw_depth_seen && was.w && look_may_animate()) {
        bw_zoom.from = depth > bw_depth_seen ? was : window;
        bw_zoom.to = depth > bw_depth_seen ? window : bw_selected;
        bw_zoom.step = 1U;
        bw_zoom.next_ms = boot_ms() + BW_STEP_MS;
        bw_zoom_show();
    }
    bw_depth_seen = depth;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* The whole frame follows at once when the buttons work. Before that, the
 * desktop without anything on it. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    bw_bare = 1;
    bw_draw();
    bw_bare = 0;
    pending_render_invalid = 0U;
    return 1;
}

/* The desktop's icons are a grid. Up and down stay in their column and go
 * round it; left and right go round all of them, as in the plain menu. */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), cell = selection % BW_CELLS;
    if (!bw_desktop() || !count || !look_screen()) return 0;
    if (code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT) {
        *direction = code == BTN_DPAD_LEFT ? -1 : 1;
        *steps = 1U;
        return 1;
    }
    if (code != BTN_DPAD_UP && code != BTN_DPAD_DOWN) return 0;
    u32 top = selection - cell + cell % BW_COLS, low = top;
    while (low + BW_COLS < count && low + BW_COLS < selection - cell + BW_CELLS) low += BW_COLS;
    u32 to = code == BTN_DPAD_UP ? (selection == top ? low : selection - BW_COLS)
                                 : (selection == low ? top : selection + BW_COLS);
    *direction = to < selection ? -1 : 1;
    *steps = to < selection ? selection - to : to - selection;
    return 1;
}

/* Every other button does what it does in the plain menu. */
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (saver) return timeout_ms; /* as look_service: a game's page waits for a press */
    if (!bw_zoom.step) return bw_known && bw_desktop() && lk_idle_wanted() ? 0U : timeout_ms;
    wait = bw_zoom.next_ms > now ? bw_zoom.next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now); /* only later windows zoom: nothing to redraw */
    if (!bw_zoom.step && bw_known && bw_desktop() && lk_idle_wanted() && look_screen()) {
        lk_idle();
        cv_want = ITEM_NONE;
        bw_draw();
        return;
    }
    if (!bw_zoom.step || saver || now < bw_zoom.next_ms) return;
    bw_zoom_erase();
    bw_zoom.next_ms += BW_STEP_MS;
    if (++bw_zoom.step > BW_STEPS) {
        bw_zoom.step = 0U;
        framebuffer_barrier();
        return;
    }
    bw_zoom_show();
}

/* For counting a whole screen's cost (tools/look/film.c). */
static void bw_redraw(void) {
    bw_known = 0;
    bw_draw();
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */
static void bw_slab(int x0, int y0, int x1, int y1, int r, u32 tone) {
    for (int y = y0; y < y1; y++) {
        int e = y - y0 < r ? y0 + r - y : y1 - 1 - y < r ? y - (y1 - 1 - r) : 0, in = 0;
        while (e && (r - in) * (r - in) + e * e > r * r + r) in++;
        bw_fill(x0 + in, y, x1 - x0 - 2 * in, 1, tone);
    }
}

/* A window of the early desktop: a navy title bar with its square, buttons for lines. */
static struct quick_rect bw_quickpane(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 160, x1 = 560, top = (480 - h) / 2, bottom = top + h;
    int r = 0;

    bw_slab(x0 - 3, top - 3, x1 + 3, bottom + 3, r + 3, BW_INK);
    bw_slab(x0, top, x1, bottom, r, BW_FACE);
    bw_fill(x0 + 6, top + 6, x1 - x0 - 12, 46, BW_NAVY);
    bw_box(x0 + 12, top + 17, 24, 24, BW_FACE, 0);
    bw_fill(x0 + 17, top + 28, 14, 3, BW_INK);
    (void)bw_text(x0 + 48, (top + 30) - 11, v->title, 3, BW_WHITE, 220, 1);
    if (v->battery[0])
        (void)bw_text(x1 - 26 - bw_width(v->battery, 2), (top + 30) - 7, v->battery, 2, BW_WHITE, 90, 0);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 82 + row * 46, lit = row == v->at, end = x1 - 34;
        u32 tone = lit ? BW_WHITE : BW_INK;
        bw_box(x0 + 18, mid - 21, x1 - x0 - 36, 42, BW_PAPER, lit);
        if (lit) bw_fill(x0 + 22, mid - 17, x1 - x0 - 44, 34, BW_NAVY);
        if (row == v->light) {
            (void)bw_text(end - 10, (mid) - 11, ">", 3, tone, 20, 0), end -= 22;
            end -= bw_width(v->value, 3);
            (void)bw_text(end, (mid) - 11, v->value, 3, tone, 90, 0);
            (void)bw_text(end - 20, (mid) - 11, "<", 3, tone, 20, 0), end -= 34;
        }
        (void)bw_text(x0 + 44, (mid) - 11, v->label[row], 3, tone, end - x0 - 44, 0);
    }
    int x = x0 + 30, y = bottom - 24;
    x = bw_text(x, (y) - 7, "A ", 2, BW_NAVY, 40, 0) + 8;
    x = bw_text(x, (y) - 7, v->open, 2, BW_INK, 130, 0) + 24;
    x = bw_text(x, (y) - 7, "B ", 2, BW_NAVY, 40, 0) + 8;
    (void)bw_text(x, (y) - 7, v->back, 2, BW_INK, 130, 0);
    struct quick_rect at = {x0 - 3, top - 3, x1 + 3, bottom + 3};
    return at;
}

/* The look draws a band of rows at a time: the panel is drawn once a band. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, top = (480 - h) / 2;
    struct quick_rect at = {157, top - 3, 563, top + h + 3};
    u32 *page = (u32 *)(void *)fb;
    int was = bw_top;
    bw_marking = 0;
    for (int y0 = at.y0; y0 < at.y1; y0 += BW_BAND) {
        int rows = at.y1 - y0 < BW_BAND ? at.y1 - y0 : BW_BAND;
        bw_top = y0;
        for (int i = 0; i < rows * 720; i++) bw_band[i] = page[y0 * 720 + i];
        (void)bw_quickpane(v);
        for (int row = 0; row < rows; row++)
            for (int x = at.x0; x < at.x1; x++) page[(y0 + row) * 720 + x] = bw_band[row * 720 + x];
    }
    bw_top = was;
    return at;
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    for (bw_top = 192; bw_top < 272; bw_top += BW_BAND) {
        for (int y = 0; y < BW_BAND; y++)
            for (int x = 0; x < 720; x++)
                bw_band[y * 720 + x] = ((volatile u32 *)(fb + (u64)(u32)(bw_top + y) * RG34XX_FB_STRIDE))[x];
        bw_text_middle(0, 720, 220, goodbye_word, 0xffffffU, 1);
        for (int y = 0; y < BW_BAND; y++)
            for (int x = 0; x < 720; x++)
                ((volatile u32 *)(fb + (u64)(u32)(bw_top + y) * RG34XX_FB_STRIDE))[x] = bw_band[y * 720 + x];
    }
}
#endif
