/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The three plain layouts the owner asked for on 2026-12-26, each with what
 * Home holds in front and the roots in a small dock under it:
 *   BASICS 1  Bunting: a grid of rounded covers
 *   BASICS 2  Wagtail: one row of large tiles under the day and time
 *   BASICS 3  Sparrow: a wall of small console drawings beside box art
 * Any Home works: games, consoles or the nine roots (docs/MENU.md, Home style).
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
#include "../flock/kit.h"

#define BS_SLOTS 24U
#define BS_PIX 152
static struct { u32 item, stamp; u8 there; u32 pixel[BS_PIX * BS_PIX]; } bs_slot[BS_SLOTS];
static u32 bs_stamp, bs_large[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
/* What the last frame wanted a picture for and did not have. */
static u32 bs_want = ITEM_NONE;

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

static u32 bs_hue(const char *name) {
    static const u32 hues[] = {0x3b6fd4U, 0xc0455cU, 0x2f9c74U, 0x8a55c9U,
                               0xd07a2cU, 0x2a93a8U, 0x5a62b8U, 0xa8506fU};
    u32 hash = 2166136261U;
    for (; *name; name++) hash = (hash ^ (u8)*name) * 16777619U;
    return hues[hash % 8U];
}

/* ---- our own console drawings, `s` wide, middle at (cx,cy) ---- */

static void bs_box(int cx, int cy, int w, int h, int r, u32 tone) {
    ink_box(cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, r, tone);
}

static void bs_cross(int x, int y, int a, u32 tone) {
    ink_fill(x - a, y - a / 3, x + a, y + a / 3 + 1, tone, 256U);
    ink_fill(x - a / 3, y - a, x + a / 3 + 1, y + a, tone, 256U);
}

static void bs_dots(int x, int y, int a) {
    ink_disc((float)(x - a), (float)y, (float)a * .45f, 0xe05a5aU);
    ink_disc((float)(x + a), (float)y, (float)a * .45f, 0x58b368U);
    ink_disc((float)x, (float)(y - a), (float)a * .45f, 0x4f8cffU);
    ink_disc((float)x, (float)(y + a), (float)a * .45f, 0xe5b93cU);
}

static int bs_named(const char *name, const char *is) {
    while (*is && *name == *is) name++, is++;
    return !*is && !*name;
}

static void bs_console(const char *name, int cx, int cy, int s) {
    const u32 body = 0xe9eaf0U, dark = 0x343a4cU, glass = 0x86c6b0U;
    int u = s / 16 ? s / 16 : 1;
    if (bs_named(name, "GAME BOY") || bs_named(name, "GAME BOY COLOR") ||
        bs_named(name, "SUPER GAME BOY")) { /* upright handheld */
        u32 shell = bs_named(name, "GAME BOY COLOR") ? 0x8a55c9U : body;
        bs_box(cx, cy, 10 * u, 16 * u, 2 * u, shell);
        bs_box(cx, cy - 4 * u, 8 * u, 6 * u, u, dark);
        bs_box(cx, cy - 4 * u, 6 * u, 4 * u, 0, glass);
        bs_cross(cx - 2 * u, cy + 3 * u, 3 * u / 2, dark);
        ink_disc((float)(cx + 3 * u), (float)(cy + 2 * u), (float)u, 0xc0455cU);
        ink_disc((float)(cx + u), (float)(cy + 4 * u), (float)u, 0xc0455cU);
    } else if (bs_named(name, "NINTENDO DS")) { /* two screens */
        u32 shell = body;
        bs_box(cx, cy - 4 * u, 14 * u, 7 * u, u, shell);
        bs_box(cx, cy - 4 * u, 8 * u, 5 * u, 0, dark);
        bs_box(cx, cy + 4 * u, 14 * u, 7 * u, u, shell);
        bs_box(cx, cy + 4 * u, 6 * u, 5 * u, 0, dark);
        bs_cross(cx - 5 * u, cy + 4 * u, u, dark);
        bs_dots(cx + 5 * u, cy + 4 * u, u);
    } else if (bs_named(name, "GAME BOY ADVANCE") || bs_named(name, "PSP") ||
               bs_named(name, "GAME GEAR") || bs_named(name, "ATARI LYNX") ||
               bs_named(name, "NEO GEO POCKET") || bs_named(name, "WONDERSWAN")) {
        u32 shell = bs_named(name, "GAME BOY ADVANCE") ? 0x6a5acdU : dark; /* wide handheld */
        bs_box(cx, cy, 16 * u, 9 * u, 3 * u, shell);
        bs_box(cx, cy, 8 * u, 7 * u, u, 0x171a22U);
        bs_box(cx, cy, 6 * u, 5 * u, 0, glass);
        bs_cross(cx - 6 * u, cy, 3 * u / 2, body);
        bs_dots(cx + 6 * u, cy, u);
    } else if (bs_named(name, "PLAYSTATION")) { /* pad with grips */
        bs_box(cx - 5 * u, cy + 2 * u, 5 * u, 10 * u, 5 * u / 2, 0xb9bcc6U);
        bs_box(cx + 5 * u, cy + 2 * u, 5 * u, 10 * u, 5 * u / 2, 0xb9bcc6U);
        bs_box(cx, cy - u, 14 * u, 7 * u, 3 * u, 0xb9bcc6U);
        bs_cross(cx - 4 * u, cy - u, 3 * u / 2, dark);
        bs_dots(cx + 4 * u, cy - u, u);
    } else if (bs_named(name, "DREAMCAST")) {
        bs_box(cx, cy, 14 * u, 13 * u, 6 * u, body);
        bs_box(cx, cy - 2 * u, 6 * u, 5 * u, u, dark);
        bs_box(cx, cy - 2 * u, 4 * u, 3 * u, 0, glass);
        bs_cross(cx - 4 * u, cy + 3 * u, u, dark);
        bs_dots(cx + 4 * u, cy + 3 * u, u);
    } else if (bs_named(name, "NINTENDO 64")) {
        bs_box(cx - 5 * u, cy + 2 * u, 4 * u, 9 * u, 2 * u, 0x8d91a0U);
        bs_box(cx, cy + 3 * u, 4 * u, 11 * u, 2 * u, 0x8d91a0U);
        bs_box(cx + 5 * u, cy + 2 * u, 4 * u, 9 * u, 2 * u, 0x8d91a0U);
        bs_box(cx, cy - u, 15 * u, 6 * u, 3 * u, 0x8d91a0U);
        bs_cross(cx - 5 * u, cy - u, u, dark);
        ink_disc((float)cx, (float)(cy + u), (float)u, dark);
        bs_dots(cx + 5 * u, cy - u, u);
    } else if (bs_named(name, "MEGA DRIVE") || bs_named(name, "MASTER SYSTEM") ||
               bs_named(name, "SEGA CD") || bs_named(name, "SEGA 32X")) {
        bs_box(cx, cy, 16 * u, 9 * u, 4 * u, 0x262a36U);
        bs_cross(cx - 4 * u, cy, 2 * u, body);
        for (int i = 0; i < 3; i++)
            ink_disc((float)(cx + (2 + 2 * i) * u), (float)(cy + (1 - i) * u), (float)u, 0xc0455cU);
    } else if (bs_named(name, "SNES")) {
        bs_box(cx, cy, 16 * u, 8 * u, 4 * u, body);
        bs_cross(cx - 4 * u, cy, 2 * u, dark);
        bs_dots(cx + 4 * u, cy, 3 * u / 2);
    } else { /* a plain square pad: the older boxes */
        bs_box(cx, cy, 16 * u, 8 * u, u, 0xc9c4b8U);
        bs_box(cx, cy, 14 * u, 6 * u, 0, dark);
        bs_cross(cx - 4 * u, cy, 2 * u, body);
        ink_disc((float)(cx + 2 * u), (float)(cy + u), (float)u, 0xc0455cU);
        ink_disc((float)(cx + 5 * u), (float)(cy + u), (float)u, 0xc0455cU);
    }
}

/* ---- pictures, read when no press waits ---- */

static int bs_find(u32 item) {
    for (u32 i = 0U; i < BS_SLOTS; i++)
        if (bs_slot[i].item == item + 1U) return (int)i;
    return -1;
}

static int lk_idle_wanted(void) {
    return bs_want != ITEM_NONE && pictures_installed && !saver && !menu_dim_level;
}

static void lk_idle(void) {
    u32 item = bs_want, old = 0U, w = 0U, h = 0U;
    bs_want = ITEM_NONE;
    for (u32 i = 1U; i < BS_SLOTS; i++)
        if (bs_slot[i].stamp < bs_slot[old].stamp) old = i;
    bs_slot[old].item = item + 1U;
    bs_slot[old].stamp = ++bs_stamp;
    bs_slot[old].there = 0U;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 4U || h < 4U) return;
    art_draw(bs_large, w, picture_blocks, w, h);
    u32 side = w < h ? w : h;
    for (u32 y = 0U; y < BS_PIX; y++)
        for (u32 x = 0U; x < BS_PIX; x++)
            bs_slot[old].pixel[y * BS_PIX + x] =
                bs_large[((h - side) / 2U + y * side / BS_PIX) * w + (w - side) / 2U +
                         x * side / BS_PIX];
    bs_slot[old].there = 1U;
}

