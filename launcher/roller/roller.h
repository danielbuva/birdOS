/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roller: the menu as a pinball table (apps/roller/README.md). The nine roots
 * are nine bumpers. Inside one, the rows are lit inserts down the playfield and
 * the ball stands at the chosen one; the backbox above spells where you are in
 * dots. A press lights the next lamp at once and the ball rolls after it.
 * Nothing wakes at rest.
 *
 * The table under the lamps is drawn once for each place and copied; only the
 * screen lines that differ from the last frame are written. Built only as a
 * look; part of bird-launcher.c. All drawing is our own; the smooth letters and
 * icons are xmbird's generated tables, the dots are the menu's own letters. */

#define INK_PAPER 0x171a33U
#define INK_TEXT 0xf4f1ffU
#define INK_SOFT 0x8f8cb8U
#define INK_BACK 0x0c0d1aU
#include "../fantail/draw.h"

#define RLHEAD 72           /* the backbox */
#define RLPITCH 43
#define RLROWS 8
#define RLY0 108            /* the first lamp */
#define RLX 84              /* the lamps */
#define RLLANE 36           /* where the ball runs */
#define RLBOARD 478
#ifndef RLROLL_MS
#define RLROLL_MS 130U
#endif
#ifndef RLSERVE_MS
#define RLSERVE_MS 180U     /* into a new table */
#endif
#define RLFRAME_MS 16U
#define RLAMBER 0xffa31aU
#define RLWHITE 0xfffdf7U

static u32 rl_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 rl_table[INK_SW * INK_FOOT] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 364];
    u32 art[288 * 272];
} rl_scratch;
static u32 rl_pictured;

static struct {
    int shown, flip;
    u32 view, page, place, level;
    u64 table;              /* what rl_table holds */
    int x, y;               /* the ball, as last drawn */
    int from_x, from_y, to_x, to_y, arc;
    u32 serve;              /* a new table rolls in */
    u64 started, next, foot;
} rl_at;

/* The point case of ink_segment: the projection onto a zero-length
 * segment is zero, so calculate only the distance to its centre. */
static void rl_disc(float ax, float ay, float r, u32 tone) {
    int x0 = (int)(ax - r - 1.0f), x1 = (int)(ax + r + 2.0f);
    int y0 = (int)(ay - r - 1.0f), y1 = (int)(ay + r + 2.0f);
    float in = r > 0.5f ? (r - 0.5f) * (r - 0.5f) : 0.0f;
    float out = (r + 0.5f) * (r + 0.5f);
    if (x0 < 0) x0 = 0;
    if (y0 < ink_top) y0 = ink_top;
    if (x1 > ink_w) x1 = ink_w;
    if (y1 > ink_end) y1 = ink_end;
    for (int y = y0; y < y1; y++) {
        u32 *row = ink_to + y * ink_w;
        float py = (float)y + 0.5f - ay;
        for (int x = x0; x < x1; x++) {
            float px = (float)x + 0.5f - ax;
            float d = px * px + py * py;
            if (d >= out) continue;
            if (d <= in) row[x] = tone;
            else row[x] = ink_mix(row[x], tone, (u32)((r + 0.5f - ink_sqrt(d)) * 256.0f));
        }
    }
}

/* ---- dots ---- */

/* A text in the menu's own letters, each pixel a lamp of the dot display.
 * Returns the width taken. */
static int rl_dots(int x, int y, const char *text, int pitch, u32 tone, int limit) {
    volatile u8 *display = fb;
    u32 fits = (u32)(limit / (6 * pitch));
    int width;
    if (!fits) return 0;
    for (u32 i = 0U; i < INK_SW * 16U; i++) ink_line_of_text[i] = 0U;
    fb = (volatile u8 *)ink_line_of_text;
    width = (int)string_length(text);
    if (width > (int)fits && fits >= 3U) {
        u32 prefix = fits - 3U;
        /* Never leave the first byte of a wide-language glyph on its own. */
        if (prefix && menu_glyphs && (u8)text[prefix - 1U] > menu_glyphs[0] &&
            (u8)text[prefix - 1U] < 0x20U) prefix--;
        draw_text_limited(0, 3, text, 1, 1U, prefix);
        draw_text((int)prefix * 6, 3, "...", 1, 1U);
        width = (int)prefix + 3;
    } else {
        draw_text_limited(0, 3, text, 1, 1U, fits);
        if (width > (int)fits) width = (int)fits;
    }
    fb = display;
    width *= 6;
    for (int row = 0; row < 16; row++)
        for (int column = 0; column < width; column++)
            if (ink_line_of_text[row * INK_SW + column])
                rl_disc((float)(x + column * pitch), (float)(y + (row - 6) * pitch),
                         (float)pitch * 0.46f, tone);
    return width * pitch;
}

