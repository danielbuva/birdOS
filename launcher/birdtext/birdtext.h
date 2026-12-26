/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Birdtext: a theme for the menu in the manner of television text pages
 * (apps/birdtext/README.md). 40 columns by 24 rows of characters and 2x3 block
 * graphics in eight colours. Built only as a look
 * (launcher/bird-look.h).
 *
 * The menu itself is the launcher's: its tree, lists, settings, search, saved
 * places and launches, and every button does what it does there. This file
 * only draws. It keeps what stands in each cell and what is on the screen, so a
 * change writes the cells that differ and nothing else: no second screen, no
 * wallpaper, no font of its own beyond the launcher's. Part of
 * bird-launcher.c. */

#include "../xmbird/zones.generated.h" /* for the clock in the header */

/* How long a new page takes to write each row, top to bottom. 0: at once. The
 * first picture of a start is always at once: writing begins when the look may
 * move by itself (bird-look-run.h). */
#ifndef TTX_ROW_MS
#define TTX_ROW_MS 8U
#endif

#define TTX_COLUMNS 40
#define TTX_ROWS 24
#define TTX_CELL_W 18
#define TTX_CELL_H 20

/* A cell. */
#define TTX_CODE 0xfffU      /* a character, a wide glyph or 64 block shapes */
#define TTX_FG(colour) ((u32)(colour) << 12)
#define TTX_BG(colour) ((u32)(colour) << 15)
#define TTX_BLOCKS (1U << 18)
#define TTX_TALL (1U << 19)  /* the upper half of a double height character */
#define TTX_LOW (1U << 20)   /* and the lower */
#define TTX_WIDE (1U << 21)  /* a wide glyph, two cells: its left half */
#define TTX_RIGHT (1U << 22)
#define TTX_PICTURE (1U << 23) /* a game's picture stands here */

enum { TTX_BLACK, TTX_RED, TTX_GREEN, TTX_YELLOW, TTX_BLUE, TTX_MAGENTA, TTX_CYAN, TTX_WHITE };

static const u32 ttx_colour[8] = {
    0x000000, 0xff0000, 0x00ff00, 0xffff00, 0x0000ff, 0xff00ff, 0x00ffff, 0xffffff,
};

static u32 ttx_want[TTX_ROWS][TTX_COLUMNS];
static u32 ttx_seen[TTX_ROWS][TTX_COLUMNS]; /* 0xffffffff: not known */
static u32 ttx_ready;   /* the screen has been claimed */
static u32 ttx_reveal = TTX_ROWS; /* rows of the new page written so far */
static u32 ttx_page_id; /* what the screen is a page of */
static u64 ttx_next_ms;

static struct {
    char zone[64];
    u8 known, twelve;
} ttx_clock;

/* ---- cells ---- */

static void ttx_put(int row, int column, u32 cell) {
    if (row >= 0 && row < TTX_ROWS && column >= 0 && column < TTX_COLUMNS)
        ttx_want[row][column] = cell;
}

static void ttx_fill(int row, int rows, int column, int columns, u32 colour) {
    for (int y = row; y < row + rows; y++)
        for (int x = column; x < column + columns; x++) ttx_put(y, x, ' ' | TTX_BG(colour));
}

/* How many cells a text takes. */
static int ttx_length(const char *text) {
    int cells = 0;
    for (; *text; text++, cells++)
        if (language_byte(*text) && (u8)*text < 0x20U && (u8)*text > menu_glyphs[0] && text[1]) {
            text++;
            cells++;
        }
    return cells;
}

/* Text from (column, row), at most limit cells, ".." where it is cut. style:
 * colours, and TTX_TALL for double height over this row and the next. Returns
 * the column after it. */
static int ttx_text(int row, int column, const char *text, u32 style, int limit) {
    int cut = ttx_length(text) > limit, end = column + (cut ? limit - 2 : limit);
    int tall = (style & TTX_TALL) != 0U;
    while (*text && column < end) {
        u32 code = (u8)*text++, wide = 0U;
        if (language_byte((char)code) && code < 0x20U && code > menu_glyphs[0] && (u8)*text >= 0x80U) {
            code = 0x100U + (code - menu_glyphs[0] - 1U) * 128U + ((u8)*text++ - 0x80U);
            wide = TTX_WIDE;
        }
        u32 cell = code | (style & ~TTX_TALL) | wide;
        for (int half = 0; half <= (wide ? 1 : 0); half++, column++) {
            u32 part = cell | (half ? TTX_RIGHT : 0U);
            if (tall) {
                ttx_put(row, column, part | TTX_TALL);
                ttx_put(row + 1, column, part | TTX_LOW);
            } else {
                ttx_put(row, column, part);
            }
        }
    }
    if (cut) column = ttx_text(row, column, "..", style, 2);
    return column;
}

static int ttx_right(int row, int end, const char *text, u32 style) {
    int column = end - ttx_length(text);
    if (column < 0) column = 0;
    (void)ttx_text(row, column, text, style, end - column);
    return column;
}