/* A square picture with round corners. 0: none yet, or none at all. */
static int bs_art(u32 item, int x0, int y0, int size, int r) {
    if (item >= ITEM_MEDIA) return 0;
    int at = bs_find(item);
    if (at < 0) {
        if (bs_want == ITEM_NONE) bs_want = item;
        return 0;
    }
    bs_slot[at].stamp = ++bs_stamp;
    if (!bs_slot[at].there) return 0;
    for (int y = 0; y < size; y++) {
        int d = y < r ? r - y : size - 1 - y < r ? y - (size - 1 - r) : 0, in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        if (y0 + y < ink_top || y0 + y >= ink_end) continue;
        const u32 *from = bs_slot[at].pixel + y * BS_PIX / size * BS_PIX;
        for (int x = in; x < size - in; x++)
            if (x0 + x >= 0 && x0 + x < ink_w)
                ink_to[(y0 + y) * ink_w + x0 + x] = from[x * BS_PIX / size];
    }
    return 1;
}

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
    fk_gradient(0, 0, FW, FH, 0x1b6e93U, 0x0c3550U);
    for (int k = 1; k < 4; k++) fk_ring(470, 200, 90 + k * 62, 3, 0x2f82a5U,
                                        ink_to[200 * FW + 470]);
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
    int size = dock ? 100 : 112, gap = 36, x0 = (FW - 4 * size - 3 * gap) / 2;
    u32 at = s->sel < front ? s->sel : 0U, first = at / BS_PAGE * BS_PAGE;
    bs_name(s->sel, name, sizeof(name));
    (void)ink_status(FW - 20, 22, INK_TEXT);
    (void)ink_text(&ink_mid, 24, 22, name, INK_TEXT, 440);
    for (u32 i = first; i < front && i < first + BS_PAGE; i++) {
        int x = x0 + (int)((i - first) % 4U) * (size + gap);
        int y = 48 + (int)((i - first) / 4U) * (size + 12);
        if (i == s->sel)
            ink_box(x - 6, y - 6, x + size + 6, y + size + 6, size / 7 + 6, 0x6fa8ffU);
        bs_tile(i, x, y, size, 0);
    }
    bs_dock(s, front, FW / 2, 412);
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
        int i = at + k;
        if (i < 0 || i >= (int)front) continue;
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
#define BS_COLUMNS 4U
#define BS_PAGE 12U
static void bs_main(const struct fk *s, u32 front) {
    char name[96];
    u32 at = s->sel < front ? s->sel : 0U, first = at / BS_PAGE * BS_PAGE;
    /* Box art of the last three games played. */
    u32 shown = 0U;
    for (u32 i = 0U; i < recent_shown() && shown < 3U; i++) {
        u32 item = recent_items[i];
        if (item >= ITEM_MEDIA) continue;
        int y = 14 + (int)shown++ * 140;
        if (!bs_art(item, 16, y, 128, 8)) ink_box(16, y, 144, y + 128, 8, 0x1a5576U);
    }
    bs_name(s->sel, name, sizeof(name));
    (void)ink_status(FW - 16, 22, INK_TEXT);
    (void)ink_text(&ink_mid, 176, 22, name, INK_TEXT, 330);
    for (u32 i = first; i < front && i < first + BS_PAGE; i++) {
        int x = 176 + (int)((i - first) % 4U) * 132, y = 46 + (int)((i - first) / 4U) * 108;
        if (i == s->sel) ink_box(x + 8, y, x + 124, y + 104, 20, 0x54b6dcU);
        bs_tile(i, x + 18, y + 4, 96, 1);
    }
    bs_dock(s, front, 430, 408);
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
