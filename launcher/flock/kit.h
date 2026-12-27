/* SPDX-License-Identifier: GPL-2.0-or-later */
/* What the looks made from the 2026-12-26 research share (egret, heron, lark
 * and the rest; tools/flock/): the frame loop with one short movement for each
 * press, the rows as plain words, a game's details and picture, the sheets and
 * the hints. A look sets INK_PAPER, INK_TEXT, INK_SOFT and INK_BACK, includes
 * this, and writes lk_draw() and lk_start(). Part of bird-launcher.c.
 *
 * The screen is INK_SW wide: 720 here, and 640 when built with -DFLOCK_NARROW
 * to check that a layout fits the RG35XX SP. Nothing moves at rest. */
#include "../fantail/draw.h"

#define FW INK_SW
#define FH INK_FOOT         /* what a look draws; the hints are below */
#ifndef LK_MS
#define LK_MS 120U          /* a movement; 0: every press cuts */
#endif
#define LK_FRAME_MS 16U

/* What lk_draw draws from. */
struct fk {
    u32 count, sel;
    int home;               /* on Home */
    int off;                /* rows still to travel, in 1/256, towards 0 */
    int t;                  /* 0..256: how far the last movement has come */
    int enter;              /* 0..256: how far a new page has come in */
    int step;               /* -1, 0 or 1: the way of the last movement */
    u32 root, level;        /* the root the page is under, 0 on Home */
    u32 spin;               /* with LK_SPINS: milliseconds of turning at rest */
};

static void lk_draw(const struct fk *s);
static void lk_start(void); /* the picture before the buttons work */
#ifdef LK_IDLE /* work for when no press waits: 1 while there is some */
static int lk_idle_wanted(void);
static void lk_idle(void);
#endif

static u32 fk_back[2][FW * FH] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];
} fk_scratch;

static struct {
    int shown, flip, from_off, last_step;
    u32 view, page, place, chosen;
    u64 started, next, foot, entered, still;
} fk_at;

/* A look that turns something while the buttons rest defines LK_SPINS as the
 * rest before it starts, in milliseconds, and lk_spins(): 1 while the screen
 * has something to turn. The frames come at half the panel's rate, stop with
 * the menu's dimming, and a press stops them at once. */
#ifdef LK_SPINS
static int lk_spins(void);
#endif

/* ---- shapes beyond draw.h's ---- */

static __attribute__((unused)) void fk_ring(int cx, int cy, int r, int thick, u32 tone, u32 inside) {
    ink_disc((float)cx, (float)cy, (float)r, tone);
    ink_disc((float)cx, (float)cy, (float)(r - thick), inside);
}

static __attribute__((unused)) void fk_line(int ax, int ay, int bx, int by, int thick, u32 tone) {
    ink_segment((float)ax, (float)ay, (float)bx, (float)by, (float)thick * 0.5f, tone);
}

/* A filled shape with up to eight corners, each pixel's centre tested. */
static __attribute__((unused)) void fk_poly(const int (*p)[2], int n, u32 tone, u32 share) {
    int top = p[0][1], low = p[0][1];
    for (int i = 1; i < n; i++) {
        if (p[i][1] < top) top = p[i][1];
        if (p[i][1] > low) low = p[i][1];
    }
    if (top < ink_top) top = ink_top;
    if (low > ink_end) low = ink_end;
    for (int y = top; y < low; y++) {
        int at[8], found = 0;
        for (int i = 0; i < n; i++) {
            const int *a = p[i], *b = p[(i + 1) % n];
            if ((a[1] <= y && b[1] > y) || (b[1] <= y && a[1] > y)) {
                int x = a[0] + (int)((long)(b[0] - a[0]) * (2 * (y - a[1]) + 1) / (2 * (b[1] - a[1])));
                int j = found++;
                while (j && at[j - 1] > x) at[j] = at[j - 1], j--;
                at[j] = x;
            }
        }
        for (int i = 0; i + 1 < found; i += 2) ink_fill(at[i], y, at[i + 1], y + 1, tone, share);
    }
}

static __attribute__((unused)) void fk_gradient(int x0, int y0, int x1, int y1, u32 top, u32 low) {
    for (int y = y0 < 0 ? 0 : y0; y < y1; y++)
        ink_fill(x0, y, x1, y + 1, ink_mix(top, low, (u32)((y - y0) * 255 / (y1 - y0))), 256U);
}

