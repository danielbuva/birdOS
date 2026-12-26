/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Harrier: a games-first frontend of the classic kind. Home is a carousel of
 * consoles with the rest of the menu in a small dock; a console opens to its
 * games beside box art and details, where left and right go on to the next
 * console. The console drawings are our own plain shapes (flock/consoles.h). */
#define INK_PAPER 0x101218U
#define INK_TEXT 0xf4f5f8U
#define INK_SOFT 0x9aa1b2U
#define INK_BACK 0x1d2130U
#define INK_HUE 0xf0a030U
#define LK_MS 120U
#define LK_RADIUS 10
#define LK_OWN_MOVES
#define LK_OWN_PRESS
#include "../flock/kit.h"
#include "../flock/consoles.h"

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
    return 0x3a4466U;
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
    ink_box(x - 10, y - 24, x + (int)n * step + 10, y + 24, 16, 0x07080cU);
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
    ink_fill(0, cy + 108, FW, cy + 184, 0x000000U, 110U);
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

static void hr_games_page(const struct fk *s) {
    struct fk_row row;
    struct fk_game game;
    char words[96], count[16];
    u32 first = s->sel > 5U ? s->sel - 5U : 0U;
    if (s->count > 11U && first > s->count - 11U) first = s->count - 11U;
    if (s->count <= 11U) first = 0U;
    u32 tone = s->count ? hr_tone(item_on_row(s->sel)) : 0x3a4466U;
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
}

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

static void lk_draw(const struct fk *s) {
    if (s->count && hr_carousel()) hr_turn(s);
    else if (hr_games()) hr_games_page(s);
    else hr_list(s);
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

static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT) return 0;
    if (view != VIEW_GAMES || !look_screen()) return 0;
    hr_next_system(code == BTN_DPAD_RIGHT ? 1 : -1);
    reset_selected_text_scroll();
    *redraw = 1;
    return 1;
}

static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), at = selection, to = at;
    if (!look_screen() || !count || !hr_carousel()) return 0;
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
