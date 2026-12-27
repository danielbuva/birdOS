/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The three plain layouts the owner asked for on 2026-12-26, each with what
 * Home holds in front and the roots in a small dock under it:
 *   BASICS 1  Bunting: a grid of rounded covers
 *   BASICS 2  Wagtail: one row of large tiles under the day and time
 *   BASICS 3  Sparrow: a wall of small console drawings beside box art
 * Home is the games on Bunting and the consoles on the other two until the
 * person says otherwise; any of those and the nine
 * roots work too (docs/MENU.md, Home style).
 * Select changes between the layout's own view and a list, on every page that
 * has the tiles. The console drawings are our own (kit/sprites.h), no maker's
 * mark. */
/* The three layouts' color themes, look_theme (bird-look-theme.h). Every color
 * of our own goes through BT, which trades its channels: 0 as drawn, 1 rose
 * (red takes blue's place), 2 green (green takes it). Greys stay grey; covers
 * and console art keep their own colors. */
static inline u32 bs_toned(u32 c) {
    u32 r = c >> 16 & 255U, g = c >> 8 & 255U, b = c & 255U;
    return look_theme == 1U ? b << 16 | r << 8 | g
           : look_theme == 2U ? g << 16 | b << 8 | r : c;
}
#define BT(c) bs_toned(c)
#define INK_PAPER BT(0x11131aU)
#define INK_TEXT BT(0xf4f5f8U)
#define INK_SOFT BT(0x9aa1b2U)
#define INK_BACK BT(0x1d2130U)
#define INK_HUE BT(0x4f8cffU)
#define LK_MS 110U
#define LK_RADIUS 12
#define LK_IDLE
#define LK_OWN_MOVES
#define LK_OWN_PRESS
#define THUMBS_WHOLE /* a box keeps its title */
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

/* Select: the pages with tiles shown as a list. */
#define bs_listed look_view
#if BASICS == 1
static u8 bs_hint_covered; /* this frame drew a title in the Select pill */
#endif

/* Settings and words read as rows; things to pick from are tiles. */
static int bs_words(void) {
    if (view == VIEW_MENU) return menu_page != 0U;
    if (view == VIEW_GAMES || view == VIEW_SYSTEMS || view == VIEW_FAVORITES ||
        view == VIEW_RECENT)
        return 0;
    return 1;
}

#include "../flock/consoles.h"
#include "../kit/polish.h"
#include "../kit/sprites.h"

static int bs_as_list(void) { return bs_words() || bs_listed; }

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
    static u8 mask[96 * 36], big[192 * 72] __attribute__((aligned(8)));
    static char made[16]; /* the letters now in `big`: drawn five times over */
    u32 same = 0U;
    while (same < sizeof(made) - 1U && text[same] && text[same] == made[same]) same++;
    if (!same || text[same] || made[same]) {
        u32 *to = ink_to;
        int w = ink_w, h = ink_h, top = ink_top, end = ink_end;
        ink_to = aside, ink_w = 96, ink_h = 36, ink_top = 0, ink_end = 36;
        ink_fill(0, 0, 96, 36, BT(0x000000U), 256U);
        (void)fk_text_c(&ink_big, 48, 18, text, BT(0xffffffU), 94);
        ink_to = to, ink_w = w, ink_h = h, ink_top = top, ink_end = end;
        for (int i = 0; i < 96 * 36; i++) mask[i] = (u8)(aside[i] & 255U);
        pl_grow(big, mask, 96, 36, 192, 72);
        for (same = 0U; same < sizeof(made) - 1U && text[same]; same++) made[same] = text[same];
        made[same] = 0;
    }
    ink_mask(cx - 96, cy - 36, big, 192, 72, 192, 72, tone, 256U);
}

