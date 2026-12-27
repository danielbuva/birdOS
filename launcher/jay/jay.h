/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Jay: the menu as a newspaper (apps/jay/README.md). Home is the front page,
 * with each root a story in its own column and its rows listed under the
 * headline, a red pencil round the chosen one. A page inside is an index of
 * headlines beside the story of the chosen one. A unfolds the next page down
 * over this one; B folds it up again. Nothing wakes at rest.
 *
 * A page is drawn once, out of sight. A frame of the fold copies whole lines of
 * the old and the new page and shades the flap. Only screen lines that differ
 * from the last frame are written. Built only as a look; part of
 * bird-launcher.c. All drawing is our own; the letters are Lora, the icons
 * xmbird's generated tables. */

#define INK_PAPER 0xefe9daU
#define INK_TEXT 0x221e19U
#define INK_SOFT 0x6f6759U
#define INK_BACK 0xe2dac7U
#include "../fantail/draw.h"
#include "../bird-date.h"
#include "assets.generated.h"

#ifndef JFOLD_MS
#define JFOLD_MS 170U       /* 0: every press cuts */
#endif
#define JFRAME_MS 16U
#define JRED 0xb4301fU      /* the pencil */
#define JRULE 0x3a342cU
#define JGREY 0xc3bba9U     /* text too small to read, on a front page */
#define JROW 36
#define JROWS 9
#define JTOP 74

static const struct ink_font jy_mast = {jay_mast_glyphs, jay_mast_bits, JAY_MAST_ASCENT, 3};
static const struct ink_font jy_head = {jay_head_glyphs, jay_head_bits, JAY_HEAD_ASCENT, 3};
static const struct ink_font jy_text = {jay_text_glyphs, jay_text_bits, JAY_TEXT_ASCENT, 2};
static const struct ink_font jy_note = {jay_note_glyphs, jay_note_bits, JAY_NOTE_ASCENT, 2};