/* Sine of a turn (65536 to a full one), in 1/32768: Bhaskara's approximation. */
static __attribute__((unused)) int fk_sin(int turn) {
    int half = turn & 32767;
    long p = (long)half * (32768 - half); /* 0 .. 2^28 */
    int v = (int)(16L * p * 32768 / (5368709120L - 4L * p));
    return (turn & 32768) ? -v : v;
}
static __attribute__((unused)) int fk_cos(int turn) { return fk_sin(turn + 16384); }

/* ---- words ---- */

static __attribute__((unused)) int fk_text_c(const struct ink_font *font, int cx, int y,
                                             const char *text, u32 tone, int limit) {
    int width = ink_width(font, text);
    if (width > limit) width = limit;
    return ink_text(font, cx - width / 2, y, text, tone, limit);
}

static __attribute__((unused)) int fk_text_r(const struct ink_font *font, int right, int y,
                                             const char *text, u32 tone, int limit) {
    int width = ink_width(font, text);
    if (width > limit) width = limit;
    (void)ink_text(font, right - width, y, text, tone, limit);
    return right - width;
}

static __attribute__((unused)) const char *fk_number(char *out, u32 value, int two) {
    u32 n = 0U;
    if (two && value < 10U) out[n++] = '0';
    n = append_number(out, n, value);
    out[n] = 0;
    return out;
}

/* ---- the rows ---- */

struct fk_row {
    char name[96], value[64];
    u32 icon, hue, star, leads, muted, game;
};

static int fk_leads(u32 item) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 kind = menu_node[item & ITEM_INDEX].kind;
        return kind == MENU_KIND_PAGE || kind == MENU_KIND_LIST;
    }
    return item >= ITEM_SYSTEM;
}

/* A row's colour from a look's own list. On Home each tile has its own, by its
 * name, so that it keeps it when tiles move; elsewhere the page's root's. */
static __attribute__((unused)) u32 fk_hue(u32 row, const u32 *hues, u32 count) {
    char words[96];
    u32 hash = 2166136261U;
    const char *name;
    if (view == VIEW_MENU && !menu_page)
        name = item_name(item_on_row(row));
    else {
        u32 root, level;
        ink_where(&root, &level);
        name = root ? menu_node[root].label : 0;
    }
    if (!name) return hues[row % count];
    static const char roots[][8] = {"PLAY", "LISTEN", "READ", "WATCH", "CREATE", "TOOLS",
                                    "RECENT", "MANAGE", "QUIT"};
    for (u32 i = 0U; i < 9U; i++) {
        u32 n = 0U;
        while (roots[i][n] && name[n] == roots[i][n]) n++;
        if (!roots[i][n] && !name[n]) return hues[i % count];
    }
    for (const char *at = ink_title(name, words, sizeof(words)); *at; at++)
        hash = (hash ^ (u8)*at) * 16777619U;
    return hues[hash % count];
}

/* 0: there is no such row. */
static int fk_row(u32 row, struct fk_row *r) {
    char words[64];
    u32 item;
    const char *name, *value;
    r->name[0] = r->value[0] = 0;
    r->star = r->leads = r->muted = r->game = 0U, r->icon = XI_APP, r->hue = 0U;
    if (row >= current_count()) return 0;
    item = item_on_row(row);
    name = item_name(item);
    if (!name) return 0;
    r->muted = view == VIEW_MENU && row_is_muted(row);
    value = ink_row_value(item, &name);
    r->star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
    r->leads = fk_leads(item);
    r->game = item < ITEM_MEDIA;
    r->icon = ink_item_icon(item);
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, r->name, sizeof(r->name));
    else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, r->name, sizeof(r->name));
    else name = ink_system(name, r->name, sizeof(r->name));
    if (name != r->name) {
        u32 n = 0U;
        while (name[n] && n + 1U < sizeof(r->name)) r->name[n] = name[n], n++;
        r->name[n] = 0;
    }
    if (value) {
        value = ink_title(value, words, sizeof(words));
        u32 n = 0U;
        while (value[n] && n + 1U < sizeof(r->value)) r->value[n] = value[n], n++;
        r->value[n] = 0;
    }
    return 1;
}

/* How many rows open behind the chosen one, 0 where it is not a page or list. */
static __attribute__((unused)) u32 fk_behind(u32 sel, char names[][48], u32 room) {
    u32 count = current_count(), item = count ? item_on_row(sel) : ITEM_NONE, n = 0U, muted = 0U;
    const struct menu_node *node;
    u8 rows[MENU_ROWS_MAX];
    char words[96];
    if (item < ITEM_NODE || item >= ITEM_SYSTEM) return 0U;
    node = &menu_node[item & ITEM_INDEX];
    if (node->kind != MENU_KIND_PAGE) return 0U;
    n = menu_page_rows(item & ITEM_INDEX, rows, &muted);
    for (u32 i = 0U; i < n && i < room; i++) {
        const char *s = ink_title(menu_node[rows[i]].label, words, sizeof(words));
        u32 j = 0U;
        while (s[j] && j + 1U < 48U) names[i][j] = s[j], j++;
        names[i][j] = 0;
    }
    return n < room ? n : room;     /* how many names were written */
}