static void bs_system_tile(u32 system, int x, int y, int size, int r) {
    const char *name = catalog_system_name(system);
    u32 hue = bs_hue(name);
    char code[8];
    bs_tint = ink_mix(hue, BT(0x07080cU), 60U), bs_share = 176U;
    if (!catalog_system_entry_count(system) ||
        !bs_art(catalog_system_first(system), x, y, size, r))
        pl_box(x, y, x + size, y + size, r, ink_mix(hue, BT(0xffffffU), 60U),
               ink_mix(hue, BT(0x07080cU), 90U), 256U);
    bs_share = 0U;
    /* Light lies on the upper part, and a thin edge catches it. */
    pl_box(x + 4, y + 3, x + size - 4, y + size * 2 / 5, r, BT(0xffffffU), BT(0xffffffU), 30U);
    pl_ring(x, y, x + size, y + size, r, 1, BT(0xffffffU), 80U);
    bs_short(name, code);
    for (int k = 0; k < 8; k++) { /* a dark edge all round the letters */
        static const signed char way[8][2] = {{-3, 0}, {3, 0}, {0, -3}, {0, 3},
                                              {-2, -2}, {2, -2}, {-2, 2}, {3, 4}};
        bs_large_text(x + size / 2 + way[k][0], y + size / 2 + way[k][1], code, BT(0x10131cU));
    }
    bs_large_text(x + size / 2, y + size / 2, code, BT(0xffffffU));
}
#endif

/* One row of the menu as a square: its picture, its console or its sign.
 * bare: no box behind a console (the wall). */
static void bs_tile(u32 row, int x, int y, int size, int bare) {
    u32 item = item_on_row(row);
    char words[96];
    const char *title = ink_item_title(item, words, sizeof(words));
    int r = size / 7, cx = x + size / 2, cy = y + size / 2;
    if (!bare) pl_shadow(x, y, x + size, y + size, r, size / 24 + 2, size / 12 + 3, 130U);
    if (tile_is_empty(row)) { /* the card has yet to say what stands here */
        pl_box(x, y, x + size, y + size, r, BT(0x333a50U), BT(0x232838U), 256U);
    } else if (item < ITEM_MEDIA) {
        if (!bs_art(item, x, y, size, r)) {
#if BASICS == 1
            if (view == VIEW_GAMES && !bs_listed && size == 122 && y + size == 416 &&
                x == (FW - 4 * size - 3 * 40) / 2 && title[0])
                bs_hint_covered = 1U;
#endif
            /* A made cover: the console it is for, and the name under it. */
            u32 hue = bs_hue(catalog_system_name(catalog_entry_system(item)));
            pl_box(x, y, x + size, y + size, r, ink_mix(hue, BT(0xffffffU), 50U),
                   ink_mix(hue, BT(0x07080cU), 120U), 256U);
            sp_draw(catalog_system_name(catalog_entry_system(item)), cx, y + size * 2 / 5,
                    size >= 96 ? 2 : 1);
            pl_text(&ink_small, cx, y + size - 18, title, INK_TEXT, size - 12);
        }
        pl_ring(x, y, x + size, y + size, r, 1, BT(0xffffffU), 60U);
    } else if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
#if BASICS == 2
        (void)bare;
        bs_system_tile(item & ITEM_INDEX, x, y, size, r);
        return;
#endif
        const char *code = catalog_system_name(item & ITEM_INDEX);
        if (!bare) {
            u32 hue = bs_hue(code);
            pl_box(x, y, x + size, y + size, r, ink_mix(hue, BT(0xffffffU), 50U),
                   ink_mix(hue, BT(0x07080cU), 90U), 256U);
            pl_ring(x, y, x + size, y + size, r, 1, BT(0xffffffU), 60U);
        }
        sp_draw(code, cx, cy, size >= 190 ? 4 : size >= 130 ? 3 : 2);
    } else {
        if (!bare) pl_box(x, y, x + size, y + size, r, BT(0x394058U), BT(0x242a3cU), 256U);
        ink_icon(cx + 2, cy + 3, ink_item_icon(item), size * 4 / 9, BT(0x07080cU));
        ink_icon(cx, cy, ink_item_icon(item), size * 4 / 9, INK_TEXT);
    }
}

