/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The three plain layouts the owner asked for on 2026-12-26, each with what
 * Home holds in front and the roots in a small dock under it:
 *   BASICS 1  Bunting: a grid of rounded covers
 *   BASICS 2  Wagtail: one row of large tiles under the day and time
 *   BASICS 3  Sparrow: a wall of small console drawings beside box art
 * Home is the games on Bunting and the consoles on the other two until the
 * person says otherwise; any of those and the nine
 * roots work too (docs/MENU.md, Home style).
 * The console drawings are our own plain shapes, no maker's mark. */
#define INK_PAPER 0x11131aU
#define INK_TEXT 0xf4f5f8U
#define INK_SOFT 0x9aa1b2U
#define INK_BACK 0x1d2130U
#define INK_HUE 0x4f8cffU
#define LK_MS 110U
#define LK_RADIUS 12
#define LK_IDLE
#define LK_OWN_MOVES
#if BASICS == 3
#define BS_FINE
#endif
#include "../flock/kit.h"

#include "../flock/thumbs.h"

static int bs_is_root(u32 item) {
    u32 node = item & ITEM_INDEX;
    return item >= ITEM_NODE && item < ITEM_SYSTEM && node && node <= MENU_ROOTS;
}

/* Rows in front; those behind them are the dock. All of them where there is no
 * dock: another page, or a Home of roots only. */
static u32 bs_front(void) {
    u32 count = current_count(), front = count;
    if (view != VIEW_MENU || menu_page) return count;
    while (front && bs_is_root(item_on_row(front - 1U))) front--;
    return front ? front : count;
}

/* Settings and words read as rows; things to pick from are tiles. */
static int bs_as_list(void) {
    if (view == VIEW_MENU) return menu_page != 0U;
    if (view == VIEW_GAMES || view == VIEW_SYSTEMS || view == VIEW_FAVORITES ||
        view == VIEW_RECENT)
        return 0;
    return 1;
}

#include "../flock/consoles.h"

#if BASICS == 2
/* What a console tile says, in our own letters. */
static void bs_short(const char *name, char *out) {
    static const char *const known[][2] = {
        {"NES FAMICOM", "NES"}, {"GAME BOY", "GB"}, {"GAME BOY COLOR", "GBC"},
        {"GAME BOY ADVANCE", "GBA"}, {"MEGA DRIVE", "MD"}, {"PLAYSTATION", "PS1"},
        {"NINTENDO 64", "N64"}, {"NINTENDO DS", "DS"}, {"DREAMCAST", "DC"}, {"SNES", "SNES"}};
    u32 n = 0U;
    for (u32 i = 0U; i < sizeof(known) / sizeof(known[0]); i++)
        if (bs_named(name, known[i][0])) {
            for (; known[i][1][n]; n++) out[n] = known[i][1][n];
            out[n] = 0;
            return;
        }
    for (; name[n] && name[n] != ' ' && n < 6U; n++) out[n] = name[n];
    out[n] = 0;
}

/* The short name twice as large: the letters drawn aside, then scaled. */
static void bs_large_text(int cx, int cy, const char *text, u32 tone) {
    static u32 aside[96 * 36];
    static u8 mask[96 * 36];
    u32 *to = ink_to;
    int w = ink_w, h = ink_h, top = ink_top, end = ink_end;
    ink_to = aside, ink_w = 96, ink_h = 36, ink_top = 0, ink_end = 36;
    ink_fill(0, 0, 96, 36, 0x000000U, 256U);
    (void)fk_text_c(&ink_big, 48, 18, text, 0xffffffU, 94);
    ink_to = to, ink_w = w, ink_h = h, ink_top = top, ink_end = end;
    for (int i = 0; i < 96 * 36; i++) mask[i] = (u8)(aside[i] & 255U);
    ink_mask(cx - 96, cy - 36, mask, 96, 36, 192, 72, tone, 256U);
}

static void bs_system_tile(u32 system, int x, int y, int size, int r) {
    const char *name = catalog_system_name(system);
    u32 hue = bs_hue(name);
    char code[8];
    bs_tint = hue, bs_share = 150U;
    if (!catalog_system_entry_count(system) ||
        !bs_art(catalog_system_first(system), x, y, size, r))
        ink_box(x, y, x + size, y + size, r, hue);
    bs_share = 0U;
    bs_short(name, code);
    bs_large_text(x + size / 2 + 3, y + size / 2 + 3, code, 0x10131cU);
    bs_large_text(x + size / 2, y + size / 2, code, 0xffffffU);
}
#endif

