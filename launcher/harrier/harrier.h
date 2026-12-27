/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Harrier: a games-first frontend of the classic kind. Home is a carousel of
 * consoles with the rest of the menu in a small dock; a console opens to its
 * games beside box art and details, where left and right go on to the next
 * console. The console drawings are our own plain shapes (flock/consoles.h).
 *
 * The same program draws two more classic shapes:
 *   CLASSIC 2  Osprey: console tabs over a grid of covers, L1 and R1 changing
 *              tab (the Beacon manner)
 *   CLASSIC 3  Rook: a page for each console with a fan of covers and the last
 *              game played, then a row of large covers (the RetroHrai! manner) */
#ifndef CLASSIC
#define CLASSIC 1
#endif
/* Harrier's and Osprey's themes: the same screens and buttons in other colors.
 * look_theme (bird-look-run.h) is 0 night, 1 paper or 2 deep sea. Rook has its
 * own (rook/rook.h). HR_BAR is under the dock and the tabs, HR_PLAIN behind a
 * row that is no game or console. */
#if CLASSIC != 3
static const struct hr_colors {
    unsigned paper, text, soft, back, hue, bar, plain;
} hr_colors[3] = {
    {0x101218U, 0xf4f5f8U, 0x9aa1b2U, 0x1d2130U, 0xf0a030U, 0x07080cU, 0x3a4466U},
    {0xf3efe6U, 0x201d19U, 0x6f685cU, 0xe5dfd2U, 0xbd3f24U, 0xe0d9caU, 0xc9bfaaU},
    {0x04181fU, 0xe6fbf7U, 0x7fb3b4U, 0x0b2c36U, 0x3fe0c5U, 0x020d12U, 0x10505eU},
};
#define INK_PAPER (hr_colors[look_theme].paper)
#define INK_TEXT (hr_colors[look_theme].text)
#define INK_SOFT (hr_colors[look_theme].soft)
#define INK_BACK (hr_colors[look_theme].back)
#define INK_HUE (hr_colors[look_theme].hue)
#define HR_BAR (hr_colors[look_theme].bar)
#define HR_PLAIN (hr_colors[look_theme].plain)
#else
#define INK_PAPER 0x101218U
#define INK_TEXT 0xf4f5f8U
#define INK_SOFT 0x9aa1b2U
#define INK_BACK 0x1d2130U
#define INK_HUE 0xf0a030U
#define HR_BAR 0x07080cU
#define HR_PLAIN 0x3a4466U
#endif
#if CLASSIC == 3
#define LK_MS 360U
#else
#define LK_MS 120U
#endif
#define LK_RADIUS 10
#define LK_OWN_MOVES
#define LK_OWN_PRESS
#if CLASSIC > 1
#define LK_IDLE
#define THUMBS_ABOUT
#endif
#if CLASSIC == 3
#define THUMBS_MORE
#define LK_SPINS 900U /* the chosen disc starts turning */
#endif
#include "../flock/kit.h"
#include "../flock/consoles.h"
#if CLASSIC == 3
#include "../kit/polish.h"
#endif
#if CLASSIC > 1
#include "../flock/thumbs.h"
#endif

#if CLASSIC != 3
/* A console's second view, on Select: Harrier's one large cover, Osprey's
 * names beside a cover (look_view, which is kept). */
#define hr_view look_view

/* What Select gives, at the lower right. */
static void hr_hint(const char *words) {
    int w = ink_width(&ink_small, words) + 96, x = FW - 10 - w, y = FH - 34;
    ink_box(x, y, x + w, y + 28, 14, HR_BAR);
    ink_box(x + 5, y + 4, x + 75, y + 24, 8, INK_BACK);
    (void)fk_text_c(&ink_small, x + 40, y + 14, "SELECT", INK_TEXT, 66);
    (void)ink_text(&ink_small, x + 84, y + 14, words, INK_TEXT, w - 84);
}
#endif

static int hr_is_root(u32 item) {
    u32 node = item & ITEM_INDEX;
    return item >= ITEM_NODE && item < ITEM_SYSTEM && node && node <= MENU_ROOTS;
}

/* Rows of the carousel; those behind them are the dock. */
static u32 hr_front(void) {
    u32 count = current_count(), front = count;
    if (view != VIEW_MENU || menu_page) return count;
    while (front && hr_is_root(item_on_row(front - 1U))) front--;
    return front ? front : count;
}

