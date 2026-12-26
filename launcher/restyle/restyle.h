/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A trial (look.h): the parts every layout is made of, then the two layouts.
 * No layout names a color or a letter; each asks the theme. */
#include "colors.h"
#define INK_PAPER RS_PAPER
#define INK_TEXT RS_TEXT
#define INK_SOFT RS_SOFT
#define INK_BACK RS_PAPER
#define INK_HUE RS_ACCENT
#define LK_MS 0U
#define LK_RADIUS 8
#define LK_OWN_MOVES
#define LK_OWN_PRESS
#define LK_IDLE
#include "../flock/kit.h"
#include "../flock/finish.h"
#include "../flock/consoles.h"
#include "themes.h"

/* ---- the parts ---- */

/* A box with smooth round corners, `share` of 256 laid over what is there. */
static void rs_round(int x0, int y0, int x1, int y1, int r, u32 tone, u32 share) {
    if (r * 2 > y1 - y0) r = (y1 - y0) / 2;
    if (r * 2 > x1 - x0) r = (x1 - x0) / 2;
    if (r <= 0) {
        ink_fill(x0, y0, x1, y1, tone, share);
        return;
    }
    ink_fill(x0, y0 + r, x1, y1 - r, tone, share);
    for (int k = 0; k < r; k++) {
        int top = y0 + k, low = y1 - 1 - k;
        ink_fill(x0 + r, top, x1 - r, top + 1, tone, share);
        ink_fill(x0 + r, low, x1 - r, low + 1, tone, share);
        for (int c = 0; c < r; c++) {
            u32 in = 0U; /* of 16 points in the pixel, those inside the circle */
            for (int sy = 1; sy < 8; sy += 2)
                for (int sx = 1; sx < 8; sx += 2) {
                    int dx = (r - c) * 8 - sx, dy = (r - k) * 8 - sy;
                    in += dx * dx + dy * dy <= r * r * 64;
                }
            if (!in) continue;
            u32 a = share * in / 16U;
            ink_fill(x0 + c, top, x0 + c + 1, top + 1, tone, a);
            ink_fill(x1 - 1 - c, top, x1 - c, top + 1, tone, a);
            ink_fill(x0 + c, low, x0 + c + 1, low + 1, tone, a);
            ink_fill(x1 - 1 - c, low, x1 - c, low + 1, tone, a);
        }
    }
}

/* What a thing throws on the backdrop. Only what shows past the box is laid:
 * what lies under it is painted over a moment later. */
static void rs_shadow(int x0, int y0, int x1, int y1, int r, int lift) {
    if (rs_theme.hard) {
        int by = rs_theme.hard * lift / 2;
        ink_fill(x1, y0 + by, x1 + by, y1 + by, rs_theme.line, rs_theme.shade);
        ink_fill(x0 + by, y1, x1, y1 + by, rs_theme.line, rs_theme.shade);
        return;
    }
    u32 step = rs_theme.shade / 9U;
    for (int k = 0; k < 6; k++) {
        int grow = lift * 3 - k * lift, down = lift * 3;
        int l = x0 - grow, rt = x1 + grow, t = y0 - grow + down, low = y1 + grow + down;
        ink_fill(l + r, y1, rt - r, low, 0x000000U, step);      /* below */
        ink_fill(l, t + r, x0, y1, 0x000000U, step);            /* left */
        ink_fill(x1, t + r, rt, y1, 0x000000U, step);           /* right */
    }
}

/* A surface: its shadow, its edge, its face. */
static void rs_panel(int x0, int y0, int x1, int y1, int lift) {
    int r = rs_theme.radius, e = rs_theme.edge;
    if (lift) rs_shadow(x0, y0, x1, y1, r, lift);
    if (e) rs_round(x0 - e, y0 - e, x1 + e, y1 + e, r ? r + e : 0, rs_theme.line, 256U);
    rs_round(x0, y0, x1, y1, r, rs_theme.panel, rs_theme.panel_share);
}

static void rs_backdrop(void) {
    fk_gradient(0, 0, FW, FH, rs_theme.top, rs_theme.low);
    if (rs_theme.grain) fn_grain(0, 0, FW, FH, rs_theme.grain);
}