/* Block graphics from a picture in strings, two points wide and three high to a
 * cell. */
static void ttx_art(int row, int column, const char *const *art, int lines, u32 style) {
    for (int y = 0; y < lines; y += 3)
        for (int x = 0; art[y][x]; x += 2) {
            u32 shape = 0U;
            for (int dy = 0; dy < 3 && y + dy < lines; dy++) {
                if (art[y + dy][x] == '#') shape |= 1U << (dy * 2);
                if (art[y + dy][x + 1] == '#') shape |= 2U << (dy * 2);
            }
            if (shape) ttx_put(row + y / 3, column + x / 2, shape | TTX_BLOCKS | style);
        }
}

/* A small bird on a branch, in three colours. Our own drawing. */
static const char *const ttx_bird[] = {
    "..........######........",
    ".........########.......",
    "........######..##......",
    "........######..##......",
    "........###########.....",
    "........#########.......",
    ".......##########.......",
    ".....############.......",
    "....#############.......",
    "...##############.......",
    "..##############........",
    ".#####..########........",
};
static const char *const ttx_beak[] = {
    "........................",
    "........................",
    "........................",
    "..................##....",
    "...................###..",
    "..................##....",
};
static const char *const ttx_branch[] = {
    "##.........##....##.....",
    "...........##....##.....",
    "########################",
};

/* LOOK_SAYS("BIRDTEXT") in blocks: three points wide, five high. */
static const char *const ttx_logo[] = {
    "##..###.##..##..###.###.#.#.###.",
    "#.#..#..#.#.#.#..#..#...#.#..#..",
    "##...#..##..#.#..#..##...#...#..",
    "#.#..#..#.#.#.#..#..#...#.#..#..",
    "##..###.#.#.##...#..###.#.#..#..",
};

/* ---- the screen ---- */

/* Six points to eighteen pixels, each three wide. */
#define TTX_E1(n) (((n) & 1U) * 7U | ((n) & 2U) * 28U | ((n) & 4U) * 112U | ((n) & 8U) * 448U | \
                   ((n) & 16U) * 1792U | ((n) & 32U) * 7168U)
#define TTX_E4(n) TTX_E1(n), TTX_E1((n) + 1U), TTX_E1((n) + 2U), TTX_E1((n) + 3U)
#define TTX_E16(n) TTX_E4(n), TTX_E4((n) + 4U), TTX_E4((n) + 8U), TTX_E4((n) + 12U)
static const u32 ttx_wide_points[64] = {TTX_E16(0U), TTX_E16(16U), TTX_E16(32U), TTX_E16(48U)};

/* One scanline of a character: 18 bits, the left pixel highest. The letters are
 * the launcher's 5x7 (with the row above for marks), tripled and with the
 * corners of a diagonal filled, as a character generator rounds them. */
static u32 ttx_line(const u8 *rows, u32 line) {
    u32 row = line >> 1, on, near, left, right;
    int other = (int)row + (line & 1U ? 1 : -1);
    if (row >= 8U) return 0U;
    on = (u32)rows[row] << 1;
    near = other >= 0 && other < 8 ? (u32)rows[other] << 1 : 0U;
    /* A blank beside ink, with ink above or below it and none at the corner. */
    left = ~on & (on >> 1) & near & ~(near >> 1);
    right = ~on & (on << 1) & near & ~(near << 1) & 63U;
    return ttx_wide_points[on] | (ttx_wide_points[left] & 0x36db6U) /* two pixels of three */
           | (ttx_wide_points[right] & 0x1b6dbU);
}