static void rl_panel(int x0, int y0, int x1, int y1) {
    ink_box(x0, y0, x1, y1, 10, 0x0a0806U);
    /* The unlit lamps of the display. */
    for (int y = y0 + 6; y < y1 - 4; y += 5)
        for (int x = x0 + 6; x < x1 - 4; x += 5) ink_fill(x, y, x + 2, y + 2, 0x241a0cU, 256U);
}

/* ---- the table ---- */

static void rl_ring(float x, float y, float r, float thick, u32 tone, u32 inner) {
    rl_disc(x, y, r, tone);
    rl_disc(x, y, r - thick, inner);
}

static void rl_scatter(u32 hue) {
    static const short star[][3] = {
        {140, 90, 2}, {452, 120, 3}, {690, 96, 2}, {610, 410, 3}, {300, 420, 2}, {24, 260, 2},
        {704, 250, 3}, {420, 396, 2}, {160, 404, 2}, {560, 90, 2},
    };
    for (u32 i = 0U; i < sizeof(star) / sizeof(star[0]); i++)
        rl_disc(star[i][0], star[i][1], (float)star[i][2], ink_mix(INK_PAPER, hue, 140U));
}

/* How far the arc of lamps stands out at its n-th place. */
static int rl_bend(int n) {
    int off = 2 * n - (RLROWS - 1);
    return (49 - off * off) * 3 / 4;
}

/* An arc as short straight pieces, from the top of a circle: `from` to `to` in
 * sixteenths of its half width. */
static void rl_arc(float cx, float cy, float rx, float ry, int from, int to, float thick, u32 tone) {
    float px = 0.0f, py = 0.0f;
    for (int i = from; i <= to; i++) {
        float t = (float)i / 16.0f, x = cx + rx * t, y = cy - ry * ink_sqrt(1.0f - t * t);
        if (i > from) ink_segment(px, py, x, y, thick, tone);
        px = x, py = y;
    }
}

/* A slingshot: the rubber triangle above a flipper. */
static void rl_sling(float x0, float x1, u32 hue) {
    u32 rubber = ink_mix(INK_PAPER, RLWHITE, 150U), fill = ink_mix(INK_PAPER, hue, 90U);
    for (int i = 0; i <= 8; i++)
        ink_segment(x0, 300.0f + (float)i * 8.0f, x0 + (x1 - x0) * (float)i / 8.0f, 364.0f, 6.0f, fill);
    ink_segment(x0, 298, x1, 366, 3.0f, rubber);
    ink_segment(x0, 298, x0, 366, 3.0f, rubber);
    ink_segment(x0, 366, x1, 366, 3.0f, rubber);
    rl_disc(x0, 298, 5.0f, hue);
    rl_disc(x1, 366, 5.0f, hue);
    rl_disc(x0, 366, 5.0f, hue);
}

/* An arrow insert, pointing up. */
static void rl_arrow(float x, float y, float size, u32 tone) {
    for (int i = 0; i < (int)size; i++) {
        float half = (float)i * 0.62f;
        ink_segment(x - half, y + (float)i, x + half, y + (float)i, 0.9f, tone);
    }
}