/* The mount round a picture that stands at (x,y), w by h; chosen: marked. */
static void rs_mount(int x, int y, int w, int h, int chosen) {
    int m = rs_theme.mat, e = rs_theme.edge, r = rs_theme.radius > 8 ? 8 : rs_theme.radius;
    int x0 = x - m, y0 = y - m, x1 = x + w + m, y1 = y + h + m;
    rs_shadow(x0, y0, x1, y1, r, chosen ? 3 : 1);
    if (chosen) {
        int k = e + 4;
        rs_round(x0 - k - 3, y0 - k - 3, x1 + k + 3, y1 + k + 3, r ? r + k + 3 : 0,
                 rs_theme.edge > 1 ? rs_theme.line : rs_theme.accent, 256U);
        rs_round(x0 - k, y0 - k, x1 + k, y1 + k, r ? r + k : 0, rs_theme.accent, 256U);
    }
    if (e) rs_round(x0 - e, y0 - e, x1 + e, y1 + e, r ? r + e : 0, rs_theme.line, 256U);
    if (m) rs_round(x0, y0, x1, y1, r, 0xfffdf8U, 256U);
}

/* A picture from memory into a box, its corners rounded as the theme's are. */
static void rs_blit(const u32 *from, int fw, int fh, int x, int y, int w, int h) {
    int r = rs_theme.mat ? 0 : rs_theme.radius > 8 ? 8 : rs_theme.radius;
    for (int row = 0; row < h; row++) {
        if (y + row < ink_top || y + row >= ink_end) continue;
        int d = row < r ? r - row : h - 1 - row < r ? row - (h - 1 - r) : 0, in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        if (w == fw && h == fh && x >= 0 && x + w <= ink_w) {
            u32 *out = ink_to + (y + row) * ink_w + x;
            const u32 *at = from + row * fw;
            for (int c = in; c < w - in; c++) out[c] = at[c];
            continue;
        }
        u32 sy = (u32)row * (u32)fh * 256U / (u32)h;
        const u32 *up = from + (sy >> 8) * (u32)fw;
        const u32 *down = (int)(sy >> 8) + 1 < fh ? up + fw : up;
        for (int c = in; c < w - in; c++) {
            u32 sx = (u32)c * (u32)fw * 256U / (u32)w, u = sx >> 8;
            u32 next = (int)u + 1 < fw ? u + 1U : u;
            if (x + c < 0 || x + c >= ink_w) continue;
            ink_to[(y + row) * ink_w + x + c] =
                ink_mix(ink_mix(up[u], up[next], sx & 255U), ink_mix(down[u], down[next], sx & 255U),
                        sy & 255U);
        }
    }
}

/* A game without a picture: its console on the console's color, mounted alike. */
static void rs_blank(u32 item, int x, int y, int w, int h, int chosen) {
    const char *code = catalog_system_name(catalog_entry_system(item));
    char words[96];
    rs_mount(x, y, w, h, chosen);
    rs_round(x, y, x + w, y + h, rs_theme.mat ? 0 : 8, bs_hue(code), 256U);
    bs_console(code, x + w / 2, y + h * 2 / 5, w / 2);
    (void)fk_text_c(rs_theme.note, x + w / 2, y + h - 16,
                    ink_name(catalog_entry_name(item), words, sizeof(words)), 0xffffffU, w - 10);
}

static void rs_head(const char *title, const struct fk *s) {
    char count[16];
    (void)ink_text(rs_theme.title, 24, 30, title, rs_theme.text, 440);
    (void)ink_status(FW - 20, 24, rs_theme.text);
    if (!s->home && s->count) {
        u32 n = append_number(count, 0U, s->sel + 1U);
        count[n++] = '/';
        n = append_number(count, n, s->count);
        count[n] = 0;
        (void)fk_text_r(rs_theme.note, FW - 24, 50, count, rs_theme.soft, 100);
    }
}

