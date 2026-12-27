/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Crossbill: the menu as a crossword (apps/crossbill/README.md). Home is one
 * grid in which the names of the nine roots cross each other. Inside one, every
 * row is a word in letter squares with its clue number, and a space in a name
 * is a black square. A carries the letters of the chosen word up to be the
 * heading; B takes them back. Nothing wakes at rest.
 *
 * The page is drawn once, out of sight; a movement copies it and lays the
 * travelling squares on top. Only screen lines that differ from the last frame
 * are written. Built only as a look; part of bird-launcher.c. All drawing is our
 * own; the letters and icons are xmbird's generated tables. */

#define INK_PAPER 0xf3eee1U
#define INK_TEXT 0x1d1b18U
#define INK_SOFT 0x777064U
#define INK_BACK 0xe4ddcbU
#include "../fantail/draw.h"

#ifndef CWFLY_MS
#define CWFLY_MS 160U       /* 0: every press cuts */
#endif
#define CWFRAME_MS 16U
#define CWWHITE 0xfffefaU
#define CWGRID 32           /* squares across and down, to lay the words out in */
#define CWWORDS 9
#define CWLONG 14           /* letters of a root's name */
#define CWROW_Y 82
#define CWROW_PITCH 43
#define CWROWS 8
#define CWCELL_W 25
#define CWCELL_H 37
#define CWTILES 18          /* squares in a row */
#define CWCARD 488
#define CWHEAD 32           /* a heading's square */

struct cw_tile { short x, y, w, h; };
struct cw_word { struct cw_tile tile[24]; u32 count, letter[24]; u32 hue; };

static u32 cw_page[INK_SW * INK_FOOT] __attribute__((aligned(16)));     /* the place, whole */
static u32 cw_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];
} cw_scratch;
static u32 cw_pictured;

static struct {
    int shown, flip;
    u32 view, page, place, level;
    int fly;                        /* squares on the way */
    struct cw_word from, to;        /* the word's squares, where they were and where they go */
    struct cw_word chosen, heading; /* as the last drawn page has them */
    u64 started, next, foot;
} cw_at;

/* ---- letters in squares ---- */

/* The next letter of a name as a text of its own, and past it. */
/* The ordinary glyphs are drawn at their native mask size. The generic
 * sampler's bilinear coordinates reduce to the exact source pixel. */
static int cw_text(const struct ink_font *font, int x, int y, const char *text, u32 tone, int limit) {
    if (limit <= 0) return x;
    if (ink_coded(text)) return ink_text(font, x, y, text, tone, limit);
    text = look_said(text);
    int top = y - font->ascent * 55 / 100 - 2;
    int end = x + limit, pen = x, cut = ink_width(font, text) > limit;
    if (cut) end -= 3 * font->glyphs['.' - 32].advance;
    while (*text) {
        const struct xmb_glyph *g = ink_next_glyph(font, &text);
        if (pen + g->advance > end) break;
        int left = pen + g->left, y0 = top + g->top;
        int from = left < 0 ? -left : 0;
        int to = left + g->width > ink_w ? ink_w - left : g->width;
        int first = y0 < ink_top ? ink_top - y0 : 0;
        int last = y0 + g->height > ink_end ? ink_end - y0 : g->height;
        for (int row = first; row < last; row++) {
            u32 *out = ink_to + (y0 + row) * ink_w;
            const u8 *in = font->bits + g->at + row * g->width;
            for (int col = from; col < to; col++)
                if (in[col]) out[left+col] = ink_mix(out[left+col], tone, in[col]);
        }
        pen += g->advance;
    }
    if (cut) pen = cw_text(font, pen, y, "...", tone, limit);
    return pen;
}

static u32 cw_letter(const char **text) {
    const u8 *s = (const u8 *)*text;
    u32 n = 1U, c = s[0];
    /* one of the menu's wide letters is two bytes, and takes one square */
    if (menu_glyphs && c < 0x20U && c > menu_glyphs[0] && s[1]) c |= (u32)s[1] << 8, n = 2U;
    else if (!ink_coded(*text) && c >= 0xc0U)
        while (n < 4U && (s[n] & 0xc0U) == 0x80U) c |= (u32)s[n] << (8U * n), n++;
    *text += n;
    return c;
}

static u32 cw_letters(const char *text, u32 *out, u32 most) {
    u32 n = 0U;
    text = look_said(text);
    while (*text && n < most) out[n++] = cw_letter(&text);
    if (*text) out[most - 1U] = '.' | (u32)'.' << 8 | (u32)'.' << 16; /* it goes on */
    return n;
}

/* A word field by field: a struct copy would call memcpy, which we lack. */
static void cw_keep(struct cw_word *to, const struct cw_word *from) {
    to->count = from->count, to->hue = from->hue;
    for (u32 i = 0U; i < from->count && i < 24U; i++) {
        to->tile[i] = from->tile[i];
        to->letter[i] = from->letter[i];
        __asm__ volatile("" ::: "memory"); /* keep the loop a loop */
    }
}