/* The playfield: its colour, the rails and the flippers. */
static void rl_draw_table(u32 hue, int home) {
    u32 deep = ink_mix(INK_PAPER, hue, 26U), rail = ink_mix(INK_PAPER, RLWHITE, 90U);
    ink_into(rl_table, INK_SW, INK_FOOT);
    for (int y = 0; y < INK_FOOT; y++)
        ink_fill(0, y, INK_SW, y + 1, ink_mix(deep, INK_BACK, (u32)(y * 200 / INK_FOOT)), 256U);
    rl_scatter(hue);
    ink_segment(8, RLHEAD + 60, 8, INK_FOOT - 40, 3.0f, rail);
    ink_segment(INK_SW - 8, RLHEAD + 60, INK_SW - 8, INK_FOOT - 40, 3.0f, rail);
    /* The rails bend round the top corners. */
    rl_arc(70, RLHEAD + 60, 62, 52, -16, 0, 3.0f, rail);
    rl_arc(INK_SW - 70, RLHEAD + 60, 62, 52, 0, 16, 3.0f, rail);
    ink_segment(8, INK_FOOT - 40, 46, INK_FOOT, 3.0f, rail);
    ink_segment(INK_SW - 8, INK_FOOT - 40, INK_SW - 46, INK_FOOT, 3.0f, rail);
    if (home) {
        /* The orbit over the bumpers, slingshots, flippers and the arrows. */
        rl_arc(360, RLHEAD + 250, 340, 242, -14, 14, 2.0f, ink_mix(INK_PAPER, hue, 110U));
        rl_sling(40, 84, hue);
        rl_sling(INK_SW - 40, INK_SW - 84, hue);
        ink_segment(56, 392, 120, 428, 10.0f, hue);
        ink_segment(INK_SW - 56, 392, INK_SW - 120, 428, 10.0f, hue);
        rl_disc(56, 392, 4.0f, RLWHITE);
        rl_disc(INK_SW - 56, 392, 4.0f, RLWHITE);
        for (int i = 0; i < 3; i++) {
            rl_arrow(586.0f, 196.0f + (float)i * 22.0f, 14.0f, ink_mix(INK_PAPER, RLAMBER, 90U + (u32)i * 40U));
            rl_arrow(134.0f, 196.0f + (float)i * 22.0f, 14.0f, ink_mix(INK_PAPER, RLAMBER, 90U + (u32)i * 40U));
        }
    } else {
        /* The lane the ball runs in, and the arc the lamps follow. */
        float px = 0.0f, py = 0.0f;
        for (int n = 0; n < RLROWS; n++) {
            float x = (float)(RLLANE + rl_bend(n)), y = (float)(RLY0 + n * RLPITCH);
            if (n) {
                ink_segment(px + 20.0f, py, x + 20.0f, y, 2.0f, ink_mix(INK_PAPER, hue, 130U));
                ink_segment(px - 20.0f, py, x - 20.0f, y, 2.0f, ink_mix(INK_PAPER, hue, 130U));
            }
            px = x, py = y;
        }
    }
}

static void rl_ball(float x, float y) {
    rl_disc(x + 3, y + 5, 12.0f, 0x05050bU);
    rl_disc(x, y, 12.0f, 0x6f7486U);
    rl_disc(x - 1, y - 1, 10.0f, 0xaeb3c4U);
    rl_disc(x - 3, y - 3, 6.0f, 0xe2e6f0U);
    rl_disc(x - 4, y - 5, 2.5f, RLWHITE);
}

/* Light falling around a lit lamp. */
static void rl_glow(int cx, int cy, int r, u32 tone) {
    int rr = r * r, inv = (128 << 16) / rr;
    int left = cx - r < 0 ? 0 : cx - r;
    int right = cx + r > ink_w ? ink_w : cx + r;
    int top = cy - r < ink_top ? ink_top : cy - r;
    int bottom = cy + r > ink_end ? ink_end : cy + r;
    for (int y = top; y < bottom; y++) {
        int dy = y - cy, room = rr - dy * dy;
        u32 *row = ink_to + y * ink_w;
        for (int x = left; x < right; x++) {
            int dx = x - cx, shade = room - dx * dx;
            if (shade <= 0) continue;
            row[x] = ink_mix(row[x], tone, (u32)(shade * inv >> 16));
        }
    }
}

/* ---- Home ---- */

static void rl_bumper_at(u32 i, int *x, int *y) {
    *x = 200 + (int)(i % 3U) * 160;
    *y = 124 + (int)(i / 3U) * 114;
}

#define COVER_PIX 66U /* the cap of a bumper */
#define COVER_SLOTS 12U
#include "../bird-covers.h"