/* One row of a list, `chosen` marked in the theme's way. */
static void rs_row(u32 index, int x0, int x1, int y, int chosen) {
    struct fk_row row;
    if (!fk_row(index, &row)) return;
    u32 ink = rs_theme.text;
    if (chosen) {
        int r = rs_theme.radius > 10 ? 10 : rs_theme.radius;
        if (rs_theme.hard) {
            rs_round(x0 + 4, y - 13, x1 + 4, y + 21, 0, rs_theme.line, 256U);
            rs_round(x0 - 3, y - 20, x1 + 3, y + 20, 0, rs_theme.line, 256U);
        }
        rs_round(x0, y - 17, x1, y + 17, r, rs_theme.accent, 256U);
        ink = rs_theme.on_accent;
    } else if (rs_theme.edge == 1)
        ink_fill(x0 + 12, y + 18, x1 - 12, y + 19, rs_theme.line, 150U);
    ink_icon(x0 + 22, y, row.icon, 20, ink);
    int right = x1 - 12;
    if (row.value[0]) right = fk_text_r(rs_theme.note, right, y, row.value, ink, 200) - 10;
    else if (row.star) ink_icon(right - 6, y, XI_STAR, 14, chosen ? ink : rs_theme.accent), right -= 20;
    (void)ink_text(rs_theme.row, x0 + 44, y, row.name, row.muted ? rs_theme.soft : ink,
                   right - x0 - 44);
}

/* Rows that scroll with the chosen one. */
static void rs_rows(const struct fk *s, int x0, int x1, int y0, u32 room) {
    u32 first = s->sel > room / 2U ? s->sel - room / 2U : 0U;
    if (s->count > room && first > s->count - room) first = s->count - room;
    if (s->count <= room) first = 0U;
    for (u32 i = 0U; i < room && first + i < s->count; i++)
        rs_row(first + i, x0, x1, y0 + (int)i * 38, first + i == s->sel);
}

/* ---- pictures, for either view ---- */

#define RS_SLOTS 24U
#define RS_PIX 232
static struct { u32 item, stamp; int size, w, h; u32 pixel[RS_PIX * RS_PIX]; } rs_slot[RS_SLOTS];
static u32 rs_large[PICTURE_MAX_WIDTH * PICTURE_MAX_HEIGHT];
static u32 rs_want = ITEM_NONE, rs_stamp;
static int rs_want_size;

static int lk_idle_wanted(void) {
    if (look_about_due()) return 1;
    return rs_want != ITEM_NONE && pictures_installed && !saver && !menu_dim_level;
}

/* One cover, whole, kept in its own shape. */
static void lk_idle(void) {
    u32 item = rs_want, old = 0U, w = 0U, h = 0U;
    if (item == ITEM_NONE || !pictures_installed) {
        look_read_about();
        return;
    }
    rs_want = ITEM_NONE;
    for (u32 i = 1U; i < RS_SLOTS; i++)
        if (rs_slot[i].stamp < rs_slot[old].stamp) old = i;
    rs_slot[old].item = item + 1U, rs_slot[old].stamp = ++rs_stamp;
    rs_slot[old].w = rs_slot[old].h = 0;
    if (!look_read_picture(item, 0, picture_blocks, &w, &h) || w < 4U || h < 4U) return;
    art_draw(rs_large, w, picture_blocks, w, h);
    u32 long_side = w > h ? w : h, size = (u32)rs_want_size;
    int kw = (int)(w * size / long_side), kh = (int)(h * size / long_side);
    rs_slot[old].size = rs_want_size;
    for (int y = 0; y < kh; y++)
        for (int x = 0; x < kw; x++)
            rs_slot[old].pixel[y * kw + x] = rs_large[(u32)y * h / (u32)kh * w + (u32)x * w / (u32)kw];
    rs_slot[old].w = kw, rs_slot[old].h = kh;
}

/* A game in a square place `size` wide, standing on the place's lower edge. */
static void rs_cover(u32 item, int cx, int low, int size, int chosen) {
    int at = -1;
    for (u32 i = 0U; i < RS_SLOTS; i++)
        if (rs_slot[i].item == item + 1U && rs_slot[i].size == size) at = (int)i;
    if (at < 0 && rs_want == ITEM_NONE) rs_want = item, rs_want_size = size;
    if (at < 0 || !rs_slot[at].w) {
        rs_blank(item, cx - size * 2 / 5, low - size, size * 4 / 5, size, chosen);
        return;
    }
    rs_slot[at].stamp = ++rs_stamp;
    int w = rs_slot[at].w, h = rs_slot[at].h, kw = w, kh = h;
    rs_mount(cx - w / 2, low - h, w, h, chosen);
    rs_blit(rs_slot[at].pixel, kw, kh, cx - w / 2, low - h, w, h);
}