/* One square: paper, its letter, or black for the space between two words. */
static void cw_square(struct cw_tile t, u32 letter, u32 paper, u32 ink) {
    char text[5] = {(char)letter, (char)(letter >> 8), (char)(letter >> 16), (char)(letter >> 24), 0};
    const struct ink_font *font = t.h >= 36 ? &ink_big : t.h >= 26 ? &ink_mid : &ink_small;
    ink_fill(t.x, t.y, t.x + t.w + 2, t.y + t.h + 2, INK_TEXT, 256U);
    if (letter == ' ') return;
    ink_fill(t.x + 2, t.y + 2, t.x + t.w, t.y + t.h, paper, 256U);
    if (letter) {
        int width = ink_width(font, text);
        /* a two-byte letter is measured by the byte: give both room */
        (void)cw_text(font, t.x + 1 + (t.w - width) / 2, t.y + 2 + t.h / 2, text, ink,
                      ink_coded(text) ? 4 * t.w : t.w);
    }
}

static void cw_number(struct cw_tile t, u32 number, u32 ink) {
    char digits[8];
    u32 n = append_number(digits, 0U, number);
    int x = t.x + 4;
    digits[n] = 0;
    /* The small digits of a crossword, three by five. */
    static const u16 shape[10] = {075557, 022222, 071747, 071717, 055711, 074717, 074757, 071111,
                                  075757, 075717};
    for (u32 i = 0U; i < n; i++, x += 5)
        for (u32 row = 0U; row < 5U; row++)
            for (u32 col = 0U; col < 3U; col++)
                if (shape[digits[i] - '0'] >> (3U * (4U - row) + 2U - col) & 1U)
                    ink_fill(x + (int)col, t.y + 4 + (int)row, x + (int)col + 1, t.y + 5 + (int)row, ink, 256U);
}

/* ---- the grid of Home ---- */

static struct {
    u64 key;
    u32 count, length[CWWORDS], letter[CWWORDS][CWLONG], node[CWWORDS];
    int x[CWWORDS], y[CWWORDS], down[CWWORDS];
    int cell, left, top;
} cw_grid;

/* Whether word w can lie at x, y; its crossings, or -1. */
static int cw_fits(u32 cell[CWGRID][CWGRID], u8 ways[CWGRID][CWGRID], u32 w, int x, int y, int down) {
    int n = (int)cw_grid.length[w], dx = !down, dy = down, crossings = 0;
    if (x < 1 || y < 1 || x + dx * n >= CWGRID - 1 || y + dy * n >= CWGRID - 1) return -1;
    if (cell[y - dy][x - dx] || cell[y + dy * n][x + dx * n]) return -1;
    for (int i = 0; i < n; i++) {
        int cx = x + dx * i, cy = y + dy * i;
        if (cell[cy][cx]) {
            if (cell[cy][cx] != cw_grid.letter[w][i] || ways[cy][cx] & (1U << down)) return -1;
            crossings++;
        } else if (cell[cy - dx][cx - dy] || cell[cy + dx][cx + dy]) {
            return -1; /* it would touch another word */
        }
    }
    return crossings;
}

static u32 cw_cell[CWGRID][CWGRID];
static u8 cw_ways[CWGRID][CWGRID];

struct cw_laid { int x[CWWORDS], y[CWWORDS], down[CWWORDS], x0, y0, x1, y1, alone; };

static void cw_put(struct cw_laid *g, u32 w, int x, int y, int down) {
    g->x[w] = x, g->y[w] = y, g->down[w] = down;
    for (u32 i = 0U; i < cw_grid.length[w]; i++) {
        int cx = x + (down ? 0 : (int)i), cy = y + (down ? (int)i : 0);
        if (cx >= CWGRID || cy >= CWGRID) break;
        cw_cell[cy][cx] = cw_grid.letter[w][i], cw_ways[cy][cx] |= (u8)(1U << down);
        if (cx < g->x0) g->x0 = cx;
        if (cy < g->y0) g->y0 = cy;
        if (cx + 1 > g->x1) g->x1 = cx + 1;
        if (cy + 1 > g->y1) g->y1 = cy + 1;
    }
}

/* One try, from one word outwards: of every word left and every letter it
 * could cross at, take the one that keeps the grid smallest. */