/* One row of the menu as a square: its picture, its console or its sign.
 * bare: no box behind a console (the wall). */
static void bs_tile(u32 row, int x, int y, int size, int bare) {
    u32 item = item_on_row(row);
    char words[96];
    const char *title = ink_item_title(item, words, sizeof(words));
    int r = size / 7, cx = x + size / 2, cy = y + size / 2;
    if (tile_is_empty(row)) { /* the card has yet to say what stands here */
        ink_box(x, y, x + size, y + size, r, 0x2a3042U);
    } else if (item < ITEM_MEDIA) {
        if (bs_art(item, x, y, size, r)) return;
        ink_box(x, y, x + size, y + size, r, bs_hue(title));
        /* A made cover: the console it is for, and the name under it. */
        bs_console(catalog_system_name(catalog_entry_system(item)), cx, y + size * 2 / 5, size / 2);
        (void)fk_text_c(&ink_small, cx, y + size - 18, title, INK_TEXT, size - 12);
    } else if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
#if BASICS == 2
        (void)bare;
        bs_system_tile(item & ITEM_INDEX, x, y, size, r);
        return;
#endif
        const char *code = catalog_system_name(item & ITEM_INDEX);
        if (!bare) ink_box(x, y, x + size, y + size, r, bs_hue(code));
        bs_console(code, cx, cy, size * (bare ? 7 : 6) / 8);
    } else {
        if (!bare) ink_box(x, y, x + size, y + size, r, 0x2a3042U);
        ink_icon(cx, cy, ink_item_icon(item), size * 5 / 9, INK_TEXT);
    }
}

static void bs_name(u32 row, char *out, u32 size) {
    char words[96];
    const char *title = ink_item_title(item_on_row(row), words, sizeof(words));
    u32 n = 0U;
    while (title[n] && n + 1U < size) out[n] = title[n], n++;
    out[n] = 0;
}

static void bs_back(void) {
#if BASICS == 1
    fk_gradient(0, 0, FW, FH, 0x0d0f16U, 0x1a2236U);
#elif BASICS == 2
    fk_gradient(0, 0, FW, FH, 0x6d74a8U, 0x2a2f52U);
    for (int k = 0; k < 3; k++) /* slow hills behind the row */
        for (int x = 0; x < FW; x++) {
            int top = 250 + k * 46 + (fk_sin(x * 70 + k * 19000) * 30 >> 15);
            ink_fill(x, top, x + 1, FH, 0xffffffU, 14U);
        }
#else
    fk_gradient(0, 0, FW, FH, 0x2389acU, 0x0a2740U);
    for (int k = 1; k < 5; k++) fk_ring(470, 190, 60 + k * 66, 3, 0x3a9ec0U,
                                        ink_to[190 * FW + 470]);
    /* A floor running off into the distance, and lines of light over it. */
    for (int k = 0, y = 300; y < FH; k++, y += 6 + k * 5) ink_fill(0, y, FW, y + 1, 0x8fe3ffU, 46U);
    for (int k = -8; k <= 8; k++)
        for (int y = 300; y < FH; y++) {
            int x = 430 + k * (y - 240) * 2 / 3;
            ink_fill(x, y, x + 1, y + 1, 0x8fe3ffU, 40U);
        }
    ink_fill(150, 118, FW, 120, 0xbff0ffU, 34U), ink_fill(150, 236, FW, 238, 0xbff0ffU, 34U);
#endif
}

static void bs_dock(const struct fk *s, u32 front, int middle, int y) {
    u32 n = s->count - front;
    if (!n) return;
    int step = 62, x = middle - (int)n * step / 2;
    ink_box(x - 10, y - 24, x + (int)n * step + 10, y + 24, 16, 0x0b0d13U);
    for (u32 i = 0U; i < n; i++) {
        int cx = x + (int)i * step + step / 2;
        if (front + i == s->sel) ink_box(cx - 25, y - 20, cx + 25, y + 20, 11, INK_HUE);
        ink_icon(cx, y, ink_item_icon(item_on_row(front + i)), 28, INK_TEXT);
    }
}

