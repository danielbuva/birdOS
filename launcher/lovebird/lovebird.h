/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lovebird: the menu in two panels, made for a handheld that folds
 * (apps/lovebird/README.md). Above, what is chosen: its picture and what it
 * holds. Below, a tray of little doors. Between them a rail where two lovebirds
 * sit, always over the chosen door. A page with settings is a column of rows
 * in the tray instead. Nothing wakes at rest.
 *
 * The screen is composed anew in a buffer and only the lines that differ are
 * written. Built only as a look; part of bird-launcher.c. All drawing is our
 * own; the letters and icons are xmbird's generated tables, the helpers
 * fantail's draw.h. */

#define INK_PAPER 0xf7f0e3U
#define INK_TEXT 0x2f2736U
#define INK_SOFT 0x6f6271U
#define INK_BACK 0xe6dac4U
#include "../fantail/draw.h"

#define LV_COLS 5U
#define LV_CELLS 10U
#define LV_RAIL 250          /* where the upper panel ends */
#define LV_PANEL 210         /* the foot of the paper above; the birds sit under it */
#define LV_TRAY 270          /* the first row of doors */
#define LV_W 128
#define LV_H 76
#define LV_X 24
#define LV_PITCH 137
#define LV_ROWS 4U           /* rows of a page with settings */
#ifndef LV_HOP_MS
#define LV_HOP_MS 150U       /* 0: the birds and the doors jump */
#endif
#ifndef LV_PAGE_MS
#define LV_PAGE_MS 180U
#endif
#define LV_FRAME_MS 16U
#define LV_WHITE 0xfffdf8U

static u32 lv_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];
} lv_scratch;
static u32 lv_pictured;      /* the list whose games have shown a picture */

static struct {
    int shown, flip;
    u32 view, page, place, level, chosen;
    int bird;                /* where the birds are, x */
    int from_bird, to_bird;
    int slide, from_slide;   /* the tray, pixels from its place */
    int rise;
    u64 started, next, foot;
    u32 ms;
} lv_at;

static int lv_panel(void) { return view == VIEW_SEARCH || view == VIEW_CHOICES || view == VIEW_ADD; }

/* A page with settings is a column of rows: Left and Right change them. */
static int lv_column(void) {
    if (view != VIEW_MENU) return 0;
    for (u32 row = 0U; row < menu_row_count; row++) {
        u32 kind = menu_node[menu_row[row]].kind;
        if (kind == MENU_KIND_SETTING || kind == MENU_KIND_INFO) return 1;
    }
    return 0;
}

static int look_move(u32 code, int *direction, u32 *steps) {
    u32 count = current_count(), target = selection, cell, column, page, pages;
    if (lv_panel() || lv_column() || !look_screen() || !count) return 0;
    cell = selection % LV_CELLS, column = cell % LV_COLS, page = selection / LV_CELLS;
    pages = (count + LV_CELLS - 1U) / LV_CELLS;
    if (code == BTN_DPAD_RIGHT) {
        if (column + 1U < LV_COLS && selection + 1U < count) {
            target = selection + 1U;
        } else { /* the same row of the next tray */
            target = ((page + 1U) % pages) * LV_CELLS + cell - column;
            if (target >= count) target = (target / LV_CELLS) * LV_CELLS;
        }
    } else if (code == BTN_DPAD_LEFT) {
        if (column) {
            target = selection - 1U;
        } else {
            target = ((page + pages - 1U) % pages) * LV_CELLS + cell + LV_COLS - 1U;
            if (target >= count) target = count - 1U;
        }
    } else if (code == BTN_DPAD_UP || code == BTN_DPAD_DOWN) {
        if (cell >= LV_COLS) target = selection - LV_COLS;
        else if (selection + LV_COLS < count) target = selection + LV_COLS;
        else if (count - page * LV_CELLS > LV_COLS) target = count - 1U;
    } else if (code == H700_BTN_TL || code == H700_BTN_TR) {
        page = code == H700_BTN_TL ? (page + pages - 1U) % pages : (page + 1U) % pages;
        target = page * LV_CELLS + cell;
        if (target >= count) target = count - 1U;
    } else {
        return 0;
    }
    *direction = target > selection ? 1 : target < selection ? -1 : 0;
    *steps = target > selection ? target - selection : selection - target;
    return 1;
}