static void cw_grow(struct cw_laid *g, u32 count, u32 first) {
    u32 left = (1U << count) - 1U;
    for (int y = 0; y < CWGRID; y++)
        for (int x = 0; x < CWGRID; x++) cw_cell[y][x] = 0U, cw_ways[y][x] = 0U;
    g->x0 = CWGRID, g->y0 = CWGRID, g->x1 = 0, g->y1 = 0, g->alone = 0;
    cw_put(g, first, (CWGRID - (int)cw_grid.length[first]) / 2, CWGRID / 2 - 1, 0);
    left &= ~(1U << first);
    while (left) {
        int best = 0x7fffffff, bx = 0, by = 0, bd = 0;
        u32 bw = 0U;
        for (int cy = g->y0; cy < g->y1; cy++)
            for (int cx = g->x0; cx < g->x1; cx++) {
                if (!cw_cell[cy][cx] || cw_ways[cy][cx] == 3U) continue;
                int down = cw_ways[cy][cx] == 1U;
                for (u32 w = 0U; w < count; w++) {
                    if (!(left & (1U << w))) continue;
                    for (u32 i = 0U; i < cw_grid.length[w]; i++) {
                        if (cw_grid.letter[w][i] != cw_cell[cy][cx]) continue;
                        int x = cx - (down ? 0 : (int)i), y = cy - (down ? (int)i : 0);
                        int n = (int)cw_grid.length[w], ax, ay, ex, ey, wide, high, score, crossings;
                        ax = x < g->x0 ? x : g->x0, ay = y < g->y0 ? y : g->y0;
                        ex = x + (down ? 1 : n), ey = y + (down ? n : 1);
                        wide = (ex > g->x1 ? ex : g->x1) - ax, high = (ey > g->y1 ? ey : g->y1) - ay;
                        /* The screen is wider than it is high. */
                        score = (wide > high * 2 ? wide : high * 2) * 16 + wide + high - n;
                        if (score >= best) continue;
                        crossings = cw_fits(cw_cell, cw_ways, w, x, y, down);
                        if (crossings < 1) continue;
                        if (score - crossings * 12 < best)
                            best = score - crossings * 12, bx = x, by = y, bd = down, bw = w;
                    }
                }
            }
        if (best == 0x7fffffff) {
            /* No letter in common: a word of its own underneath. */
            while (!(left & (1U << bw))) bw++;
            bx = g->x0, by = g->y1 + 1, bd = 0, g->alone++;
            while (by < CWGRID - 2 && cw_fits(cw_cell, cw_ways, bw, bx, by, 0) < 0) by++;
        }
        cw_put(g, bw, bx, by, bd);
        left &= ~(1U << bw);
    }
}

static int cw_square_size(const struct cw_laid *g) {
    int across = 690 / (g->x1 - g->x0), high = 340 / (g->y1 - g->y0);
    int s = across < high ? across : high;
    return s > 38 ? 38 : s;
}

/* Lays the names of Home's rows out so that they cross: a try from each word,
 * and the one with the fewest words on their own and the largest squares. */
static void cw_lay(void) {
    static struct cw_laid tried, kept;
    u32 count = view == VIEW_MENU && !menu_page ? menu_row_count : 0U;
    u64 key = 1469598103934665603UL;
    int best = -100000;
    if (count > CWWORDS) count = CWWORDS;
    if (!count) return;
    for (u32 i = 0U; i < count; i++) key = ink_hash_text(key, menu_node[menu_row[i]].label);
    if (key == cw_grid.key && count == cw_grid.count) return;
    cw_grid.key = key, cw_grid.count = count;
    for (u32 w = 0U; w < count; w++) {
        cw_grid.node[w] = menu_row[w];
        cw_grid.length[w] = cw_letters(menu_node[menu_row[w]].label, cw_grid.letter[w], CWLONG);
    }
    for (u32 first = 0U; first < count; first++) {
        cw_grow(&tried, count, first);
        int score = cw_square_size(&tried) * 4 - tried.alone * 400 - (tried.x1 - tried.x0) - (tried.y1 - tried.y0);
        if (score <= best) continue;
        best = score;
        kept.x0 = tried.x0, kept.y0 = tried.y0, kept.x1 = tried.x1, kept.y1 = tried.y1;
        for (u32 w = 0U; w < count; w++) {
            kept.x[w] = tried.x[w], kept.y[w] = tried.y[w], kept.down[w] = tried.down[w];
            __asm__ volatile("" ::: "memory");
        }
    }
    for (u32 w = 0U; w < count; w++) {
        cw_grid.x[w] = kept.x[w], cw_grid.y[w] = kept.y[w], cw_grid.down[w] = kept.down[w];
        __asm__ volatile("" ::: "memory");
    }
    cw_grid.cell = cw_square_size(&kept);
    cw_grid.left = (INK_SW - (kept.x1 - kept.x0) * cw_grid.cell) / 2 - kept.x0 * cw_grid.cell;
    cw_grid.top = 54 + (342 - (kept.y1 - kept.y0) * cw_grid.cell) / 2 - kept.y0 * cw_grid.cell;
}

static struct cw_tile cw_home_tile(u32 w, u32 i) {
    int s = cw_grid.cell;
    struct cw_tile t = {(short)(cw_grid.left + (cw_grid.x[w] + (cw_grid.down[w] ? 0 : (int)i)) * s),
                        (short)(cw_grid.top + (cw_grid.y[w] + (cw_grid.down[w] ? (int)i : 0)) * s),
                        (short)s, (short)s};
    return t;
}