static void bs_list(const struct fk *s) {
    struct fk_row row;
    char words[96];
    u32 first = s->sel > 4U ? s->sel - 4U : 0U;
    if (s->count > 9U && first > s->count - 9U) first = s->count - 9U;
    if (s->count <= 9U) first = 0U;
    const char *head = ink_place(s->root, words, sizeof(words));
    (void)ink_text(&ink_mid, 32, 30, head, INK_TEXT, 460);
    (void)ink_status(FW - 24, 30, INK_TEXT);
    for (u32 i = 0U; i < 9U && first + i < s->count; i++) {
        int y = 78 + (int)i * 40, lit = first + i == s->sel;
        if (!fk_row(first + i, &row)) continue;
        if (lit) ink_box(20, y - 19, FW - 20, y + 19, 12, INK_HUE);
        ink_icon(46, y, row.icon, 22, INK_TEXT);
        int right = FW - 36;
        if (row.value[0]) right = fk_text_r(&ink_small, right, y, row.value, INK_TEXT, 240) - 12;
        (void)ink_text(&ink_mid, 72, y, row.name, row.muted ? INK_SOFT : INK_TEXT, right - 72);
    }
}

#if BASICS == 1
#define BS_COLUMNS 4U
#define BS_PAGE 12U
static void bs_main(const struct fk *s, u32 front) {
    char name[96];
    int dock = front < s->count;
    int size = dock ? 116 : 122, gap = 34, x0 = (FW - 4 * size - 3 * gap) / 2;
    u32 at = s->sel < front ? s->sel : 0U, first = at / BS_PAGE * BS_PAGE;
    bs_name(s->sel, name, sizeof(name));
    (void)ink_status(FW - 16, 18, INK_TEXT);
    (void)ink_text(&ink_small, 16, 18, name, INK_TEXT, 440);
    for (u32 i = first; i < front && i < first + BS_PAGE; i++) {
        int x = x0 + (int)((i - first) % 4U) * (size + gap);
        int y = 34 + (int)((i - first) / 4U) * (size + 8);
        if (i == s->sel) { /* a glow round the chosen one */
            u32 back = ink_to[(y + size / 2) * FW + x - 16];
            for (int k = 4; k > 0; k--)
                ink_box(x - 3 * k, y - 3 * k, x + size + 3 * k, y + size + 3 * k, size / 7 + 3 * k,
                        k == 1 ? 0xbfe0ffU : ink_mix(back, 0x4f9dffU, (u32)(5 - k) * 56U));
        }
        bs_tile(i, x, y, size, 0);
    }
    bs_dock(s, front, FW / 2, 420);
}
#elif BASICS == 2
#define BS_COLUMNS 1U
static void bs_main(const struct fk *s, u32 front) {
    static const char days[][10] = {"THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY",
                                    "MONDAY", "TUESDAY", "WEDNESDAY"};
    static const char months[][4] = {"JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                                     "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"};
    char line[48], name[96];
    struct ink_date now = ink_now();
    u32 n = 0U, hour = now.hour;
    (void)fk_text_c(&ink_big, FW / 2, 38,
                    days[ink_days((long)now.year, (long)now.month, (long)now.day) % 7], INK_TEXT, 500);
    n = append_number(line, n, now.day);
    line[n++] = ' ';
    for (u32 i = 0U; i < 3U; i++) line[n++] = months[now.month - 1U][i];
    line[n++] = ' ', line[n++] = ' ';
    if (ink_clock.twelve) hour = hour % 12U ? hour % 12U : 12U;
    n = append_number(line, n, hour);
    line[n++] = ':';
    if (now.minute < 10U) line[n++] = '0';
    n = append_number(line, n, now.minute);
    line[n] = 0;
    (void)fk_text_c(&ink_small, FW / 2, 70, line, INK_TEXT, 300);
    (void)ink_status(FW - 16, 20, INK_TEXT);
    int at = s->sel < front ? (int)s->sel : 0, step = 168, size = 150;
    int slide = s->sel < front ? s->off * step / 256 : 0;
    for (int k = -3; k <= 3; k++) {
        int i = at + k, n = (int)front;
        if (n >= 5) i = (i % n + n) % n; /* the row goes round */
        else if (i < 0 || i >= n) continue;
        int x = FW / 2 - size / 2 + k * step + slide, y = 156;
        if (!k && s->sel < front)
            ink_box(x - 6, y - 6, x + size + 6, y + size + 6, size / 7 + 6, 0x8fd8ffU);
        bs_tile((u32)i, x, y, size, 0);
    }
    {
        bs_name(s->sel, name, sizeof(name));
        int wide = ink_width(&ink_mid, name);
        if (wide > 420) wide = 420;
        ink_box((FW - wide) / 2 - 16, 102, (FW + wide) / 2 + 16, 140, 10, 0x1d4a73U);
        (void)fk_text_c(&ink_mid, FW / 2, 121, name, INK_TEXT, 424);
    }
    bs_dock(s, front, FW / 2, 390);
}
#else
#define BS_COLUMNS 3U
#define BS_PAGE 9U
/* A cover down the side, its right edge cut at a slant. */
static void bs_slant(u32 item, int x, int y, int size) {
    static u32 behind[132 * 132];
    for (int r = 0; r < size; r++)
        for (int c = 0; c < size; c++) behind[r * size + c] = ink_to[(y + r) * FW + x + c];
    if (!bs_art(item, x, y, size, 6)) ink_box(x, y, x + size, y + size, 6, 0x1a5576U);
    for (int r = 0; r < size; r++) {
        int edge = size - r * 30 / size;
        for (int c = edge; c < size; c++) ink_to[(y + r) * FW + x + c] = behind[r * size + c];
        for (int c = edge - 3; c < edge; c++) ink_to[(y + r) * FW + x + c] = 0xff9fe6ffU;
    }
}

static void bs_main(const struct fk *s, u32 front) {
    char name[96];
    u32 at = s->sel < front ? s->sel : 0U, first = at / BS_PAGE * BS_PAGE;
    /* Box art of the last three games played. */
    u32 shown = 0U;
    for (u32 i = 0U; i < recent_shown() && shown < 3U; i++) {
        u32 item = recent_items[i];
        if (item >= ITEM_MEDIA) continue;
        bs_slant(item, 0, 10 + (int)shown++ * 144, 132);
    }
    bs_name(s->sel, name, sizeof(name));
    (void)ink_status(FW - 16, 22, INK_TEXT);
    (void)ink_text(&ink_mid, 168, 22, name, INK_TEXT, 340);
    for (u32 i = first; i < front && i < first + BS_PAGE; i++) {
        int x = 156 + (int)((i - first) % 3U) * 184, y = 40 + (int)((i - first) / 3U) * 118;
        if (i == s->sel) {
            ink_box(x + 2, y + 1, x + 178, y + 117, 24, 0x9fe6ffU);
            ink_box(x + 5, y + 4, x + 175, y + 114, 21, 0x1f7096U);
        }
        u32 item = item_on_row(i);
        if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) bs_tile(i, x + 24, y - 8, 132, 1);
        else bs_tile(i, x + 38, y + 7, 104, 1);
    }
    bs_dock(s, front, 430, 418);
}
#endif