/* ---- shapes ---- */

/* A little door: a high round head, small corners at its foot. */
static void lv_door(int x0, int y0, int x1, int y1, u32 tone) {
    int head = 30, foot = 9;
    for (int y = y0; y < y1; y++) {
        int r = y - y0 < head ? head : foot;
        int d = y - y0 < head ? y0 + head - y : y1 - 1 - y < foot ? y - (y1 - 1 - foot) : 0;
        int in = 0;
        while (d && (r - in) * (r - in) + d * d > r * r + r) in++;
        ink_fill(x0 + in, y, x1 - in, y + 1, tone, 256U);
    }
}

/* Two letters at `times` their size: the cover of a game without a picture. */
static void lv_initials(int cx, int cy, const char *name, int times, u32 tone) {
    const struct xmb_glyph *glyph[2];
    u32 n = 0U;
    int width = 0, start = 1;
    if (ink_coded(name)) {
        ink_icon(cx, cy, XI_GAME, 24 * times, tone);
        return;
    }
    while (*name && n < 2U) {
        const char *at = name;
        u32 code = ink_utf8(&name);
        if (code == ' ' || code == '-' || code == '(') {
            start = 1;
            continue;
        }
        if (start) {
            glyph[n] = ink_next_glyph(&ink_big, &at);
            width += glyph[n++]->advance * times;
        }
        start = 0;
    }
    int pen = cx - width / 2, top = cy - ink_big.ascent * times * 55 / 100 - 2 * times;
    for (u32 i = 0U; i < n; i++) {
        const struct xmb_glyph *g = glyph[i];
        ink_mask(pen + g->left * times, top + g->top * times, ink_big.bits + g->at, g->width,
                 g->height, g->width * times, g->height * times, tone, 256U);
        pen += g->advance * times;
    }
}

/* A game's own two colours, from its name. */
static u32 lv_cover_tone(const char *name, u32 hue) {
    u32 seed = 0U;
    for (const char *at = name; *at; at++) seed = seed * 31U + (u8)*at;
    static const u32 with[] = {0x243a5eU, 0xf2a65aU, 0x6d2e5bU, 0x2f7d6dU, 0xd9534fU};
    return ink_mix(hue, with[seed % 5U], 110U + (seed >> 4) % 80U);
}

/* A centred text, or one from the left when it is too long. */
static void lv_centred(const struct ink_font *font, int cx, int y, const char *text, u32 tone,
                       int limit) {
    int width = ink_width(font, text);
    if (width > limit) width = limit;
    (void)ink_text(font, cx - width / 2, y, text, tone, limit);
}

/* A row's words. */
struct lv_row {
    const char *name, *value;
    char small[96], words[64];
    u32 item, hue;
    int muted, star;
};

static int lv_read(struct lv_row *r, u32 row, u32 hue, int home) {
    const char *value;
    r->item = item_on_row(row);
    r->name = item_name(r->item);
    if (!r->name) return 0;
    r->muted = view == VIEW_MENU && row_is_muted(row);
    value = ink_row_value(r->item, &r->name);
    r->star = !value && view != VIEW_FAVORITES && is_item_favorite(r->item);
    if (r->item >= ITEM_NODE && r->item < ITEM_SYSTEM) r->name = ink_title(r->name, r->small, sizeof(r->small));
    else if (r->item < ITEM_SYSTEM || r->item >= ITEM_CATEGORY) r->name = ink_name(r->name, r->small, sizeof(r->small));
    else r->name = ink_system(r->name, r->small, sizeof(r->small));
    r->value = value ? ink_title(value, r->words, sizeof(r->words)) : 0;
    r->hue = home ? ink_hue(r->item & ITEM_INDEX) : hue;
    if (r->muted) r->hue = ink_mix(r->hue, 0xa9a0a8U, 180U);
    return 1;
}

/* ---- the upper panel ---- */