static void cw_home(void) {
    u32 lit = selection < cw_grid.count ? selection : 0U;
    int status = ink_status(INK_SW - 16, 27, INK_TEXT);
    (void)status;
    (void)cw_text(&ink_big, 16, 28, ink_title(menu_node[MENU_NODE_HOME].label, (char[24]){0}, 24), INK_TEXT, 200);
    if (view != VIEW_MENU || !menu_row_count) return;
    /* Every word, the chosen one last so that its colour has the crossings. */
    for (u32 pass = 0U; pass < 2U; pass++)
        for (u32 w = 0U; w < cw_grid.count; w++) {
            int is = w == lit;
            u32 hue = ink_hue(cw_grid.node[w]);
            u32 paper = is ? hue : row_is_muted(w) ? INK_BACK : ink_mix(CWWHITE, hue, 34U);
            if (is != (pass == 1U)) continue;
            for (u32 i = 0U; i < cw_grid.length[w]; i++) {
                struct cw_tile t = cw_home_tile(w, i);
                cw_square(t, cw_grid.letter[w][i], paper, is ? CWWHITE : row_is_muted(w) ? INK_SOFT : INK_TEXT);
                if (!i) cw_number(t, w + 1U, is ? CWWHITE : hue);
                if (is) cw_at.chosen.tile[i] = t, cw_at.chosen.letter[i] = cw_grid.letter[w][i];
            }
            if (is) cw_at.chosen.count = cw_grid.length[w], cw_at.chosen.hue = hue;
        }
    /* The clue: what the word holds. */
    {
        const struct menu_node *node = &menu_node[cw_grid.node[lit]];
        u8 behind[MENU_ROWS_MAX];
        char line[220], words[40];
        u32 length = 0U, muted = 0U, n = 0U, hue = ink_hue(cw_grid.node[lit]);
        length = append_number(line, 0U, lit + 1U);
        line[length++] = '.', line[length++] = ' ', line[length++] = ' ';
        if (node->kind == MENU_KIND_PAGE) {
            n = menu_page_rows(cw_grid.node[lit], behind, &muted);
            for (u32 i = 0U; i < n && length < 170U; i++) {
                const char *s = ink_title(menu_node[behind[i]].label, words, sizeof(words));
                if (i) line[length++] = ',', line[length++] = ' ';
                while (*s && length < 200U) line[length++] = *s++;
            }
        } else {
            if (node->kind == MENU_KIND_LIST && list_known(node->target)) n = list_count(node->target);
            const char *s = ink_title(node->label, words, sizeof(words));
            while (*s && length < 60U) line[length++] = *s++;
            if (n) {
                line[length++] = ':', line[length++] = ' ';
                length = append_number(line, length, n);
            }
        }
        line[length] = 0;
        int width = ink_width(&ink_mid, line);
        if (width > 660) width = 660;
        ink_fill(INK_SW / 2 - width / 2 - 16, 404, INK_SW / 2 + width / 2 + 16, 436, CWWHITE, 256U);
        ink_fill(INK_SW / 2 - width / 2 - 16, 404, INK_SW / 2 - width / 2 - 10, 436, hue, 256U);
        (void)cw_text(&ink_mid, INK_SW / 2 - width / 2, 420, line, INK_TEXT, 660);
    }
}

/* ---- a column of words ---- */

static int cw_first(u32 count, u32 lit) {
    int first = (int)lit - 3;
    if (first > (int)count - CWROWS) first = (int)count - CWROWS;
    return first < 0 ? 0 : first;
}

static void cw_rows(u32 hue) {
    u32 count = current_count();
    int first = cw_first(count, selection);
    for (int n = 0; n < CWROWS && first + n < (int)count; n++) {
        u32 row = (u32)(first + n), item = item_on_row(row), letter[CWTILES], length, paper, ink;
        int y = CWROW_Y + n * CWROW_PITCH, x = 16, lit = row == selection, muted, room = CWTILES;
        const char *name = item_name(item), *value = 0, *shown;
        char value_words[64];
        if (!name) continue;
        muted = view == VIEW_MENU && row_is_muted(row);
        value = ink_row_value(item, &name);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) shown = menu_node[item & ITEM_INDEX].label;
        else shown = name;
        if (value) {
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            const char *text = ink_title(value, value_words, sizeof(value_words));
            int width = ink_width(&ink_mid, text);
            if (width > 140) width = 140;
            int right = CWCARD - 20;
            if (chevrons) {
                (void)cw_text(&ink_mid, right - 10, y + 20, ">", INK_TEXT, 16);
                (void)cw_text(&ink_mid, right - 30 - width, y + 20, "<", INK_TEXT, 16);
                right -= 16;
            }
            (void)cw_text(&ink_mid, right - width, y + 20, text, lit ? INK_TEXT : INK_SOFT, width + 4);
            room = (right - width - 30 - x) / CWCELL_W;
        }
        length = cw_letters(shown, letter, (u32)room);
        paper = lit ? hue : muted ? INK_BACK : CWWHITE;
        ink = lit ? CWWHITE : muted ? INK_SOFT : INK_TEXT;
        if (lit) {
            /* The chosen word stands off the page. */
            look_chosen(y, y + CWCELL_H + 7);
            ink_fill(x + 4, y + 5, x + 4 + (int)length * CWCELL_W + 2, y + 5 + CWCELL_H + 2, 0xb9b09bU, 256U);
            cw_at.chosen.count = length, cw_at.chosen.hue = hue;
        }
        for (u32 i = 0U; i < length; i++) {
            struct cw_tile t = {(short)(x + (int)i * CWCELL_W), (short)y, CWCELL_W, CWCELL_H};
            cw_square(t, letter[i], paper, ink);
            if (lit) cw_at.chosen.tile[i] = t, cw_at.chosen.letter[i] = letter[i];
        }
        {
            struct cw_tile t = {(short)x, (short)y, CWCELL_W, CWCELL_H};
            cw_number(t, row + 1U, lit ? CWWHITE : hue);
        }
        x += (int)length * CWCELL_W + 12;
        if (!value && view != VIEW_FAVORITES && is_item_favorite(item))
            ink_icon(x + 6, y + 20, XI_STAR, 18, 0xc98f00U);
    }
}