/* ---- the chosen game ---- */

struct fk_game {
    char name[96], system[48], year[5], maker[41], genre[29], players[20];
    int known;              /* there is more than the name and the system */
    int favorite;
};

/* 0: the chosen row is not a game. */
static __attribute__((unused)) int fk_game(struct fk_game *g) {
    struct fk_row row;
    struct game_facts facts;
    char words[96];
    u32 item = current_count() ? item_on_row(selection) : ITEM_NONE, n = 0U;
    if (item >= ITEM_MEDIA || !fk_row(selection, &row)) return 0;
    const char *system = ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                    sizeof(words));
    for (; system[n] && n + 1U < sizeof(g->system); n++) g->system[n] = system[n];
    g->system[n] = 0;
    for (n = 0U; row.name[n]; n++) g->name[n] = row.name[n];
    g->name[n] = 0;
    g->known = look_facts(&facts);
    g->year[0] = g->maker[0] = g->genre[0] = g->players[0] = 0;
    if (g->known) {
        for (n = 0U; n < sizeof(g->year); n++) g->year[n] = facts.year[n];
        for (n = 0U; n < sizeof(g->maker); n++) g->maker[n] = facts.maker[n];
        for (n = 0U; n < sizeof(g->genre); n++) g->genre[n] = facts.genre[n];
        for (n = 0U; n < sizeof(g->players); n++) g->players[n] = facts.players[n];
    }
    g->favorite = is_item_favorite(item);
    return 1;
}

/* The chosen row's picture, whole, as large as fits the box, its middle in it.
 * 0: none to show (yet). */
static __attribute__((unused)) int fk_art(int x, int y, int w, int h) {
    if (!ink_picture_shown() || picture_width > 288U || picture_height > 272U || w <= 0 || h <= 0)
        return 0;
    int wide = w, high = (int)picture_height * w / (int)picture_width;
    if (high > h) high = h, wide = (int)picture_width * h / (int)picture_height;
    int px = x + (w - wide) / 2, py = y + (h - high) / 2;
    art_draw(fk_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
    u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
    for (int row = 0; row < high; row++) {
        u32 up = (u32)row * sy >> 16, down = up + 1U < picture_height ? up + 1U : up;
        if (py + row < ink_top || py + row >= ink_end) continue;
        for (int at = 0; at < wide; at++) {
            u32 u = (u32)at * sx >> 16, next = u + 1U < picture_width ? u + 1U : u;
            u32 value = fk_scratch.art[up * picture_width + u];
            if (sx < 60000U || sx > 70000U) /* scaled: mix the four nearest */
                value = ink_mix(ink_mix(value, fk_scratch.art[up * picture_width + next], 96U),
                                ink_mix(fk_scratch.art[down * picture_width + u],
                                        fk_scratch.art[down * picture_width + next], 96U), 96U);
            if (px + at >= 0 && px + at < ink_w) ink_to[(py + row) * ink_w + px + at] = value;
        }
    }
    return 1;
}

/* A part drawn at build time (premultiplied ARGB), its top left at (x0,y0). */
static __attribute__((unused)) void fk_part(int x0, int y0, const u32 *part, int w, int h) {
    for (int row = 0; row < h; row++) {
        int y = y0 + row;
        if (y < ink_top || y >= ink_end) continue;
        u32 *out = ink_to + y * ink_w;
        for (int column = 0; column < w; column++) {
            u32 from = part[row * w + column], rest = 255U - (from >> 24);
            int x = x0 + column;
            if (rest == 255U || x < 0 || x >= ink_w) continue;
            if (!rest) {
                out[x] = from & 0xffffffU;
                continue;
            }
            u32 under = out[x];
            u32 rb = ((under & 0xff00ffU) * rest >> 8) & 0xff00ffU;
            u32 g = ((under & 0xff00U) * rest >> 8) & 0xff00U;
            out[x] = (from & 0xffffffU) + rb + g;
        }
    }
}

/* ---- the composed screen ---- */

static void fk_state(struct fk *s, int off, int t, int enter) {
    s->count = current_count();
    s->sel = selection < s->count ? selection : 0U;
    s->home = view == VIEW_MENU && !menu_page;
    s->off = off, s->t = t, s->enter = enter, s->step = fk_at.last_step;
    ink_where(&s->root, &s->level);
}

static void fk_compose(const struct fk *s) {
    u32 *to = fk_back[!fk_at.flip];
    ink_into(to, FW, FH);
    if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH) {
        ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
        ink_sheet(fk_scratch.sheet, 384, INK_HUE);
        ink_into(to, FW, FH);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(48 + y) * FW + (FW - INK_W) / 2 + x] = fk_scratch.sheet[y * INK_W + x];
        ink_fill((FW - INK_W) / 2, 44, (FW + INK_W) / 2, 48, INK_HUE, 256U);
        return;
    }
    lk_draw(s);
    ink_into(to, FW, FH);
    if (!s->count && view != VIEW_MENU) {
        char words[48];
        const char *text = ink_note(menu_word[WORD_LOADING], words, sizeof(words));
        int width = ink_width(&ink_mid, text);
        ink_box((FW - width) / 2 - 16, 200, (FW + width) / 2 + 16, 240, 9, INK_BACK);
        (void)ink_text(&ink_mid, (FW - width) / 2, 220, text, INK_TEXT, width + 4);
    }
    const char *note = selected_note();
    if (note) {
        char words[96];
        const char *shown = ink_note(note, words, sizeof(words));
        int width = ink_width(&ink_small, shown);
        if (width > 320) width = 320;
        ink_box(FW - width - 30, FH - 34, FW - 8, FH - 6, 9, INK_BACK);
        (void)ink_text(&ink_small, FW - width - 19, FH - 20, shown, INK_TEXT, 320);
    }
}