/* The picture the launcher has read, into a w by h window. */
static void lv_picture(int x, int y, int w, int h) {
    int wide = (int)picture_width, high = (int)picture_height;
    art_draw(lv_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
    if (wide > w) high = high * w / wide, wide = w;
    if (high > h) wide = wide * h / high, high = h;
    if (wide < 1 || high < 1) return;
    int px = x + (w - wide) / 2, py = y + (h - high) / 2;
    u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
    ink_box(px - 7, py - 7, px + wide + 7, py + high + 7, 8, LV_WHITE);
    for (int row = 0; row < high; row++) {
        u32 up = (u32)row * sy >> 16, down = up + (up + 1U < picture_height);
        for (int at = 0; at < wide; at++) {
            u32 u = (u32)at * sx >> 16, next = u + (u + 1U < picture_width);
            const u32 *a = lv_scratch.art + up * picture_width, *b = lv_scratch.art + down * picture_width;
            ink_to[(py + row) * ink_w + px + at] =
                ink_mix(ink_mix(a[u], a[next], 128U), ink_mix(b[u], b[next], 128U), 128U);
        }
    }
}

/* What the chosen row holds, under its name. */
static void lv_holds(const struct lv_row *r, int x, int y, int w) {
    u32 item = r->item, muted = 0U, count;
    char words[96];
    u8 behind[MENU_ROWS_MAX];
    const struct menu_node *node = 0;
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
    if (node && node->kind == MENU_KIND_PAGE) {
        /* Its rows as small slips, two across. */
        count = menu_page_rows(item & ITEM_INDEX, behind, &muted);
        for (u32 i = 0U; i < count && i < (y > 110 ? 4U : 6U); i++) {
            int bx = x + (int)(i & 1U) * (w / 2), by = y + (int)(i / 2U) * 32;
            ink_box(bx, by, bx + w / 2 - 8, by + 26, 8, ink_mix(LV_WHITE, r->hue, 36U));
            (void)ink_text(&ink_small, bx + 10, by + 13,
                           ink_title(menu_node[behind[i]].label, words, sizeof(words)), INK_TEXT,
                           w / 2 - 24);
        }
    } else if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
               list_known(node->target)) {
        u32 n = append_number(words, 0U, list_count(node->target));
        words[n] = 0;
        ink_disc((float)(x + 34), (float)(y + 40), 34.0f, ink_mix(LV_WHITE, r->hue, 60U));
        lv_centred(&ink_big, x + 34, y + 40, words, INK_TEXT, 60);
    } else if (item < ITEM_MEDIA) {
        const char *system = ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                        sizeof(words));
        int width = ink_width(&ink_mid, system);
        if (width > w - 24) width = w - 24;
        ink_box(x, y, x + width + 24, y + 34, 10, ink_mix(LV_WHITE, r->hue, 50U));
        (void)ink_text(&ink_mid, x + 12, y + 17, system, INK_TEXT, width + 4);
    }
}

/* Each diagonal wallpaper stripe is constant until the next boundary.
 * The opaque paper above covers the broad middle of its bounding box. */
static void lv_wall_row(int left, int right, int y, u32 wall, u32 stripe) {
    int x = left;
    u32 phase = (u32)(x + y) / 36U;
    int next = (int)(phase + 1U) * 36 - y;
    while (x < right) {
        int end = next < right ? next : right;
        ink_fill(x, y, end, y + 1, phase & 1U ? stripe : wall, 256U);
        x = end;
        next += 36;
        phase++;
    }
}