static void lk_draw(const struct fk *s) {
    bs_want = ITEM_NONE;
    if (bs_as_list()) {
        ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
        bs_list(s);
        return;
    }
    bs_back();
    bs_main(s, bs_front());
}

static void lk_start(void) { bs_back(); }

static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), at = selection, to = at;
    if (!look_screen() || !count || view == VIEW_ADD || view == VIEW_CHOICES ||
        view == VIEW_SEARCH || bs_as_list())
        return 0;
    u32 front = bs_front(), dock = count - front, cols = BS_COLUMNS;
    int up = code == BTN_DPAD_UP, down = code == BTN_DPAD_DOWN;
    if (!up && !down && code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT) return 0;
    if (at >= front) { /* in the dock */
        if (up || down) to = up ? front - 1U : 0U;
        else if (code == BTN_DPAD_LEFT) to = at > front ? at - 1U : count - 1U;
        else to = at + 1U < count ? at + 1U : front;
    } else if (code == BTN_DPAD_LEFT) to = at ? at - 1U : front - 1U;
    else if (code == BTN_DPAD_RIGHT) to = at + 1U < front ? at + 1U : 0U;
    else if (cols == 1U) to = dock ? front : at;
    else if (up) {
        if (at >= cols) to = at - cols;
        else if (dock) to = front;
    } else {
        if (at + cols < front) to = at + cols;
        else if (at / cols < (front - 1U) / cols) to = front - 1U;
        else to = dock ? front : at % cols;
    }
    *direction = to > at ? 1 : to < at ? -1 : 0;
    *steps = to > at ? to - at : at - to;
    return 1;
}