static int hr_carousel(void) {
    return (view == VIEW_MENU && !menu_page) || view == VIEW_SYSTEMS;
}

static int hr_games(void) {
    return view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
           view == VIEW_COLLECTION;
}

/* The colour behind a row. */
static u32 hr_tone(u32 item) {
    if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY)
        return bs_hue(catalog_system_name(item & ITEM_INDEX));
    if (item < ITEM_MEDIA)
        return bs_hue(catalog_system_name(catalog_entry_system(item)));
    return HR_PLAIN;
}

/* One place of the carousel, `size` wide. The chosen game shows its picture. */
static void hr_thing(u32 row, int cx, int cy, int size, int chosen) {
    u32 item = item_on_row(row);
    if (tile_is_empty(row)) { /* the card has yet to say what stands here */
        ink_box(cx - size / 2, cy - size / 3, cx + size / 2, cy + size / 3, 14, 0x2a3042U);
    } else if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        bs_console(catalog_system_name(item & ITEM_INDEX), cx, cy, size);
    } else if (item < ITEM_MEDIA) {
        if (chosen && fk_art(cx - size * 3 / 4, cy - size / 2, size * 3 / 2, size)) return;
        bs_console(catalog_system_name(catalog_entry_system(item)), cx, cy, size * 3 / 4);
    } else {
        ink_icon(cx, cy, ink_item_icon(item), size * 3 / 5, INK_TEXT);
    }
}

static void hr_dock(const struct fk *s, u32 front) {
    u32 n = s->count - front;
    if (!n) return;
    int step = 58, x = FW / 2 - (int)n * step / 2, y = FH - 30;
    ink_box(x - 10, y - 24, x + (int)n * step + 10, y + 24, 16, HR_BAR);
    for (u32 i = 0U; i < n; i++) {
        int cx = x + (int)i * step + step / 2;
        if (front + i == s->sel) ink_box(cx - 24, y - 20, cx + 24, y + 20, 11, INK_HUE);
        ink_icon(cx, y, ink_item_icon(item_on_row(front + i)), 26,
                 front + i == s->sel ? INK_PAPER : INK_TEXT);
    }
}

static void hr_turn(const struct fk *s) {
    u32 front = hr_front();
    int docked = front < s->count, inside = s->sel >= front;
    int at = inside ? 0 : (int)s->sel, n = (int)front;
    int cy = docked ? 170 : 190, slide = inside ? 0 : s->off * 250 / 256;
    u32 tone = hr_tone(item_on_row((u32)at));
    char words[96], line[24];
    fk_gradient(0, 0, FW, FH, ink_mix(tone, INK_PAPER, 64U), INK_PAPER);
    if (look_theme == 1U) ink_fill(0, cy + 108, FW, cy + 184, 0xffffffU, 170U); /* paper: dark letters, a light band */
    else ink_fill(0, cy + 108, FW, cy + 184, 0x000000U, 110U);
    for (int k = -2; k <= 2; k++) {
        /* A ring: the last console stands left of the first. */
        int i = at + k;
        if (n >= 5) i = (i + n) % n;
        else if (i < 0 || i >= n) continue;
        hr_thing((u32)i, FW / 2 + k * 250 + slide, cy, k ? 112 : 208, !k && !inside);
    }
    (void)ink_status(FW - 16, 22, INK_TEXT);
    u32 item = item_on_row(s->sel);
    const char *title = item >= ITEM_SYSTEM && item < ITEM_CATEGORY
                            ? ink_system(catalog_system_name(item & ITEM_INDEX), words, sizeof(words))
                            : ink_item_title(item, words, sizeof(words));
    (void)fk_text_c(&ink_big, FW / 2, cy + 134, title, INK_TEXT, FW - 60);
    if (!inside && item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        u32 games = catalog_system_entry_count(item & ITEM_INDEX);
        u32 m = append_number(line, 0U, games);
        for (const char *w = games == 1U ? " GAME" : " GAMES"; *w; w++) line[m++] = *w;
        line[m] = 0;
        (void)fk_text_c(&ink_small, FW / 2, cy + 166, line, INK_SOFT, 300);
    }
    if (n > 1) { /* where in the ring */
        for (int i = 0; n <= 24 && i < n; i++)
            ink_disc((float)(FW / 2 - n * 7 + i * 14 + 7), (float)(cy + 196), i == at ? 4.f : 2.5f,
                     i == at ? INK_HUE : INK_SOFT);
    }
    hr_dock(s, front);
}