static void lv_above(u32 root, u32 level, u32 hue, int home) {
    struct lv_row r;
    char words[96], crumb[64], count_words[32];
    u32 count = current_count();
    /* Wallpaper: the colour of the part of the menu, in soft stripes. */
    u32 wall = ink_mix(INK_PAPER, hue, 46U), stripe = ink_mix(INK_PAPER, hue, 62U);
    for (int y = 0; y < LV_RAIL; y++) {
        if (y >= 8 && y < LV_PANEL) {
            lv_wall_row(0, 28, y, wall, stripe);
            lv_wall_row(INK_SW - 28, INK_SW, y, wall, stripe);
        } else {
            lv_wall_row(0, INK_SW, y, wall, stripe);
        }
    }
    ink_box(12, 8, INK_SW - 12, LV_PANEL, 16, INK_PAPER);
    int status = ink_status(INK_SW - 26, 30, INK_SOFT);
    /* Where we are. */
    const char *place = !level ? ink_title(menu_node[MENU_NODE_HOME].label, words, sizeof(words)) : ink_place(root, words, sizeof(words));
    int px = 300;
    ink_box(px, 22, px + 10, 34, 3, hue);
    if (level > 1U) {
        const char *s = ink_title(menu_node[root].label, crumb, sizeof(crumb));
        int end = ink_text(&ink_small, px + 18, 28, s, INK_SOFT, 90);
        end = ink_text(&ink_small, end + 6, 28, "/", INK_SOFT, 12);
        (void)ink_text(&ink_small, end + 6, 28, place, INK_SOFT, status - end - 16);
    } else {
        (void)ink_text(&ink_small, px + 18, 28, place, INK_SOFT, status - px - 30);
    }
    if (!count || !lv_read(&r, selection, hue, home)) {
        if (view != VIEW_MENU)
            (void)ink_text(&ink_mid, 300, 100, ink_note(menu_word[WORD_LOADING], words, sizeof(words)),
                           INK_SOFT, 300);
        return;
    }
    /* The window. */
    int wx = 30, wy = 20, ww = 248, wh = 180;
    u32 list = view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U);
    if (r.item < ITEM_MEDIA && view_takes_pictures() && ink_picture_shown() &&
        picture_width <= 288U && picture_height <= 272U) {
        ink_box(wx, wy, wx + ww, wy + wh, 14, ink_mix(INK_PAPER, hue, 30U));
        lv_picture(wx + 10, wy + 9, ww - 20, wh - 18);
        lv_pictured = list;
    } else if (r.item < ITEM_MEDIA && view_takes_pictures() && picture_item != r.item &&
               lv_pictured == list) {
        ink_box(wx, wy, wx + ww, wy + wh, 14, ink_mix(INK_PAPER, hue, 30U));
    } else if (r.item < ITEM_MEDIA) {
        u32 tone = lv_cover_tone(r.name, r.hue);
        ink_box(wx, wy, wx + ww, wy + wh, 14, tone);
        ink_box(wx + 12, wy + 12, wx + ww - 12, wy + wh - 12, 10, ink_mix(tone, LV_WHITE, 36U));
        lv_initials(wx + ww / 2, wy + wh / 2, r.name, 4, LV_WHITE);
    } else {
        ink_box(wx, wy, wx + ww, wy + wh, 14, r.hue);
        ink_disc((float)(wx + ww / 2), (float)(wy + wh / 2), 70.0f, ink_mix(r.hue, LV_WHITE, 40U));
        ink_icon(wx + ww / 2, wy + wh / 2, ink_item_icon(r.item), 108, LV_WHITE);
    }
    /* Its name, on one line or two. */
    int x = 300, w = INK_SW - 28 - x, y = 60;
    const char *at = r.name;
    if (ink_width(&ink_big, at) > w && !ink_coded(at)) {
        char part[96];
        u32 n = 0U, cut = 0U;
        while (at[n] && n + 1U < sizeof(part)) {
            part[n] = at[n], n++, part[n] = 0;
            if (ink_width(&ink_big, part) > w) break;
            if (at[n] == ' ') cut = n;
        }
        if (cut) {
            part[cut] = 0;
            (void)ink_text(&ink_big, x, y, part, INK_TEXT, w);
            at += cut + 1U, y += 34;
        }
    }
    struct look_lines details;
    if (r.item < ITEM_MEDIA && ink_details(&details)) {
        (void)ink_text(&ink_small, x, 168, details.who, INK_TEXT, w);
        (void)ink_text(&ink_small, x, 188, details.what, INK_SOFT, w);
    }
    int end = ink_text(&ink_big, x, y, at, INK_TEXT, w - (r.star ? 30 : 0));
    if (r.star) ink_icon(end + 18, y, XI_STAR, 22, 0xd59a00U);
    y += 28;
    if (r.value) {
        (void)ink_text(&ink_mid, x, y + 6, r.value, INK_SOFT, w);
        y += 34;
    }
    lv_holds(&r, x, y, w);
    const char *note = selected_note();
    if (note) {
        char line[96];
        (void)ink_text(&ink_small, x, LV_PANEL - 16, ink_note(note, line, sizeof(line)), INK_SOFT, w);
    } else if (count > LV_CELLS) {
        u32 n = append_number(count_words, 0U, selection + 1U);
        count_words[n++] = ' ', count_words[n++] = '/', count_words[n++] = ' ';
        n = append_number(count_words, n, count);
        count_words[n] = 0;
        (void)ink_text(&ink_small, INK_SW - 28 - ink_width(&ink_small, count_words), LV_PANEL - 16,
                       count_words, INK_SOFT, 120);
    }
}