/* The clue card: what the chosen word means. */
static void cw_card(u32 hue) {
    u32 count = current_count(), item = count ? item_on_row(selection) : ITEM_NONE;
    int x = CWCARD, w = INK_SW - CWCARD - 10, top = CWROW_Y, bottom = INK_FOOT - 14;
    u32 place = view << 16 | (view == VIEW_GAMES ? active_system + 1U : 0U);
    char words[96], small[96];
    const char *name = item == ITEM_NONE ? 0 : item_name(item);
    if (!name) return;
    ink_fill(x, top, x + w, bottom, INK_TEXT, 256U);
    ink_fill(x + 2, top + 2, x + w - 2, bottom - 2, CWWHITE, 256U);
    ink_fill(x + 2, top + 2, x + w - 2, top + 34, hue, 256U);
    {
        u32 n = append_number(small, 0U, selection + 1U);
        small[n++] = '.', small[n++] = ' ';
        const char *title = ink_item_title(item, words, sizeof(words));
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) {
            const char *value_name = name;
            if (ink_row_value(item, &value_name)) title = ink_title(value_name, words, sizeof(words));
        }
        while (*title && n + 1U < sizeof(small)) small[n++] = *title++;
        small[n] = 0;
        (void)cw_text(&ink_mid, x + 12, top + 18, small, CWWHITE, w - 20);
    }
    top += 36;
    struct look_lines details;
    if (ink_details(&details)) {
        /* The clue's small print, at the card's foot. */
        bottom -= 58;
        ink_fill(x + 16, bottom + 2, x + w - 16, bottom + 3, INK_SOFT, 256U);
        ink_details_centred(&details, &ink_small, x + w / 2, bottom + 17, w - 16, INK_TEXT, INK_SOFT);
    }
    if (ink_picture_shown() && picture_width <= 288U && picture_height <= 272U) {
        int wide = (int)picture_width, high = (int)picture_height, most = w - 20;
        art_draw(cw_scratch.art, picture_width, picture_blocks, picture_width, picture_height);
        if (wide > most) high = high * most / wide, wide = most;
        if (high > bottom - top - 16) wide = wide * (bottom - top - 16) / high, high = bottom - top - 16;
        int px = x + (w - wide) / 2, py = top + (bottom - top - high) / 2;
        u32 sx = (picture_width << 16) / (u32)wide, sy = (picture_height << 16) / (u32)high;
        for (int y = 0; y < high; y++) {
            const u32 *from = cw_scratch.art + (((u32)y * sy) >> 16) * picture_width;
            u32 *out = ink_to + (py + y) * ink_w + px;
            for (int at = 0; at < wide; at++) out[at] = from[((u32)at * sx) >> 16];
        }
        cw_pictured = place;
    } else if (!(item < ITEM_MEDIA && view_takes_pictures() && cw_pictured == place && picture_item != item)) {
        const struct menu_node *node = 0;
        u32 n = 0U, muted = 0U;
        u8 behind[MENU_ROWS_MAX];
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
        if (node && node->kind == MENU_KIND_PAGE) n = menu_page_rows(item & ITEM_INDEX, behind, &muted);
        else if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
                 list_known(node->target))
            n = list_count(node->target);
        if (node && node->kind == MENU_KIND_PAGE && n) {
            for (u32 i = 0U; i < n && i < 9U; i++) {
                int y = top + 24 + (int)i * 32;
                u32 length = append_number(small, 0U, i + 1U);
                small[length] = 0;
                (void)cw_text(&ink_small, x + 14, y, small, hue, 24);
                (void)cw_text(&ink_mid, x + 38, y,
                               ink_title(menu_node[behind[i]].label, words, sizeof(words)), INK_TEXT,
                               w - 48);
            }
        } else {
            ink_icon(x + w / 2, top + 100, ink_item_icon(item), 92, hue);
            if (n) {
                u32 length = append_number(small, 0U, n);
                small[length] = 0;
                (void)cw_text(&ink_big, x + (w - ink_width(&ink_big, small)) / 2, top + 196, small,
                               INK_TEXT, w);
            } else if (item < ITEM_MEDIA) {
                const char *system = ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                                sizeof(words));
                const struct ink_font *font = ink_width(&ink_mid, system) > w - 20 ? &ink_small : &ink_mid;
                int width = ink_width(font, system);
                if (width > w - 16) width = w - 16;
                (void)cw_text(font, x + (w - width) / 2, top + 196, system, INK_TEXT, width + 4);
            }
        }
    }
    {
        const char *note = selected_note();
        if (note) {
            const char *shown = ink_note(note, words, sizeof(words));
            int width = ink_width(&ink_small, shown);
            if (width > w - 16) width = w - 16;
            (void)cw_text(&ink_small, x + (w - width) / 2, bottom - 16, shown, INK_SOFT, width + 4);
        }
    }
}