#if CLASSIC > 1
/* A game's cover, or until it is read (and where there is none) its console and
 * name on the console's colour. */
static void hr_cover(u32 item, int x, int y, int size) {
    if (bs_art(item, x, y, size, size / 12)) return;
    const char *code = catalog_system_name(catalog_entry_system(item));
    char words[96];
    ink_box(x, y, x + size, y + size, size / 12, bs_hue(code));
    bs_console(code, x + size / 2, y + size * 2 / 5, size / 2);
    const char *name = ink_name(catalog_entry_name(item), words, sizeof(words));
    (void)fk_text_c(&ink_small, x + size / 2, y + size - 16, name, INK_TEXT, size - 10);
}
#endif

/* "maker, year, genre, players", as much as is known. */
static void hr_told(const struct fk_game *g, char *out, u32 size) {
    const char *part[4] = {g->maker, g->year, g->genre, g->players};
    u32 n = 0U;
    for (u32 i = 0U; i < 4U; i++)
        if (part[i][0]) {
            if (n && n + 2U < size) out[n++] = ',', out[n++] = ' ';
            for (const char *c = part[i]; *c && n + 1U < size; c++) out[n++] = *c;
        }
    out[n] = 0;
}

#if CLASSIC > 1
/* The consoles that have games, as tabs, the chosen one kept in the middle. */
static void hr_tabs(u32 chosen) {
    char words[64];
    u32 list[32], n = 0U, at = 0U, ports = ports_system(&catalog);
    for (u32 i = 0U; i < catalog.system_count && n < 32U; i++)
        if (i != ports && catalog_system_entry_count(i)) {
            if (i == chosen) at = n;
            list[n++] = i;
        }
    if (!n) return;
    ink_fill(0, 0, FW, 56, HR_BAR, 256U);
    int width = ink_width(&ink_small, ink_system(catalog_system_name(list[at]), words, sizeof(words)));
    int x = FW / 2 - width / 2;
    for (u32 i = at; i; i--)
        x -= ink_width(&ink_small, ink_system(catalog_system_name(list[i - 1U]), words, sizeof(words))) + 36;
    for (u32 i = 0U; i < n; i++) {
        const char *name = ink_system(catalog_system_name(list[i]), words, sizeof(words));
        int w = ink_width(&ink_small, name);
        if (x + w > 40 && x < FW - 40) {
            if (i == at) ink_box(x - 14, 10, x + w + 14, 46, 11, INK_HUE);
            (void)ink_text(&ink_small, x, 28, name, i == at ? INK_PAPER : INK_SOFT, w + 2);
        }
        x += w + 36;
    }
    ink_fill(0, 0, 40, 56, HR_BAR, 256U), ink_fill(FW - 40, 0, FW, 56, HR_BAR, 256U);
    (void)ink_text(&ink_small, 8, 28, "L1", INK_SOFT, 32);
    (void)fk_text_r(&ink_small, FW - 8, 28, "R1", INK_SOFT, 32);
}

#endif

#if CLASSIC == 2
/* Eight covers of a console from `first` on; `lit` of them is chosen. */
static void hr_grid(u32 system, u32 first, int lit) {
    u32 count = catalog_system_entry_count(system), base = catalog_system_first(system);
    for (u32 i = 0U; i < 8U && first + i < count; i++) {
        int x = 30 + (int)(i % 4U) * 172, y = 70 + (int)(i / 4U) * 156;
        if ((int)i == lit) ink_box(x - 6, y - 6, x + 150, y + 150, 18, INK_HUE);
        hr_cover(base + first + i, x, y, 144);
    }
}
#endif