/* ---- the tray ---- */

static void lv_tray_wood(void) {
    for (int y = LV_RAIL; y < INK_FOOT; y++) {
        u32 tone = ((u32)(y - LV_RAIL) / 3U & 1U) ? 0x7a5a46U : 0x76563fU;
        ink_fill(0, y, INK_SW, y + 1, tone, 256U);
    }
}

/* The doors of one page, `slide` pixels aside and `rise` of 256 of their way up.
 * lift: how far the chosen door has come out, of 256. */
static void lv_doors(u32 hue, int home, int slide, int rise, int lift) {
    u32 count = current_count(), first = selection / LV_CELLS * LV_CELLS;
    struct lv_row r;
    for (u32 i = 0U; i < LV_CELLS && first + i < count; i++) {
        if (!lv_read(&r, first + i, hue, home)) continue;
        int chosen = first + i == selection;
        int x = LV_X + (int)(i % LV_COLS) * LV_PITCH + slide;
        int y = LV_TRAY + (int)(i / LV_COLS) * (LV_H + 8) + (256 - rise) * 40 / 256;
        if (chosen) {
            look_chosen(y - 11, y + LV_H + 5);
            y -= 6 * lift / 256;
            lv_door(x - 5, y - 5, x + LV_W + 5, y + LV_H + 5, LV_WHITE);
        } else {
            lv_door(x + 3, y + 4, x + LV_W + 3, y + LV_H + 4, 0x5c4231U);
        }
        u32 tone = r.item < ITEM_MEDIA ? lv_cover_tone(r.name, r.hue) : r.hue;
        lv_door(x, y, x + LV_W, y + LV_H, tone);
        if (r.value) {
            lv_centred(&ink_mid, x + LV_W / 2, y + 26, r.value, LV_WHITE, LV_W - 16);
        } else if (r.item < ITEM_MEDIA) {
            lv_initials(x + LV_W / 2, y + 27, r.name, 1, LV_WHITE);
        } else {
            ink_icon(x + LV_W / 2, y + 27, ink_item_icon(r.item), 34, LV_WHITE);
        }
        ink_fill(x + 4, y + LV_H - 26, x + LV_W - 4, y + LV_H - 4,
                 ink_mix(tone, 0x1b1420U, 90U), 256U);
        lv_centred(&ink_small, x + LV_W / 2, y + LV_H - 15, r.name, LV_WHITE, LV_W - 14);
        if (r.star) ink_icon(x + LV_W - 16, y + 24, XI_STAR, 15, 0xffe27aU);
    }
    /* A mark for each tray there is. */
    u32 pages = (count + LV_CELLS - 1U) / LV_CELLS;
    if (pages > 1U && pages <= 24U) {
        int x = INK_SW / 2 - (int)pages * 6;
        for (u32 p = 0U; p < pages; p++)
            ink_disc((float)(x + (int)p * 12), (float)(INK_FOOT - 3), 2.6f,
                     p == first / LV_CELLS ? LV_WHITE : 0xa98a74U);
    }
}