static void bs_name(u32 row, char *out, u32 size) {
    char words[96];
    u32 item = item_on_row(row);
    const char *title = item >= ITEM_SYSTEM && item < ITEM_CATEGORY
                            ? pl_console(item & ITEM_INDEX, words, sizeof(words))
                            : ink_item_title(item, words, sizeof(words));
    u32 n = 0U;
    while (title[n] && n + 1U < size) out[n] = title[n], n++;
    out[n] = 0;
}

#if BASICS == 3
/* The great circle of light: what two discs laid one on the other would give
 * (ink_disc, `tone` then `inside` `thick` smaller), each pixel written once. */
static void bs_ring(int cx, int cy, int r, int thick, u32 tone, u32 inside) {
    float a = (float)r, b = (float)(r - thick);
    float a_in = (a - .5f) * (a - .5f), a_out = (a + .5f) * (a + .5f);
    float b_in = (b - .5f) * (b - .5f), b_out = (b + .5f) * (b + .5f);
    for (int y = cy - r - 1; y < cy + r + 2; y++) {
        if (y < 0 || y >= FH) continue;
        u32 *row = ink_to + y * ink_w;
        float py = (float)y + .5f - (float)cy;
        int from = 0, to = 0; /* surely inside the inner disc */
        if (py * py < b_in) {
            float half = ink_sqrt(b_in - py * py) - 1.f;
            if (half > 1.f) from = cx - (int)half, to = cx + (int)half;
        }
        for (int x = cx - r - 1 < 0 ? 0 : cx - r - 1; x < cx + r + 2 && x < FW; x++) {
            if (from < to && x >= (from < 0 ? 0 : from) && x < to) {
                while (x < to && x < FW) row[x++] = inside;
                if (x >= FW || x >= cx + r + 2) break;
            }
            float px = (float)x + .5f - (float)cx, d = px * px + py * py;
            if (d >= a_out) continue;
            if (d <= b_in) {
                row[x] = inside;
                continue;
            }
            u32 under = d <= a_in ? tone : ink_mix(row[x], tone, (u32)((a + .5f - ink_sqrt(d)) * 256.f));
            if (d >= b_out) row[x] = under;
            else row[x] = ink_mix(under, inside, (u32)((b + .5f - ink_sqrt(d)) * 256.f));
        }
    }
}
#endif

static void bs_ground_draw(void) {
#if BASICS == 1
    fk_gradient(0, 0, FW, FH, BT(0x0d0f16U), BT(0x1a2236U));
#elif BASICS == 2
    fk_gradient(0, 0, FW, FH, BT(0x6d74a8U), BT(0x2a2f52U));
    /* Folds of cloth: each throws a shadow on the one behind, catches light
     * along its crest and falls away into shade. */
    static const struct { int y, a, b, p, q; } fold[4] = {
        {176, 40, 14, 62, 9000},   {252, 34, 20, 47, 31000},
        {322, 26, 18, 83, 52000},  {388, 22, 10, 58, 12000}};
    /* What a fold does to a pixel depends only on how far below its crest the
     * pixel is, so it is listed once and the picture filled line by line. */
    enum { ABOVE = 24, BELOW = 100 };
    u32 tone[ABOVE + BELOW], share[ABOVE + BELOW];
    for (int d = -ABOVE; d < BELOW; d++) {
        int at = d + ABOVE;
        if (d < 0) tone[at] = BT(0x0e1038U), share[at] = (u32)(54 - ((-d - 1) / 3 + 1) * 6);
        else if (d < 2) tone[at] = BT(0xdfe4ffU), share[at] = 120U;
        else if (d < 66) {
            int i = (d - 2) / 4;
            tone[at] = BT(0xc4caffU), share[at] = (u32)((16 - i) * (16 - i)) * 60U / 256U;
        } else tone[at] = BT(0x1a1e4cU), share[at] = 34U;
    }
    for (int k = 0; k < 4; k++) {
        static short crest[FW];
        int high = FH, low = 0;
        for (int x = 0; x < FW; x++) {
            int top = fold[k].y + (fk_sin(x * fold[k].p + fold[k].q) * fold[k].a >> 15) +
                      (fk_sin(x * fold[k].p * 5 / 2 + fold[k].q * 3) * fold[k].b >> 15);
            crest[x] = (short)top;
            if (top < high) high = top;
            if (top > low) low = top;
        }
        for (int y = high - ABOVE; y < low + BELOW && y < FH; y++) {
            if (y < 0) continue;
            u32 *out = ink_to + y * ink_w;
            for (int x = 0; x < FW; x++) {
                int d = y - crest[x] + ABOVE;
                if ((u32)d < ABOVE + BELOW) out[x] = ink_mix(out[x], tone[d], share[d]);
            }
        }
    }
#else
    fk_gradient(0, 0, FW, FH, BT(0x2389acU), BT(0x0a2740U));
    bs_ring(470, 190, 324, 3, BT(0x3a9ec0U), ink_to[190 * FW + 470]);
    /* A floor running off into the distance, and lines of light over it. */
    for (int k = 0, y = 300; y < FH; k++, y += 6 + k * 5) ink_fill(0, y, FW, y + 1, BT(0x8fe3ffU), 46U);
    for (int k = -8; k <= 8; k++)
        for (int y = 300; y < FH; y++) {
            int x = 430 + k * (y - 240) * 2 / 3;
            ink_fill(x, y, x + 1, y + 1, BT(0x8fe3ffU), 40U);
        }
    ink_fill(150, 118, FW, 120, BT(0xbff0ffU), 34U), ink_fill(150, 236, FW, 238, BT(0xbff0ffU), 34U);
#endif
}