/* The heading of a place, in squares. */
static void cw_head(u32 root, u32 hue, int draw) {
    const char *name = view == VIEW_GAMES && active_system != ports_system(&catalog)
                           ? catalog_system_name(active_system)
                       : view == VIEW_COLLECTION ? open_name
                       : view == VIEW_MEDIA_ENTRIES ? item_name(ITEM_CATEGORY | active_media_category)
                       : menu_node[view == VIEW_MENU ? (menu_page ? menu_page : root) : view_node()].label;
    u32 length = cw_letters(name, cw_at.heading.letter, 15U);
    cw_at.heading.count = length, cw_at.heading.hue = hue;
    for (u32 i = 0U; i < length; i++) {
        struct cw_tile t = {(short)(16 + (int)i * (CWHEAD - 4)), 20, CWHEAD - 4, CWHEAD};
        cw_at.heading.tile[i] = t;
        if (draw) cw_square(t, cw_at.heading.letter[i], hue, CWWHITE);
    }
}

/* The place on screen, whole, into `to`. Its heading is laid on by the frame,
 * so that it can be on its way. */
static void cw_compose(u32 *to) {
    u32 root, level, hue, count = current_count();
    ink_where(&root, &level);
    hue = root ? ink_hue(root) : INK_TEXT;
    ink_into(to, INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
    cw_at.chosen.count = 0U, cw_at.heading.count = 0U;
    if (view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH) {
        ink_sheet(cw_scratch.sheet, 384, hue);
        ink_into(to, INK_SW, INK_FOOT);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(40 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = cw_scratch.sheet[y * INK_W + x];
        ink_fill((INK_SW - INK_W) / 2, 36, (INK_SW + INK_W) / 2, 40, hue, 256U);
        return;
    }
    if (!level) {
        cw_lay();
        cw_home();
        return;
    }
    {
        char words[64], crumb[48];
        int status = ink_status(INK_SW - 16, 20, INK_TEXT);
        (void)status;
        if (level > 1U) {
            const char *s = ink_title(menu_node[root].label, crumb, sizeof(crumb));
            (void)cw_text(&ink_small, 16, 9, s, INK_SOFT, 300);
        }
        if (count > CWROWS) {
            u32 length = append_number(words, 0U, selection + 1U);
            words[length++] = ' ', words[length++] = '/', words[length++] = ' ';
            length = append_number(words, length, count);
            words[length] = 0;
            (void)cw_text(&ink_small, INK_SW - 16 - ink_width(&ink_small, words), 52, words, INK_SOFT, 140);
        }
    }
    cw_head(root, hue, 0);
    cw_rows(hue);
    cw_card(hue);
    if (!count && view != VIEW_MENU) {
        char words[48];
        (void)cw_text(&ink_mid, 40, CWROW_Y + 20,
                       ink_note(menu_word[WORD_LOADING], words, sizeof(words)), INK_SOFT, 300);
    }
}

/* The page with the heading's squares on their way. t: 0 to 256. */
static void cw_frame(int t) {
    u32 *to = cw_back[!cw_at.flip];
    for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)cw_page)[i];
    ink_into(to, INK_SW, INK_FOOT);
    if (cw_at.fly && t < 256) {
        int ease = 256 - ((256 - t) * (256 - t) >> 8);
        const struct cw_word *a = &cw_at.from, *b = &cw_at.to;
        u32 count = a->count < b->count ? b->count : a->count;
        for (u32 i = 0U; i < count; i++) {
            /* A word longer or shorter than the other gathers at its end. */
            u32 ia = i < a->count ? i : a->count - 1U, ib = i < b->count ? i : b->count - 1U;
            struct cw_tile p = a->tile[ia], q = b->tile[ib], r;
            r.x = (short)(p.x + (q.x - p.x) * ease / 256);
            r.y = (short)(p.y + (q.y - p.y) * ease / 256);
            r.w = (short)(p.w + (q.w - p.w) * ease / 256);
            r.h = (short)(p.h + (q.h - p.h) * ease / 256);
            cw_square(r, i < b->count ? b->letter[i] : a->letter[i], b->hue, CWWHITE);
        }
    } else {
        for (u32 i = 0U; i < cw_at.heading.count; i++)
            cw_square(cw_at.heading.tile[i], cw_at.heading.letter[i], cw_at.heading.hue, CWWHITE);
    }
}