static void hr_games_page(const struct fk *s) {
    struct fk_row row;
    struct fk_game game;
    char words[96], count[16];
    u32 first = s->sel > 5U ? s->sel - 5U : 0U;
    if (s->count > 11U && first > s->count - 11U) first = s->count - 11U;
    if (s->count <= 11U) first = 0U;
    u32 tone = s->count ? hr_tone(item_on_row(s->sel)) : HR_PLAIN;
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    fk_gradient(0, 0, FW, 44, ink_mix(tone, INK_PAPER, 160U), ink_mix(tone, INK_PAPER, 90U));
    const char *head = ink_place(s->root, words, sizeof(words));
    int after = ink_text(&ink_mid, 36, 22, head, INK_TEXT, 380);
    if (view == VIEW_GAMES) {
        /* Left and right go on to the next console. */
        fk_line(24, 14, 14, 22, 3, INK_TEXT), fk_line(14, 22, 24, 30, 3, INK_TEXT);
        fk_line(after + 12, 14, after + 22, 22, 3, INK_TEXT);
        fk_line(after + 22, 22, after + 12, 30, 3, INK_TEXT);
    }
    u32 m = append_number(count, 0U, s->count ? s->sel + 1U : 0U);
    count[m++] = '/';
    m = append_number(count, m, s->count);
    count[m] = 0;
    (void)fk_text_r(&ink_small, FW - 190, 22, count, INK_TEXT, 100);
    (void)ink_status(FW - 14, 22, INK_TEXT);
    for (u32 i = 0U; i < 11U && first + i < s->count; i++) {
        int y = 66 + (int)i * 34, lit = first + i == s->sel;
        if (!fk_row(first + i, &row)) continue;
        if (lit) ink_box(8, y - 16, 330, y + 16, 9, INK_HUE);
        int right = 322;
        if (row.star) ink_icon(right - 8, y, XI_STAR, 14, lit ? INK_PAPER : INK_HUE), right -= 22;
        (void)ink_text(&ink_small, 18, y, row.name, lit ? INK_PAPER : INK_TEXT, right - 18);
    }
    if (!fk_game(&game)) return;
    ink_box(346, 54, FW - 8, 312, 12, INK_BACK);
    if (!fk_art(354, 62, FW - 370, 242))
        bs_console(catalog_system_name(catalog_entry_system(item_on_row(s->sel))),
                   (346 + FW - 8) / 2, 183, 160);
    (void)ink_text(&ink_mid, 350, 338, game.name, INK_TEXT, FW - 358);
    char told[80];
    u32 n = 0U;
    const char *part[2] = {game.maker, game.year};
    for (u32 i = 0U; i < 2U; i++)
        if (part[i][0]) {
            if (n) told[n++] = ',', told[n++] = ' ';
            for (const char *c = part[i]; *c && n < 70U; c++) told[n++] = *c;
        }
    told[n] = 0;
    (void)ink_text(&ink_small, 350, 370, told[0] ? told : game.system, INK_SOFT, FW - 358);
    n = 0U;
    part[0] = game.genre, part[1] = game.players;
    for (u32 i = 0U; i < 2U; i++)
        if (part[i][0]) {
            if (n) told[n++] = ',', told[n++] = ' ';
            for (const char *c = part[i]; *c && n < 70U; c++) told[n++] = *c;
        }
    told[n] = 0;
    (void)ink_text(&ink_small, 350, 394, told, INK_SOFT, FW - 358);
#if CLASSIC == 1
    if (view == VIEW_GAMES) hr_hint("LARGE");
#endif
}

#if CLASSIC == 1
/* One cover as large as it goes, the games before and after it named at the
 * sides: left and right go through them, L1 and R1 to the next console. */
static void hr_large(const struct fk *s) {
    struct fk_row row;
    struct fk_game game;
    char words[96], count[16], told[120];
    u32 item = item_on_row(s->sel), tone = hr_tone(item);
    fk_gradient(0, 0, FW, FH, ink_mix(tone, INK_PAPER, 64U), INK_PAPER);
    (void)ink_text(&ink_mid, 24, 22, ink_place(s->root, words, sizeof(words)), INK_TEXT, 300);
    u32 m = append_number(count, 0U, s->sel + 1U);
    count[m++] = '/';
    m = append_number(count, m, s->count);
    count[m] = 0;
    (void)fk_text_c(&ink_small, FW / 2, 22, count, INK_SOFT, 120);
    (void)ink_status(FW - 14, 22, INK_TEXT);
    for (int side = -1; side <= 1 && s->count > 1U; side += 2) {
        u32 other = (s->sel + (side > 0 ? 1U : s->count - 1U)) % s->count;
        int x = side < 0 ? 12 : FW - 12;
        fk_line(x - side * 10, 160, x, 170, 3, INK_SOFT), fk_line(x, 170, x - side * 10, 180, 3, INK_SOFT);
        if (!fk_row(other, &row)) continue;
        if (side < 0) (void)ink_text(&ink_small, 12, 200, row.name, INK_SOFT, 128);
        else (void)fk_text_r(&ink_small, FW - 12, 200, row.name, INK_SOFT, 128);
    }
    if (!fk_game(&game)) return;
    if (!fk_art(150, 46, FW - 300, 290))
        bs_console(catalog_system_name(catalog_entry_system(item)), FW / 2, 190, 220);
    (void)fk_text_c(&ink_big, FW / 2, 360, game.name, INK_TEXT, FW - 40);
    hr_told(&game, told, sizeof(told));
    (void)fk_text_c(&ink_small, FW / 2, 392, told[0] ? told : game.system, INK_SOFT, FW - 40);
    hr_hint("LIST");
}
#endif