/* The ground never moves, so it is drawn once for a theme and copied into each
 * picture after that: Wagtail's folds alone took longer than everything else on
 * its screen. Copied four pixels at a time, the start having no memcpy. */
typedef u32 bs_four __attribute__((vector_size(16), may_alias));
static void bs_back(void) {
    static u32 ground[FW * FH] __attribute__((aligned(16)));
    static u32 of = ~0U;
    if (of != look_theme) {
        u32 *to = ink_to;
        of = look_theme;
        ink_into(ground, FW, FH);
        bs_ground_draw();
        ink_into(to, FW, FH);
    }
    for (int i = 0; i < FW * FH; i += 4) *(bs_four *)(ink_to + i) = *(const bs_four *)(ground + i);
}

/* The roots, kept clear of the pill at lower left. */
static void bs_dock(const struct fk *s, u32 front, int middle, int y) {
    u32 n = s->count - front;
    if (!n) return;
    int step = 56, x = middle - (int)n * step / 2;
#if BASICS != 2 /* Wagtail's signs stand bare on the hills */
    pl_shadow(x - 10, y - 23, x + (int)n * step + 10, y + 23, 17, 4, 10, 130U);
    pl_box(x - 10, y - 23, x + (int)n * step + 10, y + 23, 17, BT(0x161a26U), BT(0x090b10U), 236U);
    pl_ring(x - 10, y - 23, x + (int)n * step + 10, y + 23, 17, 1, BT(0xffffffU), 40U);
#endif
    for (u32 i = 0U; i < n; i++) {
        int cx = x + (int)i * step + step / 2;
        if (front + i == s->sel)
            pl_box(cx - 23, y - 19, cx + 23, y + 19, 12, ink_mix(INK_HUE, BT(0xffffffU), 50U), INK_HUE, 256U);
#if BASICS == 2
        ink_icon(cx + 1, y + 2, ink_item_icon(item_on_row(front + i)), 28, BT(0x20244aU));
#endif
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
    int size = dock ? 108 : 122, gap = 40, x0 = (FW - 4 * size - 3 * gap) / 2;
    u32 at = s->sel < front ? s->sel : 0U, first = at / BS_PAGE * BS_PAGE;
    bs_name(s->sel, name, sizeof(name));
    (void)ink_status(FW - 16, 18, INK_TEXT);
    (void)ink_text(&ink_small, 16, 18, name, INK_TEXT, 440);
    for (u32 i = first; i < front && i < first + BS_PAGE; i++) {
        int x = x0 + (int)((i - first) % 4U) * (size + gap);
        int y = 32 + (int)((i - first) / 4U) * (size + 9);
        if (i == s->sel) { /* a glow round the chosen one */
            u32 back = ink_to[(y + size / 2) * FW + x - 16];
            for (int k = 4; k > 0; k--)
                ink_box(x - 3 * k, y - 3 * k, x + size + 3 * k, y + size + 3 * k, size / 7 + 3 * k,
                        k == 1 ? BT(0xbfe0ffU) : ink_mix(back, BT(0x4f9dffU), (u32)(5 - k) * 56U));
        }
        bs_tile(i, x, y, size, 0);
    }
    bs_dock(s, front, 392, 414);
}
#elif BASICS == 2
#define BS_COLUMNS 1U
/* The day and time across the top. */
static void bs_day(void) {
    static const char days[][10] = {"THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY",
                                    "MONDAY", "TUESDAY", "WEDNESDAY"};
    static const char months[][4] = {"JAN", "FEB", "MAR", "APR", "MAY", "JUN",
                                     "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"};
    char line[48];
    struct ink_date now = ink_now();
    u32 n = 0U, hour = now.hour;
    const char *day = days[ink_days((long)now.year, (long)now.month, (long)now.day) % 7];
    int wide = -10;
    for (const char *c = day; *c; c++) {
        char one[2] = {*c, 0};
        wide += ink_width(&ink_big, one) + 10;
    }
    int pen = FW / 2 - wide / 2;
    ink_fill(pen - 22, 22, pen - 19, 54, INK_TEXT, 190U);
    ink_fill(pen + wide + 19, 22, pen + wide + 22, 54, INK_TEXT, 190U);
    for (const char *c = day; *c; c++) {
        char one[2] = {*c, 0};
        (void)ink_text(&ink_big, pen, 38, one, INK_TEXT, 60);
        pen += ink_width(&ink_big, one) + 10;
    }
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
}

static void bs_main(const struct fk *s, u32 front) {
    char name[96];
    bs_day();
    (void)ink_status(FW - 16, 20, INK_TEXT);
    int at = s->sel < front ? (int)s->sel : 0, step = 168, size = 150;
    int slide = s->sel < front ? s->off * step / 256 : 0;
    for (int k = -3; k <= 3; k++) {
        int i = at + k, n = (int)front;
        if (n >= 5) i = (i % n + n) % n; /* the row goes round */
        else if (i < 0 || i >= n) continue;
        int x = FW / 2 - size / 2 + k * step + slide, y = 156;
        if (!k && s->sel < front)
            ink_box(x - 6, y - 6, x + size + 6, y + size + 6, size / 7 + 6, BT(0x8fd8ffU));
        bs_tile((u32)i, x, y, size, 0);
    }
    {
        bs_name(s->sel, name, sizeof(name));
        int tag = ink_width(&ink_mid, name);
        if (tag > 420) tag = 420;
        pl_shadow((FW - tag) / 2 - 16, 108, (FW + tag) / 2 + 16, 144, 9, 4, 8, 120U);
        pl_box((FW - tag) / 2 - 16, 108, (FW + tag) / 2 + 16, 144, 9, BT(0x2a6394U), BT(0x1b466eU), 256U);
        (void)fk_text_c(&ink_mid, FW / 2, 126, name, INK_TEXT, 424);
    }
    bs_dock(s, front, 392, 402);
}
#else
#define BS_COLUMNS 3U
#define BS_PAGE 9U
static void bs_main(const struct fk *s, u32 front) {
    char name[96];
    u32 at = s->sel < front ? s->sel : 0U, first = at / BS_PAGE * BS_PAGE;
    int gone = s->off < 0 ? -s->off : s->off;
    bs_name(s->sel, name, sizeof(name));
    (void)ink_status(FW - 16, 22, INK_TEXT);
    pl_text(&ink_mid, FW / 2, 22, name, INK_TEXT, 380);
    for (u32 i = first; i < front && i < first + BS_PAGE; i++) {
        int x = 18 + (int)((i - first) % 3U) * 232, y = 42 + (int)((i - first) / 3U) * 116;
        u32 item = item_on_row(i);
        int lit = i == s->sel, lift = lit ? 5 - gone * 5 / 256 : 0;
        if (lit) {
            pl_box(x + 14, y + 1, x + 206, y + 115, 24, BT(0xbff0ffU), BT(0x6fc8f0U), 70U);
            pl_ring(x + 14, y + 1, x + 206, y + 115, 24, 3, BT(0xbff0ffU), 256U);
        }
        /* It stands on the floor: a soft shadow, the chosen one lifted off it. */
        pl_shadow(x + 72, y + 98, x + 148, y + 104, 3, 0, 10 + lift, 120U);
        if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY)
            sp_draw(catalog_system_name(item & ITEM_INDEX), x + 110, y + 58 - lift, 3);
        else bs_tile(i, x + 62, y + 10 - lift, 96, 0);
    }
    bs_dock(s, front, 392, 416);
}
#endif