/* A page with settings: rows, the chosen one out. */
static void lv_rows(u32 hue) {
    u32 count = current_count();
    u32 first = count > LV_ROWS && selection >= LV_ROWS - 1U ? selection - (LV_ROWS - 2U) : 0U;
    struct lv_row r;
    if (first + LV_ROWS > count) first = count > LV_ROWS ? count - LV_ROWS : 0U;
    for (u32 i = 0U; i < LV_ROWS && first + i < count; i++) {
        if (!lv_read(&r, first + i, hue, 0)) continue;
        int chosen = first + i == selection;
        int y = 266 + (int)i * 43, x0 = 60, x1 = INK_SW - 60;
        if (chosen) look_chosen(y, y + 39);
        ink_box(x0 - (chosen ? 8 : 0), y, x1 + (chosen ? 8 : 0), y + 39, 12,
                chosen ? LV_WHITE : ink_mix(0x76563fU, LV_WHITE, 200U));
        ink_box(x0 + 6, y + 8, x0 + 28, y + 31, 7, r.hue);
        int right = x1 - 14;
        if (r.value) {
            int width = ink_width(&ink_mid, r.value);
            int turns = chosen && selected_kind() == MENU_KIND_SETTING;
            if (width > 220) width = 220;
            if (turns) (void)ink_text(&ink_mid, right - 12, y + 20, ">", r.hue, 16), right -= 22;
            (void)ink_text(&ink_mid, right - width, y + 20, r.value, INK_TEXT, width + 4);
            right -= width + 12;
            if (turns) (void)ink_text(&ink_mid, right - 10, y + 20, "<", r.hue, 16), right -= 22;
        }
        (void)ink_text(&ink_mid, x0 + 40, y + 20, r.name, r.muted ? INK_SOFT : INK_TEXT,
                       right - x0 - 46);
    }
}

/* ---- the rail and its two birds ---- */

/* One lovebird, its feet at (x, y), looking `way` (1 right, -1 left). */
static void lv_bird(float x, float y, float way) {
    ink_segment(x - way * 6.0f, y - 9.0f, x - way * 17.0f, y - 2.0f, 3.5f, 0x2f8f5bU); /* tail */
    ink_segment(x - way * 2.0f, y - 12.0f, x + way * 1.0f, y - 15.0f, 10.0f, 0x4fb86aU);
    ink_disc(x + way * 4.0f, y - 25.0f, 9.0f, 0xf59a6bU);
    ink_disc(x + way * 2.0f, y - 29.0f, 6.0f, 0xee6f55U);
    ink_segment(x - way * 6.0f, y - 15.0f, x - way * 2.0f, y - 9.0f, 4.5f, 0x3a9c63U); /* wing */
    ink_segment(x + way * 12.0f, y - 24.0f, x + way * 14.0f, y - 21.0f, 2.8f, 0xd8403cU); /* beak */
    ink_disc(x + way * 7.0f, y - 27.0f, 2.6f, LV_WHITE);
    ink_disc(x + way * 7.5f, y - 27.0f, 1.4f, 0x1b1420U);
}

static void lv_rail(int bird, int hop) {
    ink_fill(0, LV_RAIL - 2, INK_SW, LV_RAIL + 10, 0x4a3426U, 256U);
    ink_fill(0, LV_RAIL - 2, INK_SW, LV_RAIL, 0xb98f6eU, 256U);
    /* The two hinges of the fold. */
    for (int x = 110; x < INK_SW; x += 500) {
        ink_box(x - 36, LV_RAIL - 4, x + 36, LV_RAIL + 12, 7, 0xc9b79aU);
        ink_fill(x - 12, LV_RAIL - 4, x - 10, LV_RAIL + 12, 0x6e5a48U, 256U);
        ink_fill(x + 10, LV_RAIL - 4, x + 12, LV_RAIL + 12, 0x6e5a48U, 256U);
    }
    float y = (float)(LV_RAIL - 2 - hop);
    lv_bird((float)(bird - 17), y, 1.0f);
    lv_bird((float)(bird + 17), y, -1.0f);
}

/* Over the chosen door, or at the middle. */
static int lv_perch(void) {
    if (lv_panel() || lv_column() || !current_count()) return INK_SW / 2;
    return LV_X + (int)(selection % LV_COLS) * LV_PITCH + LV_W / 2;
}

/* The screen above the hints. `way`: how far a movement has come, of 256; the
 * tray `slide` pixels aside and `rise` of its way up. */