/* Compare exact scanline damage in eight-pixel groups. */
static int cw_same_line(const u32 *a, const u32 *b) {
    const xrgb_quad *left = (const xrgb_quad *)a, *right = (const xrgb_quad *)b;
    for (int i = 0; i < INK_SW / 4; i += 2)
        if ((left[i] ^ right[i]) | (left[i+1] ^ right[i+1])) return 0;
    return 1;
}

static void cw_present(const u32 *to, const u32 *was, int shown) {
    for (int y = 0; y < INK_FOOT;) {
        if (shown && cw_same_line(to + y * INK_SW, was + y * INK_SW)) {
            y++;
            continue;
        }
        int from = y++;
        while (y < INK_FOOT &&
               (!shown || !cw_same_line(to + y * INK_SW, was + y * INK_SW))) y++;
        const xrgb_quad *in = (const xrgb_quad *)(to + from * INK_SW);
        volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)from * RG34XX_FB_STRIDE);
        for (int i = 0; i < INK_SW * (y - from) / 4; i += 2) {
            out[i] = in[i]; out[i+1] = in[i+1];
        }
        BIRD_PROFILE_RECTANGLE(0, from, INK_SW, y - from);
    }
    framebuffer_barrier();
}

static void cw_frame_at(u64 now) {
    int t = 256, shown = cw_at.shown;
    if (cw_at.fly && now < cw_at.started + CWFLY_MS)
        t = (int)((now - cw_at.started) * 256U / (CWFLY_MS ? CWFLY_MS : 1U));
    else
        cw_at.fly = 0;
#ifdef CROSSBILL_ALWAYS_WHOLE /* for the test: the same pictures, drawn anew */
    cw_grid.key = 0U;
    cw_compose(cw_page);
    shown = 0;
#endif
    cw_frame(t);
    cw_present(cw_back[!cw_at.flip], cw_back[cw_at.flip], shown);
    cw_at.flip = !cw_at.flip;
}