static void fk_frame_at(u64 now) {
    struct fk s;
    int off = 0, t = 256, enter = 256;
    if (fk_at.started && now < fk_at.started + LK_MS) {
        t = 256 - ink_ease(256, 0, (u32)(now - fk_at.started), LK_MS);
        off = fk_at.from_off * (256 - t) / 256;
    } else {
        fk_at.started = 0U;
    }
    if (fk_at.entered && now < fk_at.entered + LK_MS)
        enter = 256 - ink_ease(256, 0, (u32)(now - fk_at.entered), LK_MS);
    else
        fk_at.entered = 0U;
    fk_state(&s, off, t, enter);
#ifdef LK_SPINS
    s.spin = !off && now > fk_at.still + LK_SPINS ? (u32)(now - fk_at.still - LK_SPINS) : 0U;
#endif
    fk_compose(&s);
    ink_present(fk_back[!fk_at.flip], fk_back[fk_at.flip], fk_at.shown);
    fk_at.flip = !fk_at.flip;
}

static int look_frame(void) {
    u32 root, level, place;
    u64 now = boot_ms();
    int may, same;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = LK_MS && fk_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = fk_at.shown && view == fk_at.view && menu_page == fk_at.page && place == fk_at.place;
    if (same) {
        int by = (int)selection - (int)fk_at.chosen, count = (int)current_count();
        if (by) {
            fk_at.still = now;
            /* The shorter way round, for a look that shows a ring. */
            int round = by;
            if (round > count / 2) round -= count;
            if (round < -(count / 2)) round += count;
            fk_at.last_step = round > 0 ? 1 : -1;
            if (may && round <= 6 && round >= -6) {
                /* Never more than one row behind, from where the last movement
                 * had got to: held or paged, it stays calm. */
                int left = fk_at.started && now < fk_at.started + LK_MS
                               ? fk_at.from_off * ink_ease(256, 0, (u32)(now - fk_at.started), LK_MS) / 256
                               : 0;
                left -= (round > 0 ? 1 : -1) * 256;
                fk_at.from_off = left > 256 ? 256 : left < -256 ? -256 : left;
                fk_at.started = now - LK_FRAME_MS; /* the first frame shows the press */
            } else {
                fk_at.started = 0U;
            }
        }
    } else {
        fk_at.still = now;
        fk_at.last_step = 0, fk_at.from_off = 0, fk_at.started = 0U;
        fk_at.entered = may ? now - LK_FRAME_MS : 0U;
    }
    fk_at.view = view, fk_at.page = menu_page, fk_at.place = place;
    fk_at.chosen = selection;
    fk_frame_at(now);
    ink_show_foot(&fk_at.foot, fk_at.shown, level);
    fk_at.shown = 1;
    fk_at.next = now + LK_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(fk_back[1], FW, FH);
    lk_start();
    ink_show(fk_back[1], 0, FH);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

/* A look that reads pictures of its own defines LK_WORKS and lk_wants() and
 * lk_work(): one piece of reading at a time, once the buttons have rested. */
#ifdef LK_WORKS
static int lk_wants(void);
static int lk_work(void); /* 1: the screen changed */
static u64 fk_rest;
static void look_input(void) { fk_rest = boot_ms() + 150U; }
#else
static void look_input(void) {}
#endif

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
#ifdef LK_IDLE
    if (fk_at.shown && lk_idle_wanted()) return 0U;
#endif
    if (saver || menu_dim_level) return timeout_ms;
    if (!fk_at.started && !fk_at.entered) {
#ifdef LK_WORKS
        if (fk_at.shown && lk_wants()) {
            wait = fk_rest > now ? fk_rest - now : 0U;
            if (wait < timeout_ms) return wait;
        }
#endif
#ifdef LK_SPINS
        if (fk_at.shown && lk_spins()) {
            u64 from = fk_at.still + LK_SPINS > fk_at.next ? fk_at.still + LK_SPINS : fk_at.next;
            wait = from > now ? from - now : 0U;
            if (wait < timeout_ms) return wait;
        }
#endif
        return timeout_ms;
    }
    wait = fk_at.next > now ? fk_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now);