static u32 jy_back[2][INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 jy_next[INK_SW * INK_FOOT] __attribute__((aligned(16)));
static u32 jy_old[INK_SW * INK_FOOT] __attribute__((aligned(16)));
static union {
    u32 sheet[INK_W * 384];
    u32 art[288 * 272];
} jy_scratch;

/* Covers for the front page and the story, read when nothing is pressed. */
#define CV_W 180
#define CV_H 232
#define CV_SLOTS 10U
#define CV_SCRATCH jy_scratch.art
#include "../flock/covers.h"

static struct {
    int shown, flip;
    u32 view, page, place, level;
    int way;                    /* 1 a page unfolds, -1 it folds away, 0 at rest */
    u64 started, next, foot;
} jy_at;

/* The nine stories of the front page: the lead, two under it, and two columns
 * of three. */
static const struct { short x, y, w, h; } jy_cell[9] = {
    {14, 92, 340, 186}, {14, 284, 167, 150}, {187, 284, 167, 150},
    {368, 92, 162, 110}, {368, 208, 162, 110}, {368, 324, 162, 110},
    {544, 92, 162, 110}, {544, 208, 162, 110}, {544, 324, 162, 110},
};

/* The ordinary glyphs are drawn at their native mask size. The generic
 * sampler's bilinear coordinates reduce to the exact source pixel. */
static int jy_draw_text(const struct ink_font *font, int x, int y, const char *text, u32 tone, int limit) {
    if (limit <= 0) return x;
    if (menu_glyphs && ink_coded(text)) return ink_text(font, x, y, text, tone, limit);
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
    if (cut) pen = jy_draw_text(font, pen, y, "...", tone, limit);
    return pen;
}

/* The note beneath the index has one line, 18 of the menu's coded cells.
 * Keep a complete wide letter and make truncation visible. Already fitting
 * notes and the ordinary proportional-font ellipsis keep their old path. */
static void jy_footer_note(const char *text) {
    enum { CELLS = 224 / (6 * 2) };
    char clipped[CELLS + 1];
    if (ink_coded(text) && string_length(text) > CELLS) {
        u32 count = CELLS - 3U;
        u8 last = (u8)text[count - 1U];
        if (last > menu_glyphs[0] && last < 0x20U) count--;
        for (u32 i = 0U; i < count; i++) clipped[i] = text[i];
        clipped[count++] = '.';
        clipped[count++] = '.';
        clipped[count++] = '.';
        clipped[count] = 0;
        text = clipped;
    }
    (void)jy_draw_text(&jy_note, 130, 424, text, JRED, 224);
}

static void jy_rule(int x0, int x1, int y, int thick) {
    ink_fill(x0, y, x1, y + thick, JRULE, 256U);
}

static int jy_centre(const struct ink_font *font, int cx, int y, const char *text, u32 tone,
                     int limit) {
    int width = ink_width(font, text);
    if (width > limit) width = limit;
    return jy_draw_text(font, cx - width / 2, y, text, tone, limit);
}

/* Lines of text too small to read: what fills a column. */
static void jy_greek(int x, int y, int w, int lines, u32 seed) {
    for (int i = 0; i < lines; i++, y += 9) {
        int at = x;
        u32 n = seed + (u32)i * 7U;
        int end = x + w - (i == lines - 1 ? w / 3 : 0);
        while (at < end) {
            int word = 7 + (int)(n % 19U);
            if (at + word > end) word = end - at;
            ink_fill(at, y, at + word, y + 3, JGREY, 256U);
            at += word + 4;
            n = n * 13U + 5U;
        }
    }
}

/* A line by hand in red pencil: not quite straight, gone over twice. */
static void jy_pencil(int x0, int y0, int x1, int y1) {
    ink_segment((float)(x0 - 3), (float)(y0 + 1), (float)(x1 + 4), (float)(y0 - 2), 1.7f, JRED);
    ink_segment((float)(x1 + 1), (float)(y0 - 5), (float)(x1 - 1), (float)(y1 + 3), 1.7f, JRED);
    ink_segment((float)(x1 + 4), (float)(y1 - 1), (float)(x0 - 2), (float)(y1 + 2), 1.7f, JRED);
    ink_segment((float)(x0 + 1), (float)(y1 + 4), (float)(x0 - 1), (float)(y0 - 4), 1.7f, JRED);
}

static const u32 *jy_date_surface;
static u64 jy_date_key;
static u32 jy_date_language;

/* The date on an unchanged front page is already drawn in the other page.
 * Keep the exact date rectangle, not a second image or a timer. */
static __attribute__((noinline)) void jy_date(int x, int y) {
    static const char months[12][10] = {"January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December"};
    struct ink_date now = ink_now();
    u64 key = (u64)now.year * 512U + now.month * 32U + now.day;
    if (jy_date_surface && jy_date_surface != ink_to && jy_date_key == key &&
        jy_date_language == language) {
        for (int row = 63; row < 82; row++) {
            u64 *to = (u64 *)(ink_to + row * INK_SW + 14);
            const u64 *from = (const u64 *)(jy_date_surface + row * INK_SW + 14);
            for (int i = 0; i < 102; i++) to[i] = from[i];
        }
        jy_date_surface = ink_to;
        return;
    }
    jy_date_surface = ink_to, jy_date_key = key, jy_date_language = language;
    const struct bird_date_locale *locale = bird_date_selected();
    char text[64];
    u32 length = 0U;
    if (locale && (length = bird_date_local(locale, text, now.year, now.month, now.day, 0U,
                                            BIRD_DATE_YEAR | BIRD_DATE_FULL_MONTH))) {
        struct bird_date_glyph_context saved = bird_date_enter(locale);
        if (locale->glyphs) {
            /* The masthead's two rules leave 19 pixels. The compact menu
             * letters fit there, including the complete wide glyph. */
            volatile u8 *screen = fb;
            int scale = !locale->wide && length * 12U <= 200U ? 2 : 1;
            fb = (volatile u8 *)ink_to;
            draw_text(x, y - 3 * scale, text, scale, INK_TEXT);
            fb = screen;
        } else {
            /* CLDR's abbreviated month keeps the full date in the masthead
             * when the long form would hide the year. */
            if (ink_width(&jy_note, text) > 200)
                (void)bird_date_local(locale, text, now.year, now.month, now.day, 0U,
                                      BIRD_DATE_YEAR);
            (void)jy_draw_text(&jy_note, x, y, look_said(text), INK_TEXT, 200);
        }
        bird_date_leave(saved);
        return;
    }
    for (const char *m = months[(now.month - 1U) % 12U]; *m; m++) text[length++] = *m;
    text[length++] = ' ';
    length = append_number(text, length, now.day);
    text[length++] = ',';
    text[length++] = ' ';
    length = append_number(text, length, now.year);
    text[length] = 0;
    (void)jy_draw_text(&jy_note, x, y, text, INK_TEXT, 200);
}

/* A headline that must be read whole: two lines, in smaller type if need be.
 * `lines` is how many it may take; returns how many it took. */
static int jy_name(int x, int y, const char *text, u32 ink, int limit) {
    char first[96];
    const struct ink_font *font = &jy_text;
    u32 n = 0U, cut;
    for (; text[n] && n + 1U < sizeof(first); n++) first[n] = text[n];
    first[n] = 0;
    cut = cv_break(font, first, limit);
    if (ink_width(font, text) > limit && (!cut || ink_width(font, first + cut + 1U) > limit)) {
        font = &jy_note;
        cut = cv_break(font, first, limit);
    }
    if (!cut) {
        (void)jy_centre(font, x, y + 9, text, ink, limit);
        return 1;
    }
    first[cut] = 0;
    (void)jy_centre(font, x, y, first, ink, limit);
    (void)jy_centre(font, x, y + 19, first + cut + 1U, ink, limit);
    return 2;
}

/* A game on the front page: its cover as the story's photograph, the name under
 * it, and in the lead beside it with what is known. */
static void jy_game(u32 i, u32 item, const char *name, int lit) {
    int x = jy_cell[i].x, y = jy_cell[i].y, w = jy_cell[i].w, h = jy_cell[i].h;
    u32 ink = lit ? JRED : INK_TEXT;
    const struct cv_cover *art = cv_get(item);
    char words[96];
    if (lit) look_chosen(y, y + h);
    if (!i) {
        int cx = x + 165 + (w - 165) / 2, at = y + 40;
        char rest[96];
        if (!cv_fit(art, x + 8, y + 8, 150, h - 16))
            ink_fill(x + 8, y + 8, x + 158, y + h - 8, INK_BACK, 256U);
        u32 n = 0U;
        for (; name[n] && n + 1U < sizeof(rest); n++) rest[n] = name[n];
        rest[n] = 0;
        const char *line = rest;
        for (int k = 0; k < 3; k++, at += 34) {
            u32 cut = k < 2 ? cv_break(&jy_head, (char *)line, w - 172) : 0U;
            if (cut) ((char *)line)[cut] = 0;
            (void)jy_centre(&jy_head, cx, at, line, ink, w - 172);
            if (!cut) break;
            line += cut + 1U;
        }
        at += 30;
        jy_rule(cx - 20, cx + 20, at - 14, 1);
        (void)jy_centre(&jy_note, cx, at + 4,
                        ink_system(catalog_system_name(catalog_entry_system(item)), words,
                                   sizeof(words)), INK_TEXT, w - 172);
        const struct game_facts *facts = cv_about(item);
        if (facts) {
            (void)join_facts(words, sizeof(words), facts->maker, ", ", facts->year);
            if (at + 26 < y + h - 8) (void)jy_centre(&jy_note, cx, at + 26, words, INK_SOFT, w - 172);
        }
    } else {
        if (!cv_fit(art, x + 4, y + 6, w - 8, h - 48))
            ink_fill(x + w / 2 - (h - 48) * 3 / 8, y + 6, x + w / 2 + (h - 48) * 3 / 8, y + h - 42,
                     INK_BACK, 256U);
        (void)jy_name(x + w / 2, y + h - 33, name, ink, w - 8);
    }
    if (lit) jy_pencil(x + 2, y + 2, x + w - 3, y + h - 3);
}

static void jy_front(void) {
    u32 count = view == VIEW_MENU && !menu_page ? menu_row_count : 0U;
    if (count > 9U) count = 9U;
#ifdef BIRD_GOODBYE
    (void)jy_centre(&jy_mast, INK_SW / 2, 30, LOOK_SAYS("The Daily"), INK_TEXT, 600);
#else
    (void)jy_centre(&jy_mast, INK_SW / 2, 30, "The Daily", INK_TEXT, 600);
#endif
    jy_rule(14, 706, 60, 3);
    jy_rule(14, 706, 82, 1);
    if (storage_ready) jy_date(16, 72);
    else jy_date_surface = 0;
    (void)ink_status(704, 72, INK_TEXT);
    (void)jy_centre(&jy_note, 320, 72, "One handheld, all the news", INK_SOFT, 240);
    jy_rule(361, 362, 90, 1);
    ink_fill(361, 90, 362, 434, JRULE, 256U);
    ink_fill(537, 90, 538, 434, JRULE, 256U);
    jy_rule(14, 354, 280, 1);
    ink_fill(184, 284, 185, 434, JRULE, 256U);
    jy_rule(368, 706, 205, 1);
    jy_rule(368, 706, 321, 1);
    for (u32 i = 0U; i < 9U; i++) {
        int x = jy_cell[i].x, y = jy_cell[i].y, w = jy_cell[i].w, h = jy_cell[i].h;
        int lit = i == selection && i < count, lead = !i;
        u32 node, n = 0U, muted = 0U, listed = 0U;
        const struct menu_node *at;
        u8 behind[MENU_ROWS_MAX];
        char words[64];
        if (i >= count) {
            jy_greek(x + 4, y + 8, w - 8, (h - 12) / 9, i * 31U + 3U);
            continue;
        }
        u32 item = item_on_row(i);
        if (item < ITEM_MEDIA) {
            const char *name = item_name(item);
            if (name) jy_game(i, item, ink_name(name, words, sizeof(words)), lit);
            continue;
        }
        node = menu_row[i];
        at = &menu_node[node];
        u32 ink = lit ? JRED : row_is_muted(i) ? INK_SOFT : INK_TEXT;
        const struct ink_font *heading = lead ? &jy_mast : &jy_head;
        const char *title = ink_title(at->label, words, sizeof(words));
        if (ink_width(heading, title) > w - 10) heading = &jy_text; /* a long word, whole */
        (void)jy_centre(heading, x + w / 2, y + (lead ? 26 : 17), title, ink, w - 10);
        int top = y + (lead ? 58 : 36);
        if (lit) look_chosen(y, top);
        jy_rule(x + w / 2 - 20, x + w / 2 + 20, top - 4, 1);
        if (at->kind == MENU_KIND_PAGE) n = menu_page_rows(node, behind, &muted);
        else if (at->kind == MENU_KIND_LIST && list_known(at->target)) n = list_count(at->target);
        int left = x + 6, wide = w - 12;
        if (lead) {
            /* The lead has a picture. */
            ink_fill(x + 8, top + 6, x + 150, y + h - 8, INK_BACK, 256U);
            ink_icon(x + 79, (top + y + h) / 2, ink_node_icon(node), 84, INK_TEXT);
            left = x + 164, wide = w - 170;
        }
        if (at->kind == MENU_KIND_PAGE && n) {
            for (u32 j = 0U; j < n && top + 10 + (int)listed * 18 < y + h - 14; j++, listed++)
                (void)jy_draw_text(&jy_note, left, top + 10 + (int)j * 18,
                               ink_title(menu_node[behind[j]].label, words, sizeof(words)),
                               INK_TEXT, wide);
        } else if (n) {
            u32 length = append_number(words, 0U, n);
            words[length++] = ' ', words[length++] = 'i', words[length++] = 'n';
            words[length++] = 's', words[length++] = 'i', words[length++] = 'd';
            words[length++] = 'e';
            words[length] = 0;
            (void)jy_draw_text(&jy_note, left, top + 10, words, INK_TEXT, wide);
            listed = 1U;
        }
        if (top + 8 + (int)listed * 18 < y + h - 16)
            jy_greek(left, top + 4 + (int)listed * 18, wide,
                     (y + h - 8 - top - 4 - (int)listed * 18) / 9, i * 17U + 1U);
        if (lit) jy_pencil(x + 2, y + 2, x + w - 3, y + h - 3);
    }
}

/* The game's photograph in the story, in a thin frame. */
static int jy_print(const struct cv_cover *art, int cx, int top, int room_w, int room_h) {
    if (!art || !art->w) return 0;
    int wide = room_w, high = art->h * wide / art->w;
    if (high > room_h) high = room_h, wide = art->w * high / art->h;
    int px = cx - wide / 2;
    (void)cv_fit(art, px, top, wide, high);
    ink_fill(px - 4, top - 4, px + wide + 4, top - 3, JRULE, 256U);
    ink_fill(px - 4, top + high + 3, px + wide + 4, top + high + 4, JRULE, 256U);
    ink_fill(px - 4, top - 4, px - 3, top + high + 4, JRULE, 256U);
    ink_fill(px + wide + 3, top - 4, px + wide + 4, top + high + 4, JRULE, 256U);
    return 1;
}

/* A headline on up to two lines, centred. Returns the line after it. */
static int jy_headline(int cx, int y, const char *text, int limit) {
    char first[96];
    u32 cut = 0U, at = 0U;
    if (ink_width(&jy_head, text) > limit)
        for (; text[at] && at + 1U < sizeof(first); at++) {
            first[at] = text[at];
            if (text[at] != ' ') continue;
            first[at] = 0;
            if (ink_width(&jy_head, first) > limit) break;
            first[at] = ' ', cut = at;
        }
    if (cut) {
        for (at = 0U; at < cut; at++) first[at] = text[at];
        first[cut] = 0;
        (void)jy_centre(&jy_head, cx, y, first, INK_TEXT, limit);
        y += 32;
        text += cut + 1U;
    }
    (void)jy_centre(&jy_head, cx, y, text, INK_TEXT, limit);
    return y + 30;
}

/* The story of the chosen headline, in the right-hand columns. */
static void jy_story(u32 item, const char *name) {
    int x0 = 376, x1 = 704, cx = (x0 + x1) / 2, y;
    u32 count = 0U, muted = 0U;
    const struct menu_node *node = 0;
    u8 behind[MENU_ROWS_MAX];
    char words[96];
    if (item >= ITEM_NODE && item < ITEM_SYSTEM) node = &menu_node[item & ITEM_INDEX];
    y = jy_headline(cx, JTOP + 18, name, x1 - x0 - 8);
    jy_rule(cx - 30, cx + 30, y - 10, 1);
    struct game_facts facts;
    char who[48], what[52], players[20];
    int told = look_facts(&facts);
    if (told) {
        (void)join_facts(who, sizeof(who), facts.maker, ", ", facts.year);
        (void)join_facts(what, sizeof(what), facts.genre, ". ",
                         facts.players[0] ? ink_note(facts.players, players, sizeof(players)) : "");
    }
    const struct cv_cover *art = item < ITEM_MEDIA ? cv_get(item) : 0;
    if (jy_print(art, cx, y + 4, 260, 414 - y - (told ? 40 : 0))) {
        if (told) {
            (void)jy_centre(&jy_note, cx, 405, who, INK_TEXT, x1 - x0);
            (void)jy_centre(&jy_note, cx, 424, what, INK_SOFT, x1 - x0);
        }
        return;
    }
    if (node && node->kind == MENU_KIND_PAGE)
        count = menu_page_rows(item & ITEM_INDEX, behind, &muted);
    if (node && node->kind == MENU_KIND_LIST && node->target != MENU_LIST_SEARCH &&
        list_known(node->target))
        count = list_count(node->target);
    ink_fill(x0 + 8, y + 2, x0 + 150, y + 144, INK_BACK, 256U);
    ink_icon(x0 + 79, y + 73, ink_item_icon(item), 96, INK_TEXT);
    if (node && node->kind == MENU_KIND_PAGE && count) {
        for (u32 i = 0U; i < count && i < 7U; i++)
            (void)jy_draw_text(&jy_note, x0 + 164, y + 14 + (int)i * 20,
                           ink_title(menu_node[behind[i]].label, words, sizeof(words)), INK_TEXT,
                           x1 - x0 - 168);
    } else if (count) {
        u32 length = append_number(words, 0U, count);
        words[length] = 0;
        (void)jy_draw_text(&jy_mast, x0 + 170, y + 56, words, INK_TEXT, 150);
        (void)jy_draw_text(&jy_note, x0 + 170, y + 100, "inside", INK_SOFT, 150);
    } else {
        jy_greek(x0 + 164, y + 8, x1 - x0 - 168, 15, item * 7U);
    }
    if (told) {
        jy_rule(cx - 30, cx + 30, y + 160, 1);
        (void)jy_centre(&jy_note, cx, y + 184, who, INK_TEXT, x1 - x0);
        (void)jy_centre(&jy_note, cx, y + 204, what, INK_SOFT, x1 - x0);
    } else if (y + 160 < 410) {
        jy_greek(x0 + 8, y + 160, 150, (422 - y - 160) / 9, item * 3U + 1U);
        jy_greek(x0 + 170, y + 160, x1 - x0 - 174, (422 - y - 160) / 9, item * 5U + 2U);
    }
}

static void jy_index(u32 level) {
    u32 count = current_count(), first = 0U;
    if (selection >= 4U) first = selection - 4U;
    if (count > JROWS && first > count - JROWS) first = count - JROWS;
    if (count <= JROWS) first = 0U;
    ink_fill(366, JTOP - 6, 367, 430, JRULE, 256U);
    for (u32 n = 0U; n < JROWS && first + n < count; n++) {
        u32 row = first + n, item = item_on_row(row);
        int y = JTOP + (int)n * JROW, middle = y + JROW / 2 - 2;
        int lit = row == selection, muted, star, right = 352, x = 34;
        const char *name = item_name(item), *value;
        char words[96];
        if (n) ink_fill(18, y - 1, 352, y, JGREY, 256U);
        if (lit) look_chosen(y, y + JROW);
        if (!name) continue;
        muted = view == VIEW_MENU && row_is_muted(row);
        value = ink_row_value(item, &name);
        star = !value && view != VIEW_FAVORITES && is_item_favorite(item);
        if (item >= ITEM_NODE && item < ITEM_SYSTEM) name = ink_title(name, words, sizeof(words));
        else if (item < ITEM_SYSTEM || item >= ITEM_CATEGORY) name = ink_name(name, words, sizeof(words));
        else name = ink_system(name, words, sizeof(words));
        u32 ink = lit ? JRED : muted ? INK_SOFT : INK_TEXT;
        if (lit) {
            /* A tick of the pencil and a line under it. */
            ink_segment(14.0f, (float)middle - 2.0f, 20.0f, (float)middle + 6.0f, 2.0f, JRED);
            ink_segment(20.0f, (float)middle + 6.0f, 30.0f, (float)middle - 9.0f, 2.0f, JRED);
            ink_segment(34.0f, (float)(y + JROW - 4), 350.0f, (float)(y + JROW - 6), 1.6f, JRED);
        }
        if (value) {
            char value_words[64];
            const char *text = ink_title(value, value_words, sizeof(value_words));
            int width = ink_width(&jy_text, text);
            int chevrons = lit && view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING;
            if (width > 140) width = 140;
            if (chevrons) {
                (void)jy_draw_text(&jy_text, right - 12, middle, ">", ink, 16);
                (void)jy_draw_text(&jy_text, right - 28 - width, middle, "<", ink, 16);
                right -= 15;
            }
            (void)jy_draw_text(&jy_text, right - width, middle, text, ink, width + 4);
            right -= width + (chevrons ? 24 : 12);
        }
        int end = jy_draw_text(&jy_text, x, middle, name, ink, right - x - (star ? 24 : 0));
        if (star) ink_icon(end + 14, middle, XI_STAR, 16, JRED);
        if (lit) jy_story(item, name);
    }
    (void)level;
}

/* The page on screen, whole, into `to`. */
static void jy_compose(u32 *to) {
    u32 root, level, count = current_count();
    int sheet = view == VIEW_ADD || view == VIEW_CHOICES || view == VIEW_SEARCH;
    char words[96], note[64];
    u32 length = 0U;
    ink_where(&root, &level);
    ink_into(to, INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
    if (!level) {
        jy_front();
        return;
    }
    jy_date_surface = 0;
    if (sheet) {
        ink_sheet(jy_scratch.sheet, 384, JRED);
        ink_into(to, INK_SW, INK_FOOT);
        for (int y = 0; y < 384; y++)
            for (int x = 0; x < INK_W; x++)
                to[(28 + y) * INK_SW + (INK_SW - INK_W) / 2 + x] = jy_scratch.sheet[y * INK_W + x];
        ink_fill((INK_SW - INK_W) / 2 - 8, 16, (INK_SW + INK_W) / 2 + 8, 19, JRULE, 256U);
        ink_fill((INK_SW - INK_W) / 2 - 8, 420, (INK_SW + INK_W) / 2 + 8, 423, JRULE, 256U);
        return;
    }
    jy_rule(14, 706, 10, 1);
    if (level > 1U) {
        int end = jy_draw_text(&jy_note, 16, 36, ink_title(menu_node[root].label, words, sizeof(words)),
                           INK_SOFT, 140) + 10;
        (void)jy_draw_text(&jy_head, end, 34, ink_place(root, words, sizeof(words)), INK_TEXT,
                       420 - end);
    } else {
        (void)jy_draw_text(&jy_head, 16, 34, ink_place(root, words, sizeof(words)), INK_TEXT, 400);
    }
    (void)ink_status(704, 36, INK_TEXT);
    jy_rule(14, 706, 56, 3);
    jy_rule(14, 706, 62, 1);
    jy_index(level);
    if (!count && view != VIEW_MENU)
        (void)jy_draw_text(&jy_text, 40, JTOP + 20,
                       ink_note(menu_word[WORD_LOADING], words, sizeof(words)), INK_SOFT, 300);
    length = append_number(note, 0U, count ? selection + 1U : 0U);
    note[length++] = ' ', note[length++] = 'o', note[length++] = 'f', note[length++] = ' ';
    length = append_number(note, length, count);
    note[length] = 0;
    (void)jy_draw_text(&jy_note, 18, 424, note, INK_SOFT, 100);
    {
        const char *told = selected_note();
        if (told)
            jy_footer_note(ink_note(told, words, sizeof(words)));
    }
}

/* A frame of the fold, t of 256. The page on top ends at a fold that travels
 * down (unfolding) or up (folding away); the flap under it is the back of the
 * paper, and it casts a shadow on the page below. */
static void jy_fold(int t) {
    u32 *to = jy_back[!jy_at.flip];
    int ease = 256 - ((256 - t) * (256 - t) >> 8);
    int edge = INK_FOOT * (jy_at.way > 0 ? ease : 256 - ease) / 256;
    const u32 *over = jy_at.way > 0 ? jy_next : jy_old;
    const u32 *under = jy_at.way > 0 ? jy_old : jy_next;
    int flap = INK_FOOT - edge < 46 ? INK_FOOT - edge : 46;
    if (edge < flap) flap = edge;
    for (int i = 0; i < edge * INK_SW / 2; i++) ((u64 *)to)[i] = ((const u64 *)over)[i];
    for (int y = edge; y < INK_FOOT; y++) {
        u32 *out = to + y * INK_SW;
        int down = y - edge;
        if (down < flap) {
            /* The print on the other side shows through, upside down. */
            const u32 *through = over + (edge - 1 - down) * INK_SW;
            u32 shade = down < 6 ? (u32)(6 - down) * 16U : (u32)down * 48U / 46U;
            for (int x = 0; x < INK_SW; x++)
                out[x] = ink_mix(ink_mix(0xf6f1e4U, through[x], 28U), 0x000000U, shade);
        } else {
            const u32 *from = under + y * INK_SW;
            u32 shade = down - flap < 18 ? (u32)(18 - (down - flap)) * 5U : 0U;
            for (int x = 0; x < INK_SW; x++)
                out[x] = shade ? ink_mix(from[x], 0x000000U, shade) : from[x];
        }
    }
}

/* Compare exact scanline damage in eight-pixel groups. */
static int jy_same_line(const u32 *a, const u32 *b) {
    const xrgb_quad *left = (const xrgb_quad *)a, *right = (const xrgb_quad *)b;
    for (int i = 0; i < INK_SW / 4; i += 2)
        if ((left[i] ^ right[i]) | (left[i+1] ^ right[i+1])) return 0;
    return 1;
}

static void jy_draw_changed(const u32 *to, const u32 *was, int shown) {
    for (int y = 0; y < INK_FOOT;) {
        if (shown && jy_same_line(to + y * INK_SW, was + y * INK_SW)) {
            y++;
            continue;
        }
        int from = y++;
        while (y < INK_FOOT &&
               (!shown || !jy_same_line(to + y * INK_SW, was + y * INK_SW))) y++;
        const xrgb_quad *in = (const xrgb_quad *)(to + from * INK_SW);
        volatile xrgb_quad *out = (volatile xrgb_quad *)(fb + (u64)from * RG34XX_FB_STRIDE);
        for (int i = 0; i < INK_SW * (y - from) / 4; i += 2) {
            out[i] = in[i]; out[i+1] = in[i+1];
        }
        BIRD_PROFILE_RECTANGLE(0, from, INK_SW, y - from);
    }
    framebuffer_barrier();
}

static void jy_present(int shown) {
    jy_draw_changed(jy_back[!jy_at.flip], jy_back[jy_at.flip], shown);
    jy_at.flip = !jy_at.flip;
}

static void jy_frame_at(u64 now) {
    int shown = jy_at.shown;
#ifdef JAY_ALWAYS_WHOLE /* for the test: every line written */
    shown = 0;
#endif
    if (jy_at.way && now < jy_at.started + JFOLD_MS) {
        jy_fold((int)((now - jy_at.started) * 256U / (JFOLD_MS ? JFOLD_MS : 1U)));
    } else {
        u32 *to = jy_back[!jy_at.flip];
        if (jy_at.way) {
            for (int i = 0; i < INK_SW * INK_FOOT / 2; i++) ((u64 *)to)[i] = ((const u64 *)jy_next)[i];
            jy_at.way = 0;
        } else {
            jy_compose(to);
        }
    }
    jy_present(shown);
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
    may = jy_at.shown && look_may_animate() && !saver && !menu_dim_level;
    same = jy_at.shown && view == jy_at.view && menu_page == jy_at.page && place == jy_at.place;
    jy_at.way = 0;
    cv_want = ITEM_NONE; /* this frame says what it lacks */
    if (!same) {
        jy_date_surface = 0;
        int sheet = view == VIEW_ADD || jy_at.view == VIEW_ADD || view == VIEW_CHOICES ||
                    jy_at.view == VIEW_CHOICES;
        if (may && !sheet && level != jy_at.level) {
            jy_at.way = level > jy_at.level ? 1 : -1;
            for (int i = 0; i < INK_SW * INK_FOOT / 2; i++)
                ((u64 *)jy_old)[i] = ((const u64 *)jy_back[jy_at.flip])[i];
            jy_compose(jy_next);
            /* One step already, so the first frame shows the press. */
            jy_at.started = now - JFRAME_MS;
        }
    }
    jy_at.view = view, jy_at.page = menu_page, jy_at.place = place, jy_at.level = level;
    jy_frame_at(now);
    ink_show_foot(&jy_at.foot, jy_at.shown, level);
    jy_at.shown = 1;
    jy_at.next = now + JFRAME_MS;
    pending_render_invalid = 0U;
    displayed_charging_state = charging_state;
    displayed_battery_percent = battery_percent;
    return 1;
}

/* Before anything can be chosen: the masthead over blank columns. */
static int look_startup(void) {
    if (!look_screen()) return 0;
    if (input_fd >= 0) return 1;
    ink_into(jy_back[1], INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
#ifdef BIRD_GOODBYE
    (void)jy_centre(&jy_mast, INK_SW / 2, 30, LOOK_SAYS("The Daily"), INK_TEXT, 600);
#else
    (void)jy_centre(&jy_mast, INK_SW / 2, 30, "The Daily", INK_TEXT, 600);
#endif
    jy_rule(14, 706, 60, 3);
    jy_rule(14, 706, 82, 1);
    ink_show(jy_back[1], 0, INK_FOOT);
    pending_render_invalid = 0U;
    framebuffer_barrier();
    return 1;
}

static void look_input(void) {}

/* The d-pad on the front page: to the story that way. */
static int look_press(u32 code, int *redraw) {
    static const u8 to[9][4] = { /* left, right, up, down */
        {6, 3, 2, 1}, {8, 2, 0, 0}, {1, 4, 0, 0}, {0, 6, 5, 4}, {2, 7, 3, 5},
        {2, 8, 4, 3}, {3, 0, 8, 7}, {4, 0, 6, 8}, {5, 1, 7, 6},
    };
    u32 count = menu_row_count > 9U ? 9U : menu_row_count, next = selection, way;
    *redraw = 0;
    if (view != VIEW_MENU || menu_page || code_state || !count) return 0;
    if (code == BTN_DPAD_LEFT) way = 0U;
    else if (code == BTN_DPAD_RIGHT) way = 1U;
    else if (code == BTN_DPAD_UP) way = 2U;
    else if (code == BTN_DPAD_DOWN) way = 3U;
    else return 0;
    /* Past the empty columns, on in the same direction. */
    for (u32 step = 0U; step < 9U; step++) {
        next = to[next % 9U][way];
        if (next < count) break;
    }
    if (next >= count) next = count - 1U;
    if (next == selection) return 1;
    reset_selected_text_scroll();
    (void)go_to_menu_page(MENU_NODE_HOME, menu_row[next]);
    *redraw = 1;
    chime(code == BTN_DPAD_LEFT || code == BTN_DPAD_RIGHT ? '1' : CHIME_MOVE);
    return 1;
}

static u64 look_poll_timeout(u64 timeout_ms) {
    u64 now = boot_ms(), wait;
    timeout_ms = look_hold_timeout(now, timeout_ms);
    if (jy_at.shown && !jy_at.way && lk_idle_wanted()) return 0U;
    if (!jy_at.way || saver || menu_dim_level) return timeout_ms;
    wait = jy_at.next > now ? jy_at.next - now : 0U;
    return wait < timeout_ms ? wait : timeout_ms;
}

static void look_service(void) {
    u64 now = boot_ms();
    int unused = 0;
    (void)look_hold_over(now); /* nothing moves by itself */
    if (jy_at.shown && !jy_at.way && lk_idle_wanted() && look_screen()) {
        lk_idle();
        jy_frame_at(now);
        return;
    }
    if (!jy_at.way || saver || menu_dim_level || now < jy_at.next) return;
    jy_at.next = now + JFRAME_MS;
    (void)sys_ioctl(fb_fd, INK_VSYNC, &unused);
    jy_frame_at(now);
}

/* ---- the panel on the Menu button (docs/MENU.md, The quick panel) ---- */

/* A piece torn out of the paper: its own masthead, a story a row, and the red
 * pencil round the chosen one. */
static struct quick_rect look_panel_draw(const struct quick_view *v) {
    char text[64];
    int h = 116 + v->count * 44, x0 = 130, x1 = 590, top = (INK_SH - h) / 2, bottom = top + h;
    ink_into((u32 *)(void *)fb, INK_SW, INK_SH);
    for (int x = x0; x < x1; x++) { /* torn above and below */
        u32 n = (u32)x * 2654435761U;
        int a = (int)(n >> 29), b = (int)(n >> 26 & 7U);
        ink_fill(x + 6, top + a + 6, x + 7, bottom - b + 6, 0x6b6456U, 256U);
        ink_fill(x, top + a, x + 1, bottom - b, INK_PAPER, 256U);
    }
    jy_draw_text(&jy_mast, x0 + 22, top + 36, ink_title(v->title, text, sizeof(text)), INK_TEXT, 300);
    if (v->battery[0])
        jy_draw_text(&jy_note, x1 - 22 - ink_width(&jy_note, v->battery), top + 36, v->battery, INK_SOFT, 80);
    ink_fill(x0 + 18, top + 62, x1 - 18, top + 65, JRULE, 256U);
    ink_fill(x0 + 18, top + 68, x1 - 18, top + 69, JRULE, 256U);
    for (int row = 0; row < v->count; row++) {
        int mid = top + 94 + row * 44;
        if (row == v->at) { /* the pencil went round twice */
            ink_box(x0 + 22, mid - 21, x1 - 26, mid + 20, 20, JRED);
            ink_box(x0 + 26, mid - 18, x1 - 29, mid + 17, 17, INK_PAPER);
            ink_segment((float)(x0 + 40), (float)(mid + 21), (float)(x1 - 60), (float)(mid + 17), 1.2f, JRED);
        } else if (row) {
            ink_fill(x0 + 40, mid - 23, x1 - 40, mid - 22, JGREY, 256U);
        }
        jy_draw_text(&jy_head, x0 + 46, mid, ink_title(v->label[row], text, sizeof(text)), INK_TEXT, 290);
        if (row == v->light) {
            int at = x1 - 50 - ink_width(&jy_text, v->value);
            jy_draw_text(&jy_text, at, mid, v->value, INK_TEXT, 90);
            jy_draw_text(&jy_text, at - 18, mid, "<", JRED, 20);
            jy_draw_text(&jy_text, x1 - 44, mid, ">", JRED, 20);
        }
    }
    int x = x0 + 22, y = bottom - 26;
    x = jy_draw_text(&jy_note, x, y, "A ", JRED, 40);
    x = jy_draw_text(&jy_note, x, y, ink_note(v->open, text, sizeof(text)), INK_SOFT, 150) + 24;
    x = jy_draw_text(&jy_note, x, y, "B ", JRED, 40);
    jy_draw_text(&jy_note, x, y, ink_note(v->back, text, sizeof(text)), INK_SOFT, 150);
    return (struct quick_rect){x0, top, x1 + 7, bottom + 8};
}

#ifdef BIRD_GOODBYE
#define LOOK_GOODBYE
static void look_goodbye(void) {
    if (!look_startup()) return;
    goodbye_foot(INK_FOOT);
}
#endif