static void rl_home(void) {
    u32 count = view == VIEW_MENU && !menu_page ? menu_row_count : 0U;
    if (count > 9U) count = 9U;
    for (u32 i = 0U; i < count; i++) {
        int x, y, lit = i == selection, muted = row_is_muted(i);
        u32 node = menu_row[i], hue = ink_hue(node), cap;
        char words[32];
        const char *name = ink_title(menu_node[node].label, words, sizeof(words));
        int width = ink_width(&ink_small, name);
        if (width > 130) width = 130;
        rl_bumper_at(i, &x, &y);
        cap = lit ? hue : ink_mix(INK_PAPER, hue, muted ? 60U : 120U);
        if (lit) look_chosen(y - 56, y + 60);
        if (lit) rl_glow(x, y, 70, hue);
        if (lit) {
            static const signed char round[12][2] = {{0, -52}, {26, -45}, {45, -26}, {52, 0}, {45, 26}, {26, 45},
                                                     {0, 52}, {-26, 45}, {-45, 26}, {-52, 0}, {-45, -26}, {-26, -45}};
            for (u32 n = 0U; n < 12U; n++)
                rl_disc(x + round[n][0], y + round[n][1], 3.5f, n & 1U ? RLAMBER : RLWHITE);
        }
        rl_ring((float)x, (float)y, 42.0f, 4.0f, lit ? RLWHITE : ink_mix(INK_PAPER, RLWHITE, 110U),
                0x0e0f1eU);
        rl_disc(x, y, 33.0f, cap);
        const u32 *cover = cover_of(item_on_row(i));
        if (cover)
            cover_put(ink_to, ink_w, 0, ink_top, ink_w, ink_end, x - 33, y - 33, 33, cover);
        else
            ink_icon(x, y - 1, ink_node_icon(node), 38, lit ? RLWHITE : ink_mix(cap, RLWHITE, 170U));
        ink_box(x - width / 2 - 9, y + 38, x + width / 2 + 9, y + 60, 10,
                lit ? RLWHITE : 0x0a0b16U);
        (void)ink_text(&ink_small, x - width / 2, y + 49, name,
                       lit ? 0x14152aU : muted ? INK_SOFT : INK_TEXT, width);
    }
}

/* ---- a table of lamps ---- */

static int rl_first(u32 count, u32 lit) {
    int first = (int)lit - 3;
    if (first > (int)count - RLROWS) first = (int)count - RLROWS;
    return first < 0 ? 0 : first;
}

static int rl_leads(u32 item) {
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
        u32 kind = menu_node[item & ITEM_INDEX].kind;
        return kind == MENU_KIND_PAGE || kind == MENU_KIND_LIST;
    }
    return item >= ITEM_SYSTEM;
}

static void rl_lamps(u32 hue) {
    u32 count = current_count();
    int first = rl_first(count, selection);
    for (int n = 0; n < RLROWS && first + n < (int)count; n++) {
        u32 row = (u32)(first + n), item = item_on_row(row), ink, off;
        int y = RLY0 + n * RLPITCH, lamp = RLX + rl_bend(n), x = lamp + 28, right = RLBOARD - 24;
        int lit = row == selection, muted, star;
        const char *name = item_name(item), *value = 0;
        char small[96], value_words[64];
        if (!name) continue;
        muted = view == VIEW_MENU && row_is_muted(row);
        value = ink_row_value(item, &name);
        star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, small, sizeof(small));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, small, sizeof(small));
        else name = ink_system(name, small, sizeof(small));
        ink = lit ? 0x14152aU : muted ? INK_SOFT : INK_TEXT;
        if (lit) {
            /* The insert: an arrow of light under the name. */
            look_chosen(y - 19, y + 20);
            rl_glow(lamp, y, 36, hue);
            ink_box(lamp + 16, y - 19, right + 10, y + 20, 19, ink_mix(hue, RLWHITE, 190U));
        }
        off = lit ? RLWHITE : ink_mix(INK_PAPER, hue, muted ? 50U : 130U);
        rl_ring((float)lamp, (float)y, 13.0f, 2.0f, ink_mix(INK_PAPER, RLWHITE, 120U), off);
        if (lit) rl_disc(lamp, y, 7.0f, hue);
        if (value) {
            const char *shown = ink_title(value, value_words, sizeof(value_words));
            int width = ink_width(&ink_mid, shown);
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            if (width > 160) width = 160;
            if (chevrons) {
                (void)ink_text(&ink_mid, right - 12, y, ">", ink, 16);
                (void)ink_text(&ink_mid, right - 32 - width, y, "<", ink, 16);
                right -= 16;
            }
            (void)ink_text(&ink_mid, right - width, y, shown, lit ? ink : INK_SOFT, width + 4);
            right -= width + (chevrons ? 28 : 14);
        } else if (rl_leads(item)) {
            for (int i = 0; i < 7; i++) {
                ink_fill(right - 8 + i, y - 7 + i, right - 5 + i, y - 6 + i, ink, 256U);
                ink_fill(right - 8 + i, y + 6 - i, right - 5 + i, y + 7 - i, ink, 256U);
            }
            right -= 20;
        }
        {
            int end = ink_text(&ink_mid, x, y, name, ink, right - x - (star ? 26 : 0));
            if (star) ink_icon(end + 16, y, XI_STAR, 17, lit ? 0xc47a00U : 0xffd04aU);
        }
    }
    if (first > 0) rl_disc(RLX, RLY0 - 24, 3.0f, INK_SOFT);
    if (first + RLROWS < (int)count) rl_disc(RLX, RLY0 + RLROWS * RLPITCH - 18, 3.0f, INK_SOFT);
}