#ifdef LK_IDLE
    if (fk_at.shown && lk_idle_wanted()) {
        lk_idle();
        fk_frame_at(now);
        return;
    }
#endif
    if (saver || menu_dim_level) return;
    if (!fk_at.started && !fk_at.entered) {
#ifdef LK_WORKS
        if (fk_at.shown && now >= fk_rest && lk_wants() && look_screen() && lk_work()) fk_frame_at(now);
#endif
#ifdef LK_SPINS
        if (fk_at.shown && now >= fk_at.still + LK_SPINS && now >= fk_at.next && lk_spins() &&
            look_screen()) {
            fk_at.next = now + 2U * LK_FRAME_MS;
            (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
            fk_frame_at(now);
        }
#endif
        return;
    }
    if (now < fk_at.next) return;
    fk_at.next = now + LK_FRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    fk_frame_at(now);
}

#ifndef LK_OWN_PRESS
static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}
#endif

#if defined(LOOK_MOVES) && !defined(LK_OWN_MOVES)
static u32 lk_columns(void); /* of the grid on screen; 0: a list */
static int look_move(u32 code, int *direction, u32 *steps) {
    u32 columns, count = current_count(), at = selection, target = at;
    if (!look_screen() || !count || !(columns = lk_columns())) return 0;
    if (code == BTN_DPAD_LEFT) target = at ? at - 1U : count - 1U;
    else if (code == BTN_DPAD_RIGHT) target = at + 1U < count ? at + 1U : 0U;
    else if (code == BTN_DPAD_UP) {
        if (at >= columns) target = at - columns;
        else for (target = at; target + columns < count;) target += columns;
    } else if (code == BTN_DPAD_DOWN) {
        if (at + columns < count) target = at + columns;
        else if (at / columns < (count - 1U) / columns) target = count - 1U;
        else target = at % columns;
    } else return 0;
    *direction = target > at ? 1 : target < at ? -1 : 0;
    *steps = target > at ? target - at : at - target;
    return 1;
}
#endif

#ifdef LOOK_PANEL
/* The quick panel in the look's colours, in the menu's own letters. */
static void look_panel(struct quick_style *s) {
    s->back = INK_PAPER, s->edge = INK_TEXT, s->title_bar = INK_PAPER, s->title = INK_TEXT;
    s->line = INK_HUE, s->text = INK_TEXT, s->lit = INK_HUE, s->lit_ink = INK_PAPER;
    s->lit_bar = INK_HUE, s->quiet = INK_SOFT, s->badge = INK_TEXT, s->badge_ink = INK_PAPER;
    s->radius = LK_RADIUS, s->row_radius = LK_RADIUS / 2;
}
static int look_panel_glyph(int small, u8 c, struct quick_glyph *g) {
    (void)small, (void)c, (void)g;
    return 0;
}
#endif

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_screen()) return;
    ink_into(fk_back[1], FW, FH);
    ink_fill(0, 0, FW, FH, INK_PAPER, 256U);
    (void)fk_text_c(&ink_big, FW / 2, 210, goodbye_title(), INK_TEXT, FW - 40);
    ink_show(fk_back[1], 0, FH);
    goodbye_foot(FH);
}
#endif