#if CLASSIC == 2
/* Names under the tabs, the chosen game's cover beside them. */
static void hr_names(const struct fk *s) {
    struct fk_row row;
    struct fk_game game;
    char told[120];
    u32 first = s->sel > 4U ? s->sel - 4U : 0U;
    if (s->count > 9U && first > s->count - 9U) first = s->count - 9U;
    if (s->count <= 9U) first = 0U;
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    hr_tabs(active_system);
    for (u32 i = 0U; i < 9U && first + i < s->count; i++) {
        int y = 82 + (int)i * 38, lit = first + i == s->sel;
        if (!fk_row(first + i, &row)) continue;
        if (lit) ink_box(16, y - 18, 420, y + 18, 10, INK_HUE);
        int right = 410;
        if (row.star) ink_icon(right - 8, y, XI_STAR, 14, lit ? INK_PAPER : INK_HUE), right -= 22;
        (void)ink_text(&ink_small, 30, y, row.name, lit ? INK_PAPER : INK_TEXT, right - 30);
    }
    if (!fk_game(&game)) return;
    int cx = (436 + FW) / 2;
    ink_box(436, 66, FW - 12, 366, 14, INK_BACK);
    hr_cover(item_on_row(s->sel), cx - 76, 78, 152);
    (void)fk_text_c(&ink_mid, cx, 262, game.name, INK_TEXT, FW - 468);
    (void)fk_text_c(&ink_small, cx, 298, game.maker[0] ? game.maker : game.system, INK_SOFT, FW - 468);
    hr_told(&game, told, sizeof(told));
    (void)fk_text_c(&ink_small, cx, 326, game.year, INK_SOFT, FW - 468);
    (void)fk_text_c(&ink_small, cx, 346, game.genre, INK_SOFT, FW - 468);
    (void)ink_status(FW - 24, 394, INK_TEXT);
    hr_hint("GRID");
}
#endif

#if CLASSIC == 2
/* A console's games as a grid under the tabs. */
static void hr_games_grid(const struct fk *s) {
    struct fk_game game;
    char told[120];
    u32 first = s->sel / 8U * 8U;
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    hr_tabs(active_system);
    hr_grid(active_system, first, (int)(s->sel - first));
    if (!fk_game(&game)) return;
    hr_told(&game, told, sizeof(told));
    (void)ink_status(FW - 24, 394, INK_TEXT);
    (void)ink_text(&ink_mid, 30, 394, game.name, INK_TEXT, FW - 220);
    (void)ink_text(&ink_small, 30, 424, told, INK_SOFT, FW - 250);
    hr_hint("LIST");
}
#endif

static void hr_list(const struct fk *s) {
    struct fk_row row;
    char words[96];
    u32 first = s->sel > 4U ? s->sel - 4U : 0U;
    if (s->count > 9U && first > s->count - 9U) first = s->count - 9U;
    if (s->count <= 9U) first = 0U;
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    (void)ink_text(&ink_mid, 32, 30, ink_place(s->root, words, sizeof(words)), INK_TEXT, 460);
    (void)ink_status(FW - 24, 30, INK_TEXT);
    for (u32 i = 0U; i < 9U && first + i < s->count; i++) {
        int y = 78 + (int)i * 40, lit = first + i == s->sel;
        if (!fk_row(first + i, &row)) continue;
        if (lit) ink_box(20, y - 19, FW - 20, y + 19, 12, INK_HUE);
        u32 ink = lit ? INK_PAPER : row.muted ? INK_SOFT : INK_TEXT;
        ink_icon(46, y, row.icon, 22, ink);
        int right = FW - 36;
        if (row.value[0]) right = fk_text_r(&ink_small, right, y, row.value, ink, 240) - 12;
        (void)ink_text(&ink_mid, 72, y, row.name, ink, right - 72);
    }
}

#if CLASSIC == 3
#include "../rook/rook.h"
#endif