static void lv_compose(int way, int slide, int rise) {
    u32 *to = lv_back[!lv_at.flip];
    u32 root, level, hue;
    int home;
    ink_where(&root, &level);
    home = !level;
    hue = home && current_count() ? ink_hue(item_on_row(selection) & ITEM_INDEX)
          : root ? ink_hue(root) : 0x3a9c63U;
    ink_into(to, INK_SW, INK_FOOT);
    if (lv_panel()) {
        ink_fill(0, 0, INK_SW, INK_FOOT, ink_mix(INK_PAPER, hue, 110U), 256U);
        ink_sheet(lv_scratch.sheet, 384, hue);
        ink_into(to, INK_SW, INK_FOOT);
        ink_box((INK_SW - INK_W) / 2 - 8, 40, (INK_SW + INK_W) / 2 + 8, INK_FOOT, 14, LV_WHITE);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(48 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = lv_scratch.sheet[y * INK_W + x];
        (void)ink_status(INK_SW - 16, 22, INK_TEXT);
        return;
    }
    lv_above(root, level, hue, home);
    lv_tray_wood();
    if (lv_column()) lv_rows(hue);
    else lv_doors(hue, home, slide, rise, way);
    int bird = lv_at.from_bird + (lv_at.to_bird - lv_at.from_bird) * way / 256;
    lv_at.bird = bird;
    lv_rail(bird, way * (256 - way) / 900);
}

/* Keep the same scanline damage, comparing groups of eight pixels. */
static int lv_same_line(const u32 *a, const u32 *b) {
    const xrgb_quad *left = (const xrgb_quad *)a, *right = (const xrgb_quad *)b;
    for (int i = 0; i < INK_SW / 4; i += 2)
        if ((left[i] ^ right[i]) | (left[i+1] ^ right[i+1])) return 0;
    return 1;
}

static void lv_present(const u32 *to, const u32 *was, int shown) {
    for (int y = 0; y < INK_FOOT;) {
        if (shown && lv_same_line(to + y * INK_SW, was + y * INK_SW)) {
            y++;
            continue;
        }
        int from = y++;
        while (y < INK_FOOT &&
               (!shown || !lv_same_line(to + y * INK_SW, was + y * INK_SW))) y++;
        const xrgb_quad *in = (const xrgb_quad *)(to + from * INK_SW);
        volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)from * RG34XX_FB_STRIDE);
        for (int i = 0; i < INK_SW * (y - from) / 4; i += 2) {
            out[i] = in[i]; out[i+1] = in[i+1];
        }
        BIRD_PROFILE_RECTANGLE(0, from, INK_SW, y - from);
    }
    framebuffer_barrier();
}