/* The list every page can be seen as, each layout in its own manner:
 *   Bunting  rounded blue bars, the cover large in the same glow as its grid
 *   Wagtail  the day still on top, centred name tags beside a ringed tile
 *   Sparrow  square pixel frames, the thing standing on the floor */
static void bs_views(const struct fk *s) {
    struct fk_row row;
    char words[96];
#if BASICS == 2
    u32 shown = 6U;
    int left = 318, right_end = 700, top = 120, pitch = 43;
#elif BASICS == 3
    u32 shown = 8U;
    int left = 24, right_end = 396, top = 74, pitch = 39;
#else
    u32 shown = 8U;
    int left = 18, right_end = 420, top = 74, pitch = 40;
#endif
    u32 half = shown / 2U, first = s->sel > half ? s->sel - half : 0U;
    if (s->count > shown && first > s->count - shown) first = s->count - shown;
    if (s->count <= shown) first = 0U;
#if BASICS == 2
    bs_day();
#else
    const char *head = s->home ? "" : ink_place(s->root, words, sizeof(words));
    if (head[0]) pl_text(&ink_mid, 30 + ink_width(&ink_mid, head) / 2, 28, head, INK_TEXT, 380);
#endif
    (void)ink_status(FW - 16, 22, INK_TEXT);
    for (u32 i = 0U; i < shown && first + i < s->count; i++) {
        int y = top + (int)i * pitch, lit = first + i == s->sel;
        if (!fk_row(first + i, &row)) continue;
        u32 item = item_on_row(first + i), tone = row.muted ? INK_SOFT : INK_TEXT;
        const char *name = item >= ITEM_SYSTEM && item < ITEM_CATEGORY
                               ? pl_console(item & ITEM_INDEX, words, sizeof(words))
                               : row.name;
#if BASICS == 2
        int wide = ink_width(&ink_mid, name) + 44;
        if (wide > right_end - left) wide = right_end - left;
        int x0 = (left + right_end - wide) / 2, x1 = x0 + wide;
        if (lit) {
            pl_shadow(x0, y - 19, x1, y + 19, 9, 4, 9, 130U);
            pl_box(x0, y - 19, x1, y + 19, 9, BT(0x2a6394U), BT(0x1b466eU), 256U);
            pl_ring(x0 - 4, y - 23, x1 + 4, y + 23, 13, 3, BT(0x8fd8ffU), 256U);
        }
        (void)fk_text_c(&ink_mid, (x0 + x1) / 2, y, name, tone, x1 - x0 - 20);
#else
        if (lit) {
#if BASICS == 3
            ink_fill(left, y - 17, right_end, y + 18, BT(0xbff0ffU), 56U);
            for (int k = 0; k < 2; k++) {
                ink_fill(left, y - 17 + k * 33, right_end, y - 15 + k * 33, BT(0xbff0ffU), 256U);
                ink_fill(left + k * (right_end - left - 2), y - 17, left + 2 + k * (right_end - left - 2),
                         y + 18, BT(0xbff0ffU), 256U);
            }
            for (int k = 0; k < 7; k++) /* a pixel pointer */
                ink_fill(left + 8 + k, y - 6 + k, left + 9 + k, y + 7 - k, BT(0xffffffU), 256U);
#else
            pl_shadow(left, y - 18, right_end, y + 18, 13, 4, 10, 120U);
            pl_box(left, y - 18, right_end, y + 18, 13, ink_mix(INK_HUE, BT(0xffffffU), 30U),
                   ink_mix(INK_HUE, BT(0x07080cU), 60U), 256U);
#endif
        }
        int x = left + (BASICS == 3 ? 24 : 14), right = right_end - 14;
        if (row.value[0]) right = fk_text_r(&ink_small, right, y, row.value, INK_TEXT, 160) - 12;
        (void)ink_text(&ink_mid, x, y, name, tone, right - x);
#endif
    }
    if (!s->count) return;
#if BASICS == 2
    pl_ring(50, 130, 290, 370, 40, 4, BT(0x8fd8ffU), 256U);
    bs_tile(s->sel, 58, 138, 224, 0);
#elif BASICS == 3
    u32 item = item_on_row(s->sel);
    pl_shadow(492, 290, 644, 302, 6, 0, 16, 140U);
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY)
        sp_draw(catalog_system_name(item & ITEM_INDEX), 568, 214, 6);
    else bs_tile(s->sel, 458, 96, 220, 0);