/* ---- the views: how one page's games are shown. Select goes to the next. ---- */

static u32 rs_listed = RS_LAYOUT == 2;

static int rs_is_root(u32 item) {
    u32 node = item & ITEM_INDEX;
    return item >= ITEM_NODE && item < ITEM_SYSTEM && node && node <= MENU_ROOTS;
}

static int rs_home(void) { return view == VIEW_MENU && !menu_page; }

static u32 rs_front(void) {
    u32 count = current_count(), front = count;
    if (!rs_home()) return count;
    while (front && rs_is_root(item_on_row(front - 1U))) front--;
    return front ? front : count;
}

static int rs_games(void) {
    return view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT ||
           view == VIEW_COLLECTION;
}

static int rs_as_grid(void) {
    if (RS_LAYOUT == 1 && rs_home()) return 1;
    return rs_games() && !rs_listed;
}

static void rs_dock(const struct fk *s, u32 front) {
    u32 n = s->count - front;
    if (!n) return;
    int step = 56, x = FW / 2 - (int)n * step / 2, y = 406;
    rs_panel(x - 8, y - 23, x + (int)n * step + 8, y + 23, 1);
    for (u32 i = 0U; i < n; i++) {
        int cx = x + (int)i * step + step / 2, lit = front + i == s->sel;
        if (lit) rs_round(cx - 23, y - 19, cx + 23, y + 19, rs_theme.radius > 10 ? 12 : rs_theme.radius,
                          rs_theme.accent, 256U);
        ink_icon(cx, y, ink_item_icon(item_on_row(front + i)), 26,
                 lit ? rs_theme.on_accent : rs_theme.text);
    }
}

static void rs_grid(const struct fk *s) {
    char words[96];
    u32 front = rs_front(), at = s->sel < front ? s->sel : 0U, first = at / 8U * 8U;
    int docked = front < s->count, size = docked ? 130 : 148;
    rs_head(ink_item_title(item_on_row(s->sel), words, sizeof(words)), s);
    for (int chosen = 0; chosen < 2; chosen++) /* the chosen one last, over its neighbours */
        for (u32 i = first; i < front && i < first + 8U; i++) {
            if ((i == s->sel) != chosen) continue;
            int cx = 108 + (int)((i - first) % 4U) * 168;
            int low = (docked ? 204 : 224) + (int)((i - first) / 4U) * (docked ? 160 : 184);
                        u32 item = item_on_row(i);
            if (item < ITEM_MEDIA) rs_cover(item, cx, low, size, chosen);
            else {
                rs_panel(cx - size / 2, low - size, cx + size / 2, low, chosen ? 3 : 1);
                ink_icon(cx, low - size / 2, ink_item_icon(item), size / 2, rs_theme.text);
            }
        }
    rs_dock(s, front);
}

static void rs_side(const struct fk *s) {
    struct fk_game game;
    char words[96], told[80];
    int x0 = 404, x1 = FW - 24, cx = (x0 + x1) / 2;
    u32 item = item_on_row(s->sel);
    rs_panel(x0, 66, x1, 420, 2);
    if (!fk_game(&game)) {
        ink_icon(cx, 200, ink_item_icon(item), 120, rs_theme.accent);
        (void)fk_text_c(rs_theme.title, cx, 310, ink_item_title(item, words, sizeof(words)),
                        rs_theme.text, x1 - x0 - 24);
        return;
    }
    rs_cover(item, cx, 318, 226, 0);
    (void)fk_text_c(rs_theme.row, cx, 346, game.name, rs_theme.text, x1 - x0 - 20);
    u32 n = 0U;
    const char *part[2] = {game.maker, game.year};
    for (u32 i = 0U; i < 2U; i++)
        if (part[i][0]) {
            if (n) told[n++] = ',', told[n++] = ' ';
            for (const char *c = part[i]; *c && n < 70U; c++) told[n++] = *c;
        }
    told[n] = 0;
    (void)fk_text_c(rs_theme.note, cx, 374, told[0] ? told : game.system, rs_theme.soft, x1 - x0 - 20);
    n = 0U;
    char players[20];
    part[0] = game.genre;
    part[1] = game.players[0] ? ink_note(game.players, players, sizeof(players)) : "";
    for (u32 i = 0U; i < 2U; i++)
        if (part[i][0]) {
            if (n) told[n++] = ',', told[n++] = ' ';
            for (const char *c = part[i]; *c && n < 70U; c++) told[n++] = *c;
        }
    told[n] = 0;
    (void)fk_text_c(rs_theme.note, cx, 398, told, rs_theme.soft, x1 - x0 - 20);
}