static void lk_draw(const struct fk *s) {
#if CLASSIC > 1
    bs_want = ITEM_NONE;
#endif
#if CLASSIC == 2
    if (s->count && hr_carousel()) {
        u32 front = hr_front(), at = s->sel < front ? s->sel : 0U, item = item_on_row(at);
        ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
        if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
            hr_tabs(item & ITEM_INDEX);
            hr_grid(item & ITEM_INDEX, 0U, -1);
        } else {
            char words[96];
            hr_thing(at, FW / 2, 190, 208, s->sel < front);
            (void)fk_text_c(&ink_big, FW / 2, 330, ink_item_title(item, words, sizeof(words)),
                            INK_TEXT, 600);
        }
        (void)ink_status(FW - 8, FH - 30, INK_TEXT);
        hr_dock(s, front);
    } else if (view == VIEW_GAMES && hr_view && s->count) hr_names(s);
    else if (view == VIEW_GAMES) hr_games_grid(s);
#elif CLASSIC == 3
    if (view != VIEW_COLLECTIONS) /* read anew next time: a list may change */
        for (u32 i = 0U; i < RK_PILES; i++) rk_pile[i].read = 0U;
    if (s->count && view == VIEW_COLLECTIONS) rk_piles(s);
    else if (s->count && hr_carousel()) {
        if (rk_wall) rk_wall_page(s);
        else rk_page(s);
    } else if (view == VIEW_GAMES && s->count) rk_games(s);
#else
    if (s->count && hr_carousel()) hr_turn(s);
    else if (view == VIEW_GAMES && hr_view && s->count) hr_large(s);
#endif
#if CLASSIC == 3
    else rk_list(s);
#else
    else if (hr_games()) hr_games_page(s);
    else hr_list(s);
#endif
}

static void lk_start(void) { fk_gradient(0, 0, FW, FH, 0x222a44U, INK_PAPER); }

/* The next console that has games, to the right or left. */
static void hr_next_system(int way) {
    u32 count = catalog.system_count, at = active_system, ports = ports_system(&catalog);
    if (active_system >= count || active_system == ports) return;
    for (u32 i = 1U; i < count; i++) {
        at = (at + (way > 0 ? 1U : count - 1U)) % count;
        if (at != ports && catalog_system_entry_count(at)) break;
    }
    if (at == active_system || !catalog_system_entry_count(at)) return;
    /* B still goes back to the carousel, now on this console; to all the
     * consoles when Home has no tile for it. */
    u32 home = favorite_exit && (favorite_exit & 0xffffU) == view_code() &&
               favorite_exit >> 16 & EXIT_TO_HOME;
    active_system = at;
    selection = 0U;
    if (!home) return;
    u32 place = home_place_of(ITEM_SYSTEM | at);
    favorite_exit = place < HOME_MAX ? ((place + 1U) | EXIT_TO_HOME) << 16 | view_code() : 0U;
}

/* The buttons that go on to another console's games. */
#if CLASSIC == 2
#define HR_BEFORE H700_BTN_TL
#define HR_AFTER H700_BTN_TR
#elif CLASSIC == 3
#define HR_BEFORE H700_BTN_TL
#define HR_AFTER H700_BTN_TR
#else
#define HR_BEFORE BTN_DPAD_LEFT
#define HR_AFTER BTN_DPAD_RIGHT
#endif

static int look_press(u32 code, int *redraw) {
    *redraw = 0;
#if CLASSIC == 3
    if (code == BTN_SELECT) return rk_select(redraw);
    /* In large view Up and Down change console too. */
    if (view == VIEW_GAMES && !rk_way && (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN))
        code = code == BTN_DPAD_UP ? HR_BEFORE : HR_AFTER;
#endif
    u32 before = HR_BEFORE, after = HR_AFTER;
#if CLASSIC != 3
    if (code == BTN_SELECT && view == VIEW_GAMES && current_count() && look_screen()) {
        look_choose_view(!hr_view);
        reset_selected_text_scroll();
        *redraw = 1;
        return 1;
    }
#endif
#if CLASSIC == 1
    if (hr_view) before = H700_BTN_TL, after = H700_BTN_TR; /* left and right move */
#endif
    if (code != before && code != after) return 0;
    if (view != VIEW_GAMES || !look_screen()) return 0;
    hr_next_system(code == after ? 1 : -1);
    reset_selected_text_scroll();
    *redraw = 1;
    return 1;
}