#else
    u32 back = ink_to[196 * FW + 436];
    for (int k = 4; k > 0; k--)
        ink_box(456 - 3 * k, 76 - 3 * k, 696 + 3 * k, 316 + 3 * k, 34 + 3 * k,
                k == 1 ? BT(0xbfe0ffU) : ink_mix(back, BT(0x4f9dffU), (u32)(5 - k) * 56U));
    bs_tile(s->sel, 456, 76, 240, 0);
#endif
}

static void lk_draw(const struct fk *s) {
    bs_want = ITEM_NONE;
#if BASICS == 1
    bs_hint_covered = 0U;
#endif
    if (bs_words()) {
        ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
        bs_list(s);
        return;
    }
    bs_back();
    if (bs_listed) bs_views(s);
    else bs_main(s, bs_front());
#if BASICS == 1
    /* A game on the third row reaches y416, including its cover title.
     * Keep the same Select/List control in the empty band below that row. */
    if (bs_hint_covered) {
        int w = ink_width(&ink_small, "LIST") + 108;
        pl_box(10, 416, 10 + w, 438, 11, 0x05060aU, 0x05060aU, 160U);
        pl_ring(10, 416, 10 + w, 438, 11, 1, 0xffffffU, 46U);
        pl_box(16, 417, 80, 437, 6, 0x3a4054U, 0x2a3042U, 256U);
        (void)fk_text_c(&ink_small, 48, 427, "SELECT", 0xf4f5f8U, 62);
        (void)ink_text(&ink_small, 90, 427, "LIST", 0xf4f5f8U, w - 90);
        return;
    }
#endif
    pl_hint(10, 396, bs_listed ? (BASICS == 2 ? "ROW" : "GRID") : "LIST");
}

/* Select changes the view; the chosen thing stays chosen. With the four
 * shoulders it is the menu's lock instead. */
static int look_press(u32 code, int *redraw) {
    u64 held[12] = {0};
    *redraw = 0;
    if (code != BTN_SELECT || !look_screen() || bs_words() || view == VIEW_ADD ||
        view == VIEW_CHOICES || view == VIEW_SEARCH)
        return 0;
    if (sys_ioctl(input_fd, EVIOCGKEY_HELD, held) >= 0 &&
        held[H700_BTN_TL / 64] & 15UL << (H700_BTN_TL % 64))
        return 0;
    look_choose_view(look_view ^ 1U);
    fk_at.view = ~0U;
    reset_selected_text_scroll();
    *redraw = 1;
    return 1;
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