/* The consoles as a row, the chosen one large in the middle (layout 2's Home). */
static void rs_carousel(const struct fk *s) {
    char words[96], line[24];
    u32 front = rs_front(), at = s->sel < front ? s->sel : 0U;
    int inside = s->sel >= front;
    rs_head("Home", s);
    for (int k = -2; k <= 2; k++) {
        int i = (int)at + k, n = (int)front;
        if (n >= 5) i = (i + n) % n;
        else if (i < 0 || i >= n) continue;
        int cx = FW / 2 + k * 214, chosen = !k && !inside, half = chosen ? 112 : 76;
        u32 item = item_on_row((u32)i);
        rs_panel(cx - half, 196 - half, cx + half, 196 + half, chosen ? 3 : 1);
        if (item >= ITEM_SYSTEM && item < ITEM_CATEGORY)
            bs_console(catalog_system_name(item & ITEM_INDEX), cx, 196, half * 3 / 2);
        else ink_icon(cx, 196, ink_item_icon(item), half, rs_theme.accent);
    }
    u32 item = item_on_row(s->sel);
    (void)fk_text_c(rs_theme.title, FW / 2, 334, ink_item_title(item, words, sizeof(words)),
                    rs_theme.text, FW - 60);
    if (!inside && item >= ITEM_SYSTEM && item < ITEM_CATEGORY) {
        u32 games = catalog_system_entry_count(item & ITEM_INDEX);
        u32 m = append_number(line, 0U, games);
        for (const char *w = games == 1U ? " game" : " games"; *w; w++) line[m++] = *w;
        line[m] = 0;
        (void)fk_text_c(rs_theme.note, FW / 2, 364, line, rs_theme.soft, 300);
    }
    rs_dock(s, front);
}

static void lk_draw(const struct fk *s) {
    char words[96];
    rs_want = ITEM_NONE;
    rs_backdrop();
    if (!s->count) {
        rs_head(ink_place(s->root, words, sizeof(words)), s);
        return;
    }
    if (rs_as_grid()) {
        rs_grid(s);
        return;
    }
    if (RS_LAYOUT == 2 && rs_home()) {
        rs_carousel(s);
        return;
    }
    rs_head(rs_home() ? "Home" : ink_place(s->root, words, sizeof(words)), s);
    if (rs_games()) {
        rs_panel(24, 66, 384, 420, 1);
        rs_rows(s, 34, 374, 92, 9U);
        rs_side(s);
    } else {
        rs_panel(24, 66, FW - 24, 420, 1);
        rs_rows(s, 36, FW - 36, 92, 9U);
    }
}

static int look_press(u32 code, int *redraw) {
    *redraw = 0;
    if (code != BTN_SELECT || !rs_games() || !look_screen()) return 0;
    rs_listed ^= 1U; /* the chosen game stays chosen */
    fk_at.view = ~0U;
    *redraw = 1;
    return 1;
}

static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), at = selection, to = at;
    if (!look_screen() || !count) return 0;
    u32 front = rs_front();
    int up = code == BTN_DPAD_UP, down = code == BTN_DPAD_DOWN;
    int row = rs_as_grid(), ring = RS_LAYOUT == 2 && rs_home();
    if (!row && !ring) return 0;
    if (code == BTN_DPAD_LEFT) to = at ? at - 1U : count - 1U;
    else if (code == BTN_DPAD_RIGHT) to = at + 1U < count ? at + 1U : 0U;
    else if (up) to = at >= front ? (ring ? 0U : front - 1U) : row && at >= 4U ? at - 4U : at;
    else if (down)
        to = at >= front ? at : row && at + 4U < front ? at + 4U : front < count ? front : at;
    else return 0;
    *direction = to > at ? 1 : to < at ? -1 : 0;
    *steps = to > at ? to - at : at - to;
    return 1;
}

static void lk_start(void) { rs_backdrop(); }