/* The card beside the lamps: the game's picture, or what opens from here. */
static void rl_board(u32 hue) {
    u32 count = current_count(), item = count ? item_on_row(selection) : ITEM_NONE;
    int x = RLBOARD, w = 224, top = RLHEAD + 20, bottom = INK_FOOT - 22;
    u32 place = view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U);
    char words[96], small[48];
    if (item == ITEM_NONE || !item_name(item)) return;
    ink_box(x, top, x + w, bottom, 14, ink_mix(INK_PAPER, hue, 190U));
    ink_box(x + 4, top + 4, x + w - 4, bottom - 4, 11, 0x0f1022U);
    struct look_lines details;
    if (ink_details(&details)) {
        ink_details_centred(&details, &ink_small, x + w / 2, bottom - 40, w - 20, RLAMBER, INK_SOFT);
        bottom -= 50;
    }
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) {
        int wide = (int)picture_width, high = (int)picture_height;
        art_draw(rl_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
        if (wide > 204) high = high * 204 / wide, wide = 204;
        if (high > bottom - top - 12) wide = wide * (bottom - top - 12) / high, high = bottom - top - 12;
        int px = x + (w - wide) / 2, py = (top + bottom - high) / 2;
        u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
        for (int y = 0; y < high; y++) {
            u32 up = (u32)y * sy >> 16;
            u32 down = up + (wide < (int)picture_width && up + 1U < picture_height);
            for (int at = 0; at < wide; at++) {
                u32 u = (u32)at * sx >> 16;
                u32 next = u + (wide < (int)picture_width && u + 1U < picture_width);
                const u32 *art = rl_scratch.art;
                ink_to[(py + y) * ink_w + px + at] =
                    ink_mix(ink_mix(art[up * picture_width + u], art[up * picture_width + next], 128U),
                            ink_mix(art[down * picture_width + u], art[down * picture_width + next], 128U),
                            128U);
            }
        }
        rl_pictured = place;
    } else if (!(item < ITEM_MEDIA && view_takes_pictures() && rl_pictured == place && picture_item != item)) {
        const struct menu_node *node = 0;
        u32 behind_count = 0U, muted = 0U;
        u8 behind[MENU_ROWS_MAX];
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
        if (node && node->kind == MENU_KIND_PAGE)
            behind_count = menu_page_rows(item & ITEM_INDEX, behind, &muted);
        else if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
                 list_known(node->target))
            behind_count = list_count(node->target);
        if (node && node->kind == MENU_KIND_PAGE && behind_count) {
            /* Its lamps, unlit, before you drop in. */
            int n = behind_count > 9U ? 9 : (int)behind_count;
            int y = (top + bottom) / 2 - (n - 1) * 16;
            for (int i = 0; i < n; i++, y += 32) {
                rl_ring((float)(x + 24), (float)y, 8.0f, 2.0f, ink_mix(INK_PAPER, RLWHITE, 110U),
                        ink_mix(INK_PAPER, hue, 130U));
                (void)ink_text(&ink_small, x + 42, y,
                               ink_title(menu_node[behind[i]].label, words, sizeof(words)), INK_TEXT,
                               w - 54);
            }
        } else {
            rl_glow(x + w / 2, top + 108, 100, hue);
            ink_icon(x + w / 2, top + 108, ink_item_icon(item), 84, RLWHITE);
            if (behind_count) {
                u32 n = append_number(small, 0U, behind_count);
                small[n] = 0;
                (void)rl_dots(x + (w - (int)n * 6 * 6) / 2 + 3, bottom - 76, small, 6, RLAMBER, w - 16);
            } else if (item < ITEM_MEDIA) {
                const char *system = ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                                sizeof(words));
                const struct ink_font *font = ink_width(&ink_mid, system) > w - 24 ? &ink_small : &ink_mid;
                int width = ink_width(font, system);
                if (width > w - 24) width = w - 24;
                (void)ink_text(font, x + (w - width) / 2, bottom - 64, system, INK_TEXT, width + 4);
            }
        }
    }
    {
        const char *note = selected_note();
        if (note) {
            const char *shown = ink_note(note, words, sizeof(words));
            int width = ink_width(&ink_small, shown);
            if (width > w - 20) width = w - 20;
            (void)ink_text(&ink_small, x + (w - width) / 2, bottom - 20, shown, RLAMBER, width + 4);
        }
    }
}