static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), at = selection, to = at;
    if (!look_screen() || !count) return 0;
#if CLASSIC == 3
    if (view == VIEW_COLLECTIONS) { /* piles, three across */
        if (code == BTN_DPAD_LEFT) to = at ? at - 1U : count - 1U;
        else if (code == BTN_DPAD_RIGHT) to = at + 1U < count ? at + 1U : 0U;
        else if (code == BTN_DPAD_UP) to = at >= 3U ? at - 3U : at;
        else if (code == BTN_DPAD_DOWN) to = at + 3U < count ? at + 3U : count - 1U;
        else return 0;
        *direction = to > at ? 1 : to < at ? -1 : 0;
        *steps = to > at ? to - at : at - to;
        return 1;
    }
    if (view == VIEW_GAMES) {
        u32 across = rk_way == 1U ? 5U : 1U;
        int up = code == BTN_DPAD_UP, down = code == BTN_DPAD_DOWN;
        if (rk_way != 2U && code == BTN_DPAD_LEFT) to = at ? at - 1U : count - 1U;
        else if (rk_way != 2U && code == BTN_DPAD_RIGHT) to = at + 1U < count ? at + 1U : 0U;
        else if (rk_way && up) to = at >= across ? at - across : rk_way == 2U ? count - 1U : at;
        else if (rk_way && down)
            to = at + across < count ? at + across : rk_way == 2U ? 0U : count - 1U;
        else return 0;
        *direction = to > at ? 1 : to < at ? -1 : 0;
        *steps = to > at ? to - at : at - to;
        return 1;
    }
    if (hr_carousel()) { /* the shoulders turn the pages; the wall is a grid */
        u32 front = hr_front(), dock = count - front;
        if (code == H700_BTN_TL || code == H700_BTN_TR) {
            if (at < front) to = code == H700_BTN_TL ? (at + front - 1U) % front : (at + 1U) % front;
        } else if (rk_wall && at < front) {
            if (code == BTN_DPAD_LEFT) to = at ? at - 1U : front - 1U;
            else if (code == BTN_DPAD_RIGHT) to = (at + 1U) % front;
            else if (code == BTN_DPAD_UP) to = at >= 4U ? at - 4U : at;
            else if (code == BTN_DPAD_DOWN)
                to = at + 4U < front ? at + 4U : at / 4U < (front - 1U) / 4U ? front - 1U : dock ? front : at;
            else return 0;
        } else goto across_home;
        *direction = to > at ? 1 : to < at ? -1 : 0;
        *steps = to > at ? to - at : at - to;
        return 1;
    }
across_home:
#elif CLASSIC == 2
    if (view == VIEW_GAMES && !hr_view) {
        u32 across = 4U;
        if (code == BTN_DPAD_LEFT) to = at ? at - 1U : count - 1U;
        else if (code == BTN_DPAD_RIGHT) to = at + 1U < count ? at + 1U : 0U;
        else if (code == BTN_DPAD_UP) to = at >= across ? at - across : at;
        else if (code == BTN_DPAD_DOWN)
            to = at + across < count ? at + across : count - 1U;
        else return 0;
        *direction = to > at ? 1 : to < at ? -1 : 0;
        *steps = to > at ? to - at : at - to;
        return 1;
    }
#else
    if (view == VIEW_GAMES && hr_view) {
        if (code == BTN_DPAD_LEFT) to = at ? at - 1U : count - 1U;
        else if (code == BTN_DPAD_RIGHT) to = at + 1U < count ? at + 1U : 0U;
        else return 0;
        *direction = to > at ? 1 : to < at ? -1 : 0;
        *steps = to > at ? to - at : at - to;
        return 1;
    }
#endif
    if (!hr_carousel()) return 0;
    u32 front = hr_front();
    if (code == BTN_DPAD_LEFT) {
        if (at >= front) to = at > front ? at - 1U : count - 1U;
        else to = at ? at - 1U : front - 1U;
    } else if (code == BTN_DPAD_RIGHT) {
        if (at >= front) to = at + 1U < count ? at + 1U : front;
        else to = at + 1U < front ? at + 1U : 0U;
    } else if (code == BTN_DPAD_UP) to = at >= front ? 0U : at;
    else if (code == BTN_DPAD_DOWN) to = at < front && front < count ? front : at;
    else return 0;
    *direction = to > at ? 1 : to < at ? -1 : 0;
    *steps = to > at ? to - at : at - to;
    return 1;
}