static void lv_frame_at(u64 now) {
    int shown = lv_at.shown, way = 256, slide = 0, rise = 256;
    if (lv_at.started && now < lv_at.started + lv_at.ms) {
        u32 t = (u32)(now - lv_at.started);
        way = ink_ease(0, 256, t, lv_at.ms);
        slide = ink_ease(lv_at.from_slide, 0, t, lv_at.ms);
        rise = ink_ease(lv_at.rise, 256, t, lv_at.ms);
    } else {
        lv_at.started = 0U;
    }
    lv_at.slide = slide;
    lv_compose(way, slide, rise);
    lv_present(lv_back[!lv_at.flip], lv_back[lv_at.flip], shown);
    lv_at.flip = !lv_at.flip;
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
    may = lv_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = lv_at.shown && view == lv_at.view && menu_page == lv_at.page && place == lv_at.place;
    lv_at.to_bird = lv_perch();
    if (same) {
        if (selection != lv_at.chosen) {
            int turned = selection / LV_CELLS != lv_at.chosen / LV_CELLS && !lv_column() && !lv_panel();
            lv_at.from_bird = lv_at.bird;
            lv_at.from_slide = turned ? (selection > lv_at.chosen ? 200 : -200) : 0;
            lv_at.rise = 256;
            lv_at.ms = turned ? LV_PAGE_MS : LV_HOP_MS;
            /* One step already, so the first frame shows the press. */
            lv_at.started = may && lv_at.ms ? now - LV_FRAME_MS : 0U;
            if (turned) chime('1'); /* the tray's slide */
        }
    } else {
        lv_at.from_bird = lv_at.shown ? lv_at.bird : lv_at.to_bird;
        lv_at.from_slide = 0;
        lv_at.rise = 0;
        lv_at.ms = LV_PAGE_MS;
        lv_at.started = may && lv_at.ms && !lv_panel() ? now - LV_FRAME_MS : 0U;
    }
    lv_at.view = view, lv_at.page = menu_page, lv_at.place = place, lv_at.level = level;
    lv_at.chosen = selection;
    lv_frame_at(now);
    ink_show_foot(&lv_at.foot, lv_at.shown, level);
    lv_at.shown = 1;
    lv_at.next = now + LV_FRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the two panels, empty, and the birds. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(lv_back[1], INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, LV_RAIL, ink_mix(INK_PAPER, ink_hue(MENU_NODE_PLAY), 46U), 256U);
    ink_box(12, 8, INK_SW - 12, LV_PANEL, 16, INK_PAPER);
    lv_tray_wood();
    lv_rail(LV_X + LV_W / 2, 0);
    ink_show(lv_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

static int look_press(u32 code, int *redraw) {
    (void)code;
    *redraw = 0;
    return 0;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (!lv_at.started || saver || menu_dim_level) return timeout_ms;
    wait = lv_at.next > now ? lv_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (!lv_at.started || saver || menu_dim_level || now < lv_at.next) return;
    lv_at.next = now + LV_FRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    lv_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* Two panels like the handheld's: the name above on paper, and a little door
 * for each thing below. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    static const u32 hue[QUICK_ROWS] = {0xe0674fU, 0x3d8f86U, 0xd99a2bU, 0x4a6fb3U, 0x7a5598U, 0x4f6d7aU};
    char text[64];
    int h = 136 + v->count * 50, x0 = 180, x1 = 540, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0 - 4, top - 4, x1 + 4, bottom + 4, 26, INK_TEXT);
    ink_box(x0, top, x1, top + 74, 22, INK_PAPER);
    ink_box(x0, top + 80, x1, bottom, 22, INK_BACK);
    ink_text(&ink_big, x0 + 26, top + 38, v->title, INK_TEXT, 220);
    if (v->battery[0])
        ink_text(&ink_small, x1 - 24 - ink_width(&ink_small, v->battery), top + 38, v->battery, INK_SOFT, 80);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 112 + row * 50, lit = row == v->at;
        u32 door = lit ? hue[row] : ink_mix(INK_PAPER, hue[row], 40U);
        u32 tone = lit ? LV_WHITE : INK_TEXT;
        ink_box(x0 + 22, mid - 22, x1 - 22, mid + 23, 20, ink_mix(INK_BACK, INK_TEXT, 90U));
        ink_box(x0 + 24, mid - 21, x1 - 24, mid + 20, 18, door);
        ink_disc((float)(x0 + 46), (float)mid, 6.0f, lit ? LV_WHITE : hue[row]);
        ink_text(&ink_mid, x0 + 64, mid, ink_title(v->label[row], text, sizeof(text)), tone, 170);
        if (row == v->light) {
            int at = x1 - 34 - 16 - ink_width(&ink_small, v->value);
            ink_text(&ink_small, at, mid, v->value, tone, 80);
            ink_text(&ink_small, at - 16, mid, "<", tone, 20);
            ink_text(&ink_small, x1 - 34 - 10, mid, ">", tone, 20);
        }
    }
    int x = x0 + 30, y = bottom - 24;
    x = ink_text(&ink_small, x, y, "A  ", hue[0], 40);
    x = ink_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), INK_SOFT, 130) + 24;
    x = ink_text(&ink_small, x, y, "B  ", hue[0], 40);
    ink_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), INK_SOFT, 130);
    return (struct quick_rect){x0 - 4, top - 4, x1 + 4, bottom + 4};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(lv_back[1], INK_SW, INK_FOOT);
    (void)ink_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 130, goodbye_title(), INK_TEXT, 640);
    ink_show(lv_back[1], 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