/* The backbox: where you are, in dots. */
static void rl_backbox(u32 root, u32 level) {
    char words[96];
    u32 count = current_count();
    int status;
    ink_fill(0, 0, INK_SW, RLHEAD, INK_BACK, 256U);
    rl_panel(8, 6, INK_SW - 8, RLHEAD - 4);
    status = ink_status(INK_SW - 20, 22, RLAMBER);
    (void)status;
    if (!level) {
#ifdef BIRD_GOODBYE
        (void)rl_dots(28, 37, LOOK_SAYS("HOME"), 5, RLAMBER, 480);
#else
        (void)rl_dots(28, 37, menu_node[MENU_NODE_HOME].label, 5, RLAMBER, 480);
#endif
    } else {
        /* The menu's own capitals: what the display would spell. */
        const char *head = view == VIEW_GAMES && active_system != ports_system(&catalog)
                               ? catalog_system_name(active_system)
                           : view == VIEW_COLLECTION ? open_name
                           : view == VIEW_MEDIA_ENTRIES ? item_name(ITEM_CATEGORY | active_media_category)
                           : menu_node[view == VIEW_MENU ? (menu_page ? menu_page : root)
                                                         : view_node()].label;
        (void)rl_dots(28, 37, head, 5, RLAMBER, 500);
    }
    if (level && count > RLROWS && view != VIEW_SEARCH && view != VIEW_CHOICES && view != VIEW_ADD) {
        u32 length = append_number(words, 0U, selection + 1U);
        words[length++] = '/';
        length = append_number(words, length, count);
        words[length] = 0;
        (void)ink_text(&ink_small, INK_SW - 20 - ink_width(&ink_small, words), 48, words, RLAMBER, 120);
    }
}

/* Where the ball stands for what is chosen. */
static void rl_target(u32 level, int *x, int *y) {
    if (!level) {
        rl_bumper_at(selection < 9U ? selection : 0U, x, y);
        *x += 36, *y -= 30;
        return;
    }
    int n = (int)selection - rl_first(current_count(), selection);
    *x = RLLANE + rl_bend(n);
    *y = RLY0 + n * RLPITCH;
}

/* The screen above the hints, into the buffer the screen does not hold.
 * t: how far the ball has got, 256: it has arrived. */