/* The character's eight rows of five points: the mark, then the seven. */
static void ttx_rows(u32 code, u8 *rows) {
    for (u32 i = 0U; i < 8U; i++) rows[i] = 0U;
    if (bird_key_rows(code, rows)) return;
    if (code == ' ' || code > 0xffU) return;
    if (language_byte((char)code)) {
        if (code < 0x20U && code <= menu_glyphs[0])
            for (u32 i = 0U; i < 8U; i++) rows[i] = menu_glyphs[1U + (code - 1U) * 8U + i];
        return;
    }
    /* Two the launcher's font lacks: "<" is ">" seen in a mirror, "_" a line. */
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

static void ttx_draw_cell(int row, int column, u32 cell) {
    u32 fg = ttx_colour[cell >> 12 & 7U], bg = ttx_colour[cell >> 15 & 7U];
    u32 code = cell & TTX_CODE;
    u32 pixels[TTX_CELL_W] __attribute__((aligned(8)));
    u8 rows[8];
    const u8 *wide = 0;
    volatile u8 *at = fb + (u64)(u32)(row * TTX_CELL_H) * RG34XX_FB_STRIDE +
                      (u64)(u32)(column * TTX_CELL_W) * 4U;
    /* Most of a page is blank. */
    if (code == ' ' && !(cell & (TTX_BLOCKS | TTX_WIDE))) {
        u64 pair = (u64)bg << 32 | bg;
        for (u32 y = 0U; y < TTX_CELL_H; y++, at += RG34XX_FB_STRIDE)
            for (u32 x = 0U; x < TTX_CELL_W / 2U; x++) ((volatile u64 *)at)[x] = pair;
        BIRD_PROFILE_RECTANGLE(column * TTX_CELL_W, row * TTX_CELL_H, TTX_CELL_W, TTX_CELL_H);
        return;
    }
    if (cell & TTX_WIDE) {
        if (code - 0x100U < menu_wide_glyphs)
            wide = menu_glyphs + 1U + menu_glyphs[0] * 8U + (code - 0x100U) * 24U;
    } else if (!(cell & TTX_BLOCKS)) {
        ttx_rows(code, rows);
    }
    for (u32 y = 0U; y < TTX_CELL_H; y++) {
        u32 mask = 0U;
        /* The scanline of the character this is: double height shows one half. */
        u32 line = cell & TTX_TALL ? y / 2U : cell & TTX_LOW ? 10U + y / 2U : y;
        if (cell & TTX_BLOCKS) {
            u32 band = y < 6U ? 0U : y < 14U ? 2U : 4U;
            if (code >> band & 1U) mask |= 0x3fe00U;
            if (code >> band & 2U) mask |= 0x001ffU;
        } else if (cell & TTX_WIDE) {
            /* 12x12 points over two cells. */
            u32 from = line * 12U / TTX_CELL_H;
            u32 bits = wide ? (u32)wide[from * 2U] | (u32)wide[from * 2U + 1U] << 8 : 0U;
            for (u32 x = 0U; x < TTX_CELL_W; x++) {
                u32 point = (x + (cell & TTX_RIGHT ? TTX_CELL_W : 0U)) / 3U;
                if (bits >> (11U - point) & 1U) mask |= 1U << (17U - x);
            }
        } else if (line >= 2U) {
            mask = ttx_line(rows, line - 2U);
        }
        for (u32 x = 0U; x < TTX_CELL_W; x++) pixels[x] = mask >> (17U - x) & 1U ? fg : bg;
        for (u32 x = 0U; x < TTX_CELL_W / 2U; x++)
            ((volatile u64 *)at)[x] = ((const u64 *)pixels)[x];
        at += RG34XX_FB_STRIDE;
    }
    BIRD_PROFILE_RECTANGLE(column * TTX_CELL_W, row * TTX_CELL_H, TTX_CELL_W, TTX_CELL_H);
}

/* Writes the cells that changed, down to the row the page has reached. */
static void ttx_flush(void) {
    int picture = 0;
    for (u32 row = 0U; row < ttx_reveal; row++)
        for (u32 column = 0U; column < TTX_COLUMNS; column++) {
            u32 cell = ttx_want[row][column];
            if (cell == ttx_seen[row][column]) continue;
            ttx_seen[row][column] = cell;
            if (cell & TTX_PICTURE) picture = 1;
            else ttx_draw_cell((int)row, (int)column, cell);
        }
    if (picture && picture_width) {
        u32 x = RG34XX_FB_WIDTH - TTX_CELL_W - picture_width;
        u32 y = 21U * TTX_CELL_H - picture_height;
        art_draw((u32 *)(fb + (u64)y * RG34XX_FB_STRIDE) + x, RG34XX_FB_WIDTH,
                 picture_blocks, picture_width, picture_height);
    }
    framebuffer_barrier();
}

/* ---- the header ---- */

struct ttx_date { u32 weekday, month, day, hour, minute; };

/* Days since 1970 to a date (H. Hinnant's civil_from_days). */
static struct ttx_date ttx_date_of(long seconds, u32 *year) {
    long days = seconds / 86400, left = seconds % 86400;
    long z = days + 719468, era = z / 146097, doe = z - era * 146097;
    long yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    long doy = doe - (365 * yoe + yoe / 4 - yoe / 100), mp = (5 * doy + 2) / 153;
    struct ttx_date date;
    date.day = (u32)(doy - (153 * mp + 2) / 5 + 1);
    date.month = (u32)(mp < 10 ? mp + 3 : mp - 9);
    date.weekday = (u32)((days + 4) % 7);
    date.hour = (u32)(left / 3600);
    date.minute = (u32)(left / 60 % 60);
    *year = (u32)(yoe + era * 400 + (date.month <= 2 ? 1 : 0));
    return date;
}

static long ttx_days(long year, long month, long day) {
    long y = year - (month <= 2), era = y / 400, yoe = y - era * 400;
    long doy = (153 * (month > 2 ? month - 3 : month + 9) + 2) / 5 + day - 1;
    long doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + doe - 719468;
}

/* The w-th (5: last) weekday d of a month, as seconds. */
static long ttx_change(u32 year, u32 month, u32 week, u32 weekday, int minutes) {
    long first = ttx_days((long)year, (long)month, 1);
    long day = first + ((long)weekday - (first + 4) % 7 + 7) % 7 + 7 * ((long)week - 1);
    long next = month == 12U ? ttx_days((long)year + 1, 1, 1) : ttx_days((long)year, (long)month + 1, 1);
    while (day >= next) day -= 7;
    return day * 86400 + minutes * 60;
}

static long ttx_offset(long utc) {
    u32 hash = 2166136261U, low = 0U, high = sizeof(xmb_zones) / sizeof(xmb_zones[0]), year;
    const struct xmb_rule *rule;
    long start, end;
    int summer;
    for (const char *at = ttx_clock.zone; *at; at++) hash = (hash ^ (u8)*at) * 16777619U;
    while (low < high) {
        u32 middle = (low + high) / 2U;
        if (xmb_zones[middle].name < hash) low = middle + 1U;
        else high = middle;
    }
    if (low == sizeof(xmb_zones) / sizeof(xmb_zones[0]) || xmb_zones[low].name != hash) return 0;
    rule = &xmb_rules[xmb_zones[low].rule];
    if (rule->std == rule->dst) return rule->std * 60L;
    (void)ttx_date_of(utc + rule->std * 60L, &year);
    start = ttx_change(year, rule->sm, rule->sw, rule->sd, rule->st) - rule->std * 60L;
    end = ttx_change(year, rule->em, rule->ew, rule->ed, rule->et) - rule->dst * 60L;
    summer = start < end ? utc >= start && utc < end : utc >= start || utc < end;
    return (summer ? rule->dst : rule->std) * 60L;
}

/* The Clock app's zone and its 12 or 24 hours, read when the card is there. */
static void ttx_read_clock(void) {
    char text[1024];
    long count;
    if (ttx_clock.known || !storage_ready) return;
    ttx_clock.known = 1;
    count = read_small_file(LIVE_STORAGE_ROOT "/.config/bird-apps/clock/clock.tsv", text,
                            sizeof(text));
    for (long at = 0; at < count;) {
        const char *line = text + at;
        if (string_starts_with(line, "zone\t")) {
            u32 n = 0U;
            while (n + 1U < sizeof(ttx_clock.zone) && line[5 + n] > ' ') {
                ttx_clock.zone[n] = line[5 + n];
                n++;
            }
            ttx_clock.zone[n] = 0;
        }
        if (string_starts_with(line, "hours\t12")) ttx_clock.twelve = 1;
        while (at < count && text[at] != '\n') at++;
        at++;
    }
}

/* The page's number: the root's place in the tree times a hundred (100 Play,
 * 200 Listen), then the row's place under it, then under that. */
static u32 ttx_number(u32 node) {
    u32 parent, place = 0U;
    if (!node) return 100U;
    parent = menu_parent(node);
    for (u32 i = 1U; i <= node && i < menu_node_count; i++)
        if (menu_parent(i) == parent) place++;
    if (place > 9U) place = 9U;
    if (!parent) return place * 100U;
    return ttx_number(parent) + (menu_parent(parent) ? place : place * 10U);
}

static void ttx_header(u32 number) {
    static const char days[] = "SUNMONTUEWEDTHUFRISAT";
    static const char months[] = "JANFEBMARAPRMAYJUNJULAUGSEPOCTNOVDEC";
    struct timespec now = {0, 0};
    char text[24];
    u32 length = 0U, year;
    if (number) {
        text[length++] = 'P';
        length = append_number(text, length, number);
        text[length] = 0;
        (void)ttx_text(0, 0, text, TTX_FG(TTX_WHITE), 4);
    } else {
        (void)ttx_text(0, 0, "P000", TTX_FG(TTX_WHITE), 4);
    }
    (void)ttx_text(0, 5, LOOK_SAYS("BIRDTEXT"), TTX_FG(TTX_YELLOW), 8);
    /* A teletext page has characters only, so the marks are words. */
    if (menu_marks & MARK_WIFI) (void)ttx_text(0, 20, "WIFI", TTX_FG(TTX_GREEN), 4);
    if (menu_marks & MARK_BLUETOOTH) (void)ttx_text(0, 25, "BT", TTX_FG(TTX_GREEN), 2);
    if (battery_percent >= 0 && battery_percent <= 100 && (bar_battery_percent() || bar_battery_icon())) {
        length = append_number(text, 0U, (u32)battery_percent);
        text[length++] = '%';
        text[length] = 0;
        (void)ttx_right(0, 19, text, TTX_FG(charging_state == 1 ? TTX_GREEN : TTX_WHITE));
    }
    (void)syscall6(113, 0 /* CLOCK_REALTIME */, (long)&now, 0, 0, 0, 0);
    struct ttx_date date = ttx_date_of((long)now.sec + ttx_offset((long)now.sec), &year);
    /* The weekday makes room for the marks. */
    length = 0U;
    if (!(menu_marks & (MARK_WIFI | MARK_BLUETOOTH))) {
        for (; length < 3U; length++) text[length] = days[date.weekday * 3U + length];
        text[length++] = ' ';
    }
    length = append_number(text, length, date.day);
    text[length++] = ' ';
    for (u32 i = 0U; i < 3U; i++) text[length++] = months[(date.month - 1U) * 3U + i];
    text[length] = 0;
    (void)ttx_right(0, 34, text, TTX_FG(TTX_CYAN));
    if (ttx_clock.twelve) date.hour = date.hour % 12U ? date.hour % 12U : 12U;
    length = append_number(text, 0U, date.hour);
    text[length++] = ':';
    if (date.minute < 10U) text[length++] = '0';
    length = append_number(text, length, date.minute);
    text[length] = 0;
    if (bar_clock()) (void)ttx_right(0, 40, text, TTX_FG(TTX_WHITE));
}

/* Each root has a colour of its own, as the sections of a text service had. */
static u32 ttx_section(void) {
    static const u8 colours[] = {TTX_BLUE, TTX_MAGENTA, TTX_RED, TTX_BLUE, TTX_MAGENTA,
                                 TTX_RED, TTX_BLUE, TTX_RED, TTX_MAGENTA};
    u32 node = view_node();
    while (node && menu_parent(node)) node = menu_parent(node);
    return node ? colours[(ttx_number(node) / 100U - 1U) % 9U] : TTX_BLUE;
}

static void ttx_banner(const char *title, const char *under) {
    u32 colour = ttx_section();
    ttx_fill(1, 2, 0, TTX_COLUMNS, colour);
    (void)ttx_text(1, 1, title, TTX_FG(TTX_YELLOW) | TTX_BG(colour) | TTX_TALL, 38);
    if (under) (void)ttx_text(3, 1, under, TTX_FG(TTX_CYAN), 38);
}

/* ---- the pages ---- */

/* One row of a list, double height. narrow: a picture stands to the right. */
static void ttx_entry(u32 index, int line, int narrow) {
    u32 item = item_on_row(index), style;
    const char *name = item_name(item), *value = 0;
    int lit = index == selection, end = TTX_COLUMNS - 1;
    int muted = view == VIEW_MENU && row_is_muted(index);
    u32 back = lit ? TTX_CYAN : TTX_BLACK;
    char label[64];
    if (!name) return;
    style = TTX_FG(lit ? TTX_BLACK : muted ? TTX_BLUE : TTX_WHITE) | TTX_BG(back) | TTX_TALL;
    if (lit) look_chosen(line * TTX_CELL_H, (line + 2) * TTX_CELL_H);
    if (lit) ttx_fill(line, 2, 0, narrow ? 22 : TTX_COLUMNS, back);
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        const struct menu_node *node = &menu_node[item & ITEM_INDEX];
        if ((node->kind == MENU_KIND_SETTING || node->kind == MENU_KIND_INFO)) {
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
        if (value) {
            u32 tone = TTX_FG(lit ? TTX_BLACK : TTX_GREEN) | TTX_BG(back) | TTX_TALL;
            int changes = lit && node->kind == MENU_KIND_SETTING;
            end = ttx_right(line, changes ? 38 : 39, value, tone);
            if (changes) {
                (void)ttx_text(line, end - 2, "<", tone, 1);
                (void)ttx_text(line, 38, ">", tone, 1);
                end -= 2;
            }
            end -= 1;
        } else if (view == VIEW_MENU && !muted) {
            char number[8];
            u32 length = append_number(number, 0U, ttx_number(item & ITEM_INDEX));
            number[length] = 0;
            end = ttx_right(line, 39, number,
                            TTX_FG(lit ? TTX_BLACK : TTX_YELLOW) | TTX_BG(back) | TTX_TALL) - 1;
        }
    }
    if (narrow && end > 21) end = 21;
    if (view == VIEW_ADD ? add_row_is_member(index)
                         : view != VIEW_FAVORITES && is_item_favorite(item)) {
        (void)ttx_text(line, end - 1, "*",
                       TTX_FG(lit ? TTX_BLACK : TTX_YELLOW) | TTX_BG(back) | TTX_TALL, 1);
        end -= 2;
    }
    (void)ttx_text(line, 1, name, style, end - 1);
    /* A name too long for its row goes on under the list, from where it was
     * cut. No scrolling: nothing wakes for it. */
    if (lit && ttx_length(name) > end - 1 && !language_byte(name[0]))
        (void)ttx_text(22, 1, name + (end - 3), TTX_FG(TTX_CYAN), 38);
}

static void ttx_list(int top, int narrow) {
    u32 count = current_count(), first = viewport_first(view, selection);
    if (!count) {
        if (view != VIEW_MENU)
            (void)ttx_text(top + 2, 1, menu_word[WORD_LOADING], TTX_FG(TTX_GREEN) | TTX_TALL, 38);
        return;
    }
    for (u32 i = 0U; i < MENU_PAGE_ROWS && first + i < count; i++)
        ttx_entry(first + i, top + (int)i * 2, narrow);
}

/* The front page: the bird, the name, and Home's rows. */
static void ttx_front(void) {
    u32 count = current_count();
    if (count <= 7U) {
        ttx_art(2, 3, ttx_bird, 12, TTX_FG(TTX_CYAN));
        ttx_art(2, 3, ttx_beak, 6, TTX_FG(TTX_YELLOW));
        /* Over the bird's own cells the eye stays open: the beak starts beside it. */
        ttx_art(6, 3, ttx_branch, 3, TTX_FG(TTX_GREEN));
        ttx_art(3, 19, ttx_logo, 5, TTX_FG(TTX_WHITE));
        ttx_fill(5, 1, 18, 18, TTX_BLUE);
        (void)ttx_text(5, 20, "PAGES FOR PLAY", TTX_FG(TTX_YELLOW) | TTX_BG(TTX_BLUE), 16);
        ttx_list(8, 0);
    } else {
        ttx_art(1, 12, ttx_logo, 5, TTX_FG(TTX_CYAN));
        ttx_list(4, 0);
    }
}

/* What was typed, four finds and the keys. */
static void ttx_search(void) {
    char text[SEARCH_MAX + 8U];
    u32 length = 0U;
    u32 first = selection == SEARCH_KEYS ? 0U : selection / SEARCH_ROWS * SEARCH_ROWS;
    while (length < search_length) text[length] = search_query[length], length++;
    text[length++] = '_';
    text[length] = 0;
    ttx_banner(menu_node[view_node()].label, 0);
    (void)ttx_text(4, 1, text, TTX_FG(TTX_GREEN) | TTX_TALL, 30);
    if (search_length) {
        if (search_count) {
            length = append_number(text, 0U, search_count);
            text[length] = 0;
            (void)ttx_right(4, 39, text, TTX_FG(TTX_CYAN));
        } else {
            (void)ttx_text(6, 1, menu_word[WORD_NO_MATCH], TTX_FG(TTX_CYAN), 38);
        }
    } else {
        (void)ttx_text(6, 1, menu_word[WORD_SEARCH_HINT], TTX_FG(TTX_CYAN), 38);
    }
    for (u32 i = 0U; i < SEARCH_ROWS && first + i < search_count; i++)
        ttx_entry(first + i, 7 + (int)i * 2, 0);
    for (u32 key = 0U; key < SEARCH_KEY_COUNT; key++) {
        int wide = key >= SEARCH_LETTERS, lit = selection == SEARCH_KEYS && key == search_key;
        int column = 2 + (int)search_key_column(key) * 4;
        int row = 15 + (int)search_key_row(key) * 2;
        u32 back = lit ? TTX_WHITE : TTX_BLACK;
        u32 style = TTX_FG(lit ? TTX_BLACK : TTX_YELLOW) | TTX_BG(back);
        char letter[2] = {(char)(key < 26U ? 'A' + key : '0' + key - 26U), 0};
        ttx_fill(row, 1, column - 1, wide ? 7 : 3, back);
        (void)ttx_text(row, column,
                       !wide ? letter : menu_word[key == SEARCH_KEY_SPACE ? WORD_SPACE : WORD_ERASE],
                       style, wide ? 6 : 1);
    }
}

/* A game's or a system's emulator and power. */
static void ttx_choices(void) {
    const char *note = choices_note();
    ttx_banner(menu_node[view_node()].label, item_name(choices.item));
    for (u32 row = 0U; row < CHOICES_ROWS; row++) {
        int top = 6 + (int)row * 6, lit = row == selection;
        int fixed = !row && !choices.emulators;
        u32 back = lit ? TTX_CYAN : TTX_BLACK;
        u32 style = TTX_FG(lit ? TTX_BLACK : fixed ? TTX_BLUE : TTX_WHITE) | TTX_BG(back) | TTX_TALL;
        (void)ttx_text(top, 1, menu_word[row ? WORD_POWER : WORD_EMULATOR], TTX_FG(TTX_YELLOW), 38);
        ttx_fill(top + 1, 2, 0, TTX_COLUMNS, back);
        (void)ttx_text(top + 1, 3, row ? choices_power_text() : choices_core_text(), style, 34);
        if (!fixed) {
            (void)ttx_text(top + 1, 1, "<", style, 1);
            (void)ttx_text(top + 1, 38, ">", style, 1);
        }
    }
    if (note) (void)ttx_text(18, 1, note, TTX_FG(TTX_GREEN), 38);
}

/* The four coloured links, on our buttons. */
/* The next link, after the one before. Returns where the one after it goes. */
static int ttx_link(int column, u32 colour, const char *button, const char *word) {
    u32 ink = colour == TTX_RED || colour == TTX_BLUE ? TTX_WHITE : TTX_BLACK;
    int end;
    if (column > TTX_COLUMNS - 5) return column;
    ttx_fill(23, 1, column, 3, colour);
    (void)ttx_text(23, column + 1, bird_key_ascii(button), TTX_FG(ink) | TTX_BG(colour), 1);
    end = ttx_text(23, column + 4, word, TTX_FG(colour), TTX_COLUMNS - column - 4);
    return end + 1;
}

static void ttx_footer(void) {
    const char *action = selected_action();
    int column = 0;
    if (pending_replacement == PENDING_REPLACEMENT_CONFIRM) {
        column = ttx_link(column, TTX_RED, "B", menu_word[WORD_KEEP]);
        (void)ttx_link(column, TTX_GREEN, "A", menu_word[WORD_REPLACE]);
    } else {
        if (view != VIEW_MENU || menu_page)
            column = ttx_link(column, TTX_RED, "B",
                              menu_word[view == VIEW_SEARCH && search_length &&
                                        selection == SEARCH_KEYS ? WORD_ERASE : WORD_BACK]);
        if (action) column = ttx_link(column, TTX_GREEN, "A", action);
        if (selected_can_be_favorite())
            column = ttx_link(column, TTX_YELLOW, "Y",
                              menu_word[view == VIEW_COLLECTIONS ? WORD_EDIT : WORD_ADD_TO]);
        if (random_scope() != RANDOM_NONE)
            (void)ttx_link(column, TTX_CYAN, "X", menu_word[WORD_RANDOM]);
    }
    if (pending_launch.kind != PENDING_LAUNCH_NONE) {
        const char *head = menu_word[pending_replacement == PENDING_REPLACEMENT_CONFIRM
                                         ? WORD_REPLACE : WORD_QUEUED];
        ttx_fill(22, 1, 0, TTX_COLUMNS, TTX_BLACK);
        int at = ttx_text(22, 1, head, TTX_FG(TTX_GREEN), 14);
        (void)ttx_text(22, at + 1, pending_launch_name(&pending_launch), TTX_FG(TTX_WHITE),
                       38 - at);
    } else {
        const char *note = selected_note();
        if (note) (void)ttx_text(22, 1, note, TTX_FG(TTX_GREEN), 38);
    }
}

/* How many pages a list has and which one this is, as 2/5, under the header. */
static void ttx_subpage(void) {
    char text[16];
    u32 count = current_count(), length;
    if (view == VIEW_SEARCH || view == VIEW_CHOICES || count <= MENU_PAGE_ROWS) return;
    length = append_number(text, 0U, viewport_first(view, selection) / MENU_PAGE_ROWS + 1U);
    text[length++] = '/';
    length = append_number(text, length, (count + MENU_PAGE_ROWS - 1U) / MENU_PAGE_ROWS);
    text[length] = 0;
    (void)ttx_right(3, 39, text, TTX_FG(TTX_WHITE));
}

/* The way here is worth a line only when it is longer than the title. */
static int ttx_has_parent(const char *path, u32 length) {
    for (u32 i = 0U; i < length; i++)
        if (path[i] == '/') return 1;
    return 0;
}

static void ttx_compose(void) {
    int front = view == VIEW_MENU && !menu_page;
    ttx_fill(0, TTX_ROWS, 0, TTX_COLUMNS, TTX_BLACK);
    if (front) {
        ttx_front();
    } else if (view == VIEW_SEARCH) {
        ttx_search();
    } else if (view == VIEW_CHOICES) {
        ttx_choices();
    } else {
        char path[64];
        int narrow = view_takes_pictures() && picture_width && picture_item == selected_game() &&
                     view != VIEW_ADD;
        u32 length = current_breadcrumb(path, sizeof(path));
        ttx_banner(view == VIEW_MENU ? menu_node[menu_page].label : current_sidebar_label(),
                   ttx_has_parent(path, length) ? path : 0);
        struct game_facts facts;
        int told = view != VIEW_ADD && look_facts(&facts);
        ttx_list(4, narrow || told);
        if (told) {
            /* A fact box beside the list, above the picture. */
            char when[32];
            raise_facts(&facts);
            (void)ttx_text(4, 23, facts.maker, TTX_FG(TTX_CYAN), 16);
            (void)ttx_text(6, 23, facts.genre, TTX_FG(TTX_YELLOW), 16);
            (void)ttx_text(8, 23, join_facts(when, sizeof(when), facts.year, "  ", facts.players),
                           TTX_FG(TTX_GREEN), 16);
        }
        if (narrow) {
            /* The cells the picture covers, numbered so a new one is drawn. */
            int columns = (int)(picture_width + TTX_CELL_W - 1U) / TTX_CELL_W;
            int rows = (int)(picture_height + TTX_CELL_H - 1U) / TTX_CELL_H;
            for (int y = 21 - rows; y < 21; y++)
                for (int x = 39 - columns; x < 39; x++)
                    ttx_put(y, x, TTX_PICTURE | (picture_item & (TTX_PICTURE - 1U)));
        }
        ttx_subpage();
    }
    ttx_footer();
    ttx_header(front ? 0U : ttx_number(view_node()));
}

static void ttx_claim(void) {
    if (ttx_ready) return;
    ttx_ready = 1U;
    for (u32 row = 0U; row < TTX_ROWS; row++)
        for (u32 column = 0U; column < TTX_COLUMNS; column++) ttx_seen[row][column] = 0xffffffffU;
}

/* The page again, after anything changed. 0: this framebuffer is not the
 * handheld's, and the plain menu draws itself. */
static int look_frame(void) {
    u32 id;
    if (!look_screen()) return 0;
    ttx_claim();
    ttx_read_clock();
    ttx_compose();
    /* A new page writes itself in. Anything that changes on it meanwhile, a
     * press above all, shows the whole page at once. */
    id = view | menu_page << 4 |
         (view == VIEW_GAMES ? active_system : view == VIEW_MEDIA_ENTRIES ? active_media_category
          : view == VIEW_MENU || view == VIEW_CHOICES ? 0U : media_section) << 12 |
         viewport_first(view, view == VIEW_SEARCH || view == VIEW_CHOICES ? 0U : selection) << 20;
    if (id != ttx_page_id && TTX_ROW_MS != 0U && look_may_animate()) {
        ttx_reveal = 1U;
        ttx_next_ms = boot_ms() + TTX_ROW_MS;
    } else {
        ttx_reveal = TTX_ROWS;
    }
    ttx_page_id = id;
    ttx_flush();
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* The whole frame follows at once when the buttons work, so there is nothing to
 * draw here then. Before that, the name on black. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ttx_claim();
    ttx_fill(0, TTX_ROWS, 0, TTX_COLUMNS, TTX_BLACK);
    (void)ttx_text(0, 5, LOOK_SAYS("BIRDTEXT"), TTX_FG(TTX_YELLOW), 8);
    ttx_flush();
    pending_render_invalid = 0U;
    return 1;
}

/* Every button does what it does in the plain menu. */
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static void look_input(void) {}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (ttx_reveal >= TTX_ROWS) return timeout_ms;
    wait = ttx_next_ms > now ? ttx_next_ms - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

/* The next rows of a page that is writing itself in. */
static void look_service(void) {
    u64 now = boot_ms();
    (void)look_hold_over(now); /* only later pages write in: nothing to redraw */
    if (ttx_reveal >= TTX_ROWS) return;
    if (now < ttx_next_ms) return;
    while (ttx_reveal < TTX_ROWS && ttx_next_ms <= now) {
        ttx_reveal++;
        ttx_next_ms += TTX_ROW_MS ? TTX_ROW_MS : 1U;
    }
    ttx_flush();
}

/* For counting a whole page's cost (tools/look/film.c). */
static void ttx_redraw(void) {
    ttx_ready = 0U;
    ttx_claim();
    ttx_reveal = TTX_ROWS;
    ttx_compose();
    ttx_flush();
}

/* ---- the panel on the Menu button (bird-quick.h) ---- */

static struct quick_rect look_panel_draw(const struct quick_view *v) {
    const struct { int x, y, w, h; } at = {6 * TTX_CELL_W, 4 * TTX_CELL_H, 28 * TTX_CELL_W, 16 * TTX_CELL_H};
    static u32 page[TTX_ROWS][TTX_COLUMNS];
    for (int row = 0; row < TTX_ROWS; row++)
        for (int col = 0; col < TTX_COLUMNS; col++) page[row][col] = ttx_want[row][col];
    ttx_fill(4, 16, 6, 28, TTX_BLACK);
    ttx_fill(4, 2, 6, 28, TTX_BLUE);
    ttx_fill(4, 16, 6, 1, TTX_BLUE);
    ttx_fill(4, 16, 33, 1, TTX_BLUE);
    ttx_fill(19, 1, 6, 28, TTX_BLUE);
    (void)ttx_text(4, 8, v->title, TTX_FG(TTX_YELLOW) | TTX_BG(TTX_BLUE) | TTX_TALL, 16);
    if (v->battery[0]) (void)ttx_right(5, 32, v->battery, TTX_FG(TTX_WHITE) | TTX_BG(TTX_BLUE));
    for (int i = 0; i < v->count; i++) {
        int row = (v->count > 5 ? 6 : 7) + i * 2, lit = i == v->at;
        u32 style = TTX_FG(lit ? TTX_BLACK : TTX_WHITE) | TTX_BG(lit ? TTX_CYAN : TTX_BLACK) | TTX_TALL;
        if (lit) ttx_fill(row, 2, 7, 26, TTX_CYAN);
        (void)ttx_text(row, 8, v->label[i], style, 18);
        if (i == v->light) {
            (void)ttx_right(row, 32, v->value, style);
            (void)ttx_text(row, 31 - ttx_length(v->value) - 1, "<", style, 1);
            (void)ttx_text(row, 32, ">", style, 1);
        }
    }
    (void)ttx_text(18, 8, "A", TTX_FG(TTX_RED), 1);
    (void)ttx_text(18, 10, v->open, TTX_FG(TTX_WHITE), 9);
    (void)ttx_text(18, 20, "B", TTX_FG(TTX_GREEN), 1);
    (void)ttx_text(18, 22, v->back, TTX_FG(TTX_WHITE), 9);
    for (int row = 4; row < 20; row++)
        for (int col = 6; col < 34; col++) ttx_draw_cell(row, col, ttx_want[row][col]);
    for (int row = 0; row < TTX_ROWS; row++)
        for (int col = 0; col < TTX_COLUMNS; col++) ttx_want[row][col] = page[row][col];
    return (struct quick_rect){at.x, at.y, at.x + at.w, at.y + at.h};
}