static int look_frame(void) {
    u32 root, level, place;
    u64 now = boot_ms();
    int may, same, sheet;
    struct cw_word chosen, heading;
    if (!look_screen()) return 0;
    ink_read_clock();
    ink_where(&root, &level);
    place = view == VIEW_GAMES ? active_system
            : view == VIEW_MEDIA_ENTRIES ? active_media_category : 0U;
    may = cw_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = cw_at.shown && view == cw_at.view && menu_page == cw_at.page && place == cw_at.place;
    sheet = view == VIEW_ADD || cw_at.view == VIEW_ADD || view == VIEW_CHOICES ||
            cw_at.view == VIEW_CHOICES || view == VIEW_SEARCH || cw_at.view == VIEW_SEARCH;
    cw_keep(&chosen, &cw_at.chosen);
    cw_keep(&heading, &cw_at.heading);
    cw_compose(cw_page);
    if (!same) {
        cw_at.fly = 0;
        if (may && !sheet && level > cw_at.level && chosen.count && cw_at.heading.count) {
            /* The word that was chosen becomes the heading. */
            cw_keep(&cw_at.from, &chosen), cw_keep(&cw_at.to, &cw_at.heading);
            cw_at.fly = 1;
        } else if (may && !sheet && level < cw_at.level && heading.count && cw_at.chosen.count) {
            /* And goes back to be a word again. */
            cw_keep(&cw_at.from, &heading), cw_keep(&cw_at.to, &cw_at.chosen);
            cw_at.fly = 1;
        }
        /* One step already, so the first frame shows the press. */
        cw_at.started = now - CWFRAME_MS;
    } else {
        cw_at.fly = 0;
    }
    cw_at.view = view, cw_at.page = menu_page, cw_at.place = place, cw_at.level = level;
    cw_frame_at(now);
    ink_show_foot(&cw_at.foot, cw_at.shown, level);
    cw_at.shown = 1;
    cw_at.next = now + CWFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: an empty grid. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(cw_back[1], INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
    for (u32 i = 0U; i < 9U; i++) {
        struct cw_tile t = {(short)(312 + (int)(i % 3U) * 32), (short)(176 + (int)(i / 3U) * 32), 32, 32};
        cw_square(t, i == 4U ? ' ' : 0U, CWWHITE, INK_TEXT);
    }
    ink_show(cw_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* A word's middle, in squares twice over, ordered along `down` first. */
static int cw_order(u32 w, int down) {
    int n = (int)cw_grid.length[w] - 1;
    int x = cw_grid.x[w] * 2 + (cw_grid.down[w] ? 0 : n), y = cw_grid.y[w] * 2 + (cw_grid.down[w] ? n : 0);
    return (down ? y * 256 + x : x * 256 + y) * 16 + (int)w;
}

/* The d-pad on Home: Left and Right from word to word across the grid, Up and
 * Down from top to bottom. Each reaches all of them and comes round. */
static int look_press(u32 code, int *redraw) {
    int down = code == BTN_DPAD_UP || code == BTN_DPAD_DOWN;
    int back = code == BTN_DPAD_UP || code == BTN_DPAD_LEFT;
    u32 next;
    int here, best = 0, wrap = 0;
    u32 near = 0U, far;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || !menu_row_count) return 0;
    if (code != BTN_DPAD_LEFT && code != BTN_DPAD_RIGHT && !down) return 0;
    cw_lay();
    if (selection >= cw_grid.count) return 1;
    here = cw_order(selection, down), far = selection;
    for (u32 w = 0U; w < cw_grid.count; w++) {
        int at = cw_order(w, down), past = back ? here - at : at - here, order = back ? -at : at;
        if (past > 0 && (!best || past < best)) best = past, near = w;
        if (w == 0U || order < wrap) wrap = order, far = w;
    }
    next = best ? near : far;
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
    if (!cw_at.fly || saver || menu_dim_level) return timeout_ms;
    wait = cw_at.next > now ? cw_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (!cw_at.fly || saver || menu_dim_level || now < cw_at.next) return;
    cw_at.next = now + CWFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    cw_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A small grid of its own: every row is a word in letter squares with its clue
 * number, the chosen one pencilled in. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    char text[64], one[8];
    int h = 108 + v->count * 42, x0 = 110, x1 = 610, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    ink_fill(x0, top, x1, bottom, INK_TEXT, 256U);
    ink_fill(x0 + 3, top + 3, x1 - 3, bottom - 3, INK_PAPER, 256U);
    cw_text(&ink_mid, x0 + 26, top + 30, v->title, INK_TEXT, 280);
    if (v->battery[0])
        cw_text(&ink_small, x1 - 26 - ink_width(&ink_small, v->battery), top + 30, v->battery, INK_SOFT, 80);
    ink_fill(x0 + 20, top + 50, x1 - 20, top + 52, INK_TEXT, 256U);
    for (int row = 0; row < v->count; row++) {
        int y = top + 60 + row * 42, x = x0 + 52, lit = row == v->at;
        const char *at = v->label[row];
        one[0] = (char)('1' + row), one[1] = 0;
        cw_text(&ink_small, x0 + 26, y + 18, one, lit ? INK_TEXT : INK_SOFT, 20);
        if (ink_coded(at)) { /* other languages: the word on one strip */
            ink_fill(x, y + 2, x + 300, y + 36, lit ? 0xffd75aU : CWWHITE, 256U);
            cw_text(&ink_mid, x + 8, y + 19, at, INK_TEXT, 284);
        } else {
            for (; *at && x < x1 - 40; x += 24) {
                u32 code = ink_utf8(&at), n = 0U;
                if (code < 0x80U) {
                    one[n++] = (char)code;
                } else {
                    one[n++] = (char)(0xc0U | code >> 6);
                    one[n++] = (char)(0x80U | (code & 63U));
                }
                one[n] = 0;
                ink_fill(x, y + 2, x + 26, y + 36, INK_TEXT, 256U);
                if (code == ' ') continue; /* a black square */
                ink_fill(x + 2, y + 4, x + 24, y + 34, lit ? 0xffd75aU : CWWHITE, 256U);
                cw_text(&ink_mid, x + 13 - ink_width(&ink_mid, one) / 2, y + 19, one, INK_TEXT, 24);
            }
        }
        if (row == v->light) { /* after the word */
            int end = x1 - 20, from = end - 14 - ink_width(&ink_small, v->value);
            cw_text(&ink_small, from, y + 19, v->value, INK_TEXT, 70);
            cw_text(&ink_small, from - 14, y + 19, "<", INK_SOFT, 20);
            cw_text(&ink_small, end - 10, y + 19, ">", INK_SOFT, 20);
        }
    }
    int x = x0 + 26, y = bottom - 26;
    x = cw_text(&ink_small, x, y, "A  ", INK_TEXT, 40);
    x = cw_text(&ink_small, x, y, ink_note(v->open, text, sizeof(text)), INK_SOFT, 150) + 24;
    x = cw_text(&ink_small, x, y, "B  ", INK_TEXT, 40);
    cw_text(&ink_small, x, y, ink_note(v->back, text, sizeof(text)), INK_SOFT, 150);
    return (struct quick_rect){x0, top, x1, bottom};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    ink_into(cw_back[1], INK_SW, INK_FOOT);
    (void)cw_text(&ink_big, 360 - ink_width(&ink_big, goodbye_title()) / 2, 330, goodbye_title(), INK_TEXT, 640);
    ink_show(cw_back[1], 0, INK_FOOT);
    goodbye_foot(INK_FOOT);
}
#endif