static void rl_compose(int t) {
    u32 *to = rl_back[!rl_at.flip];
    u32 root, level, hue;
    int sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH;
    int x, y, drop = 0;
    u64 key;
    ink_where(&root, &level);
    hue = root && level ? ink_hue(root) : 0x5a5fd0U;
    key = (u64)hue << 8 | (level ? 1U : 2U);
    if (rl_at.table != key) rl_draw_table(hue, !level), rl_at.table = key;
    for (int i = 0; i < INK_SW * INK_FOOT / 4; i++)
        ((xrgb_quad *)to)[i] = ((const xrgb_quad *)rl_table)[i];
    ink_into(to, INK_SW, INK_FOOT);
    x = rl_at.to_x, y = rl_at.to_y;
    if (t < 256) {
        int left = 256 - t, ease = 256 - (left * left >> 8);
        x = rl_at.from_x + (rl_at.to_x - rl_at.from_x) * ease / 256;
        y = rl_at.from_y + (rl_at.to_y - rl_at.from_y) * ease / 256;
        y -= rl_at.arc * t * left >> 14; /* a little hop */
        if (rl_at.serve) drop = -(left * left * 40 >> 16);
    }
    if (sheet) {
        ink_sheet(rl_scratch.sheet, 364, hue);
        ink_into(to, INK_SW, INK_FOOT);
        for (int row = 0; row < 364; row++)
            for (int at = 0; at < INK_W; at++)
                to[(RLHEAD + 2 + row) * INK_SW + (INK_SW - INK_W) / 2 + at] =
                    rl_scratch.sheet[row * INK_W + at];
    } else {
        ink_top = RLHEAD;
        if (!level) {
            rl_home();
        } else {
            rl_lamps(hue);
            rl_board(hue);
            if (!current_count() && view != VIEW_MENU) {
                char words[48];
                (void)ink_text(&ink_mid, RLX + 28, RLY0,
                               ink_note(menu_word[WORD_LOADING], words, sizeof(words)), INK_SOFT, 300);
            }
        }
        if (level ? current_count() : menu_row_count) rl_ball((float)x, (float)(y + drop));
        ink_top = 0;
    }
    rl_backbox(root, level);
    rl_at.x = x, rl_at.y = y;
}

/* Compare in groups of eight pixels, retaining exact scanline damage. */
static int rl_same_line(const u32 *a, const u32 *b) {
    const xrgb_quad *left = (const xrgb_quad *)a, *right = (const xrgb_quad *)b;
    for (int i = 0; i < INK_SW / 4; i += 2)
        if ((left[i] ^ right[i]) | (left[i+1] ^ right[i+1])) return 0;
    return 1;
}

static void rl_present(const u32 *to, const u32 *was, int shown) {
    for (int y = 0; y < INK_FOOT;) {
        if (shown && rl_same_line(to + y * INK_SW, was + y * INK_SW)) {
            y++;
            continue;
        }
        int from = y++;
        while (y < INK_FOOT &&
               (!shown || !rl_same_line(to + y * INK_SW, was + y * INK_SW))) y++;
        const xrgb_quad *in = (const xrgb_quad *)(to + from * INK_SW);
        volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)from * RG34XX_FB_STRIDE);
        for (int i = 0; i < INK_SW * (y - from) / 4; i++) out[i] = in[i];
        BIRD_PROFILE_RECTANGLE(0, from, INK_SW, y - from);
    }
    framebuffer_barrier();
}

static void rl_frame_at(u64 now) {
    int t = 256, shown = rl_at.shown;
    u32 ms = rl_at.serve ? RLSERVE_MS : RLROLL_MS;
    if (rl_at.started && ms && now < rl_at.started + ms)
        t = (int)((now - rl_at.started) * 256U / ms);
    else
        rl_at.started = 0U;
#ifdef ROLLER_ALWAYS_WHOLE /* for the test: the same pictures, drawn anew */
    rl_at.table = 0U;
    shown = 0;
#endif
    rl_compose(t);
    rl_present(rl_back[!rl_at.flip], rl_back[rl_at.flip], shown);
    rl_at.flip = !rl_at.flip;
}

static int look_frame(void) {
    u32 root, level, place;
    u64 now = boot_ms();
    int may, same, x, y;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = rl_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = rl_at.shown && view == rl_at.view && menu_page == rl_at.page && place == rl_at.place;
    rl_target(level, &x, &y);
    if (x != rl_at.to_x || y != rl_at.to_y || !same) {
        rl_at.serve = !same && level > rl_at.level && view != VIEW_ADD && view != VIEW_SEARCH &&
                      view != VIEW_CHOICES;
        if (rl_at.serve) {
            /* Served into the new table from above. */
            rl_at.from_x = x, rl_at.from_y = RLHEAD + 4;
        } else {
            rl_at.from_x = rl_at.x, rl_at.from_y = rl_at.y;
        }
        rl_at.to_x = x, rl_at.to_y = y;
        rl_at.arc = !level && same ? 26 : 0;
        /* One step already, so the first frame shows the press. */
        rl_at.started = may && (same || rl_at.serve) ? now - RLFRAME_MS : 0U;
    }
    rl_at.view = view, rl_at.page = menu_page, rl_at.place = place, rl_at.level = level;
    rl_frame_at(now);
    ink_show_foot(&rl_at.foot, rl_at.shown, level);
    rl_at.shown = 1;
    rl_at.next = now + RLFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the table and a ball waiting. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    rl_draw_table(0x5a5fd0U, 1);
    rl_at.table = 0U;
    rl_ball(360.0f, 238.0f);
    ink_show(rl_table, 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* The d-pad on Home: the ball to the next bumper. */
static int look_press(u32 code, int *redraw) {
    u32 count = menu_row_count > 9U ? 9U : menu_row_count, next = selection;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || !count) return 0;
    if (code == BTN_DPAD_LEFT) next = selection % 3U ? selection - 1U : selection + 2U;
    else if (code == BTN_DPAD_RIGHT) next = selection % 3U < 2U ? selection + 1U : selection - 2U;
    else if (code == BTN_DPAD_UP) next = selection >= 3U ? selection - 3U : selection + 6U;
    else if (code == BTN_DPAD_DOWN) next = selection < 6U ? selection + 3U : selection - 6U;
    else return 0;
    if (next >= count) next = count - 1U;
    if (next == selection) return 1;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, menu_row[next]);
    *redraw = 1;
    chime(CHIME_MOVE);
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (rl_at.shown && cover_due()) return 0U;
    if (!rl_at.started || saver || menu_dim_level) return timeout_ms;
    wait = rl_at.next > now ? rl_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (rl_at.shown && cover_due()) { /* the presses are handled: one cover */
        cover_read();
        if (look_screen()) rl_frame_at(now);
        return;
    }
    if (!rl_at.started || saver || menu_dim_level || now < rl_at.next) return;
    rl_at.next = now + RLFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    rl_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* The backglass: a ring of lamps, and a lane insert a row; the chosen one is
 * lit and the ball stands on it. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    int h = 116 + v->count * 46, x0 = 140, x1 = 580, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_box(x0, top, x1, bottom, 26, RLAMBER);
    ink_box(x0 + 5, top + 5, x1 - 5, bottom - 5, 22, INK_PAPER);
    for (int x = x0 + 30; x <= x1 - 30; x += 38) {
        rl_disc((float)x, (float)(top + 15), 3.5f, (x / 38) & 1 ? RLWHITE : RLAMBER);
        rl_disc((float)x, (float)(bottom - 15), 3.5f, (x / 38) & 1 ? RLAMBER : RLWHITE);
    }
    ink_box(x0 + 22, top + 26, x1 - 22, top + 66, 8, INK_BACK);
    ink_text(&ink_mid, x0 + 36, top + 46, v->title, RLAMBER, 280);
    if (v->battery[0])
        ink_text(&ink_small, x1 - 36 - ink_width(&ink_small, v->battery), top + 46, v->battery, RLAMBER, 80);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 92 + row * 46, lit = row == v->at;
        u32 tone = lit ? INK_BACK : INK_TEXT;
        ink_box(x0 + 66, mid - 19, x1 - 26, mid + 19, 19, lit ? RLAMBER : INK_BACK);
        if (lit) { /* the ball */
            rl_disc((float)(x0 + 42), (float)mid, 15.0f, 0x9aa0b8U);
            rl_disc((float)(x0 + 37), (float)(mid - 5), 5.0f, RLWHITE);
        } else {
            rl_disc((float)(x0 + 42), (float)mid, 6.0f, INK_SOFT);
        }
        ink_text(&ink_mid, x0 + 88, mid, v->label[row], tone, 240);
        if (row == v->light) {
            int at = x1 - 66 - ink_width(&ink_small, v->value);
            ink_text(&ink_small, at, mid, v->value, tone, 80);
            ink_text(&ink_small, at - 16, mid, "<", tone, 20);
            ink_text(&ink_small, x1 - 60, mid, ">", tone, 20);
        }
    }
    int x = x0 + 40, y = bottom - 34;
    x = ink_text(&ink_small, x, y, "A  ", RLAMBER, 40);
    x = ink_text(&ink_small, x, y, v->open, INK_SOFT, 150) + 24;
    x = ink_text(&ink_small, x, y, "B  ", RLAMBER, 40);
    ink_text(&ink_small, x, y, v->back, INK_SOFT, 150);
    return (struct quick_rect){x0, top, x1, bottom};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(rl_table, INK_SW, INK_FOOT);
    (void)ink_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 170, goodbye_title(), 0xffffffU, 640);
    ink_show(rl_table, 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
