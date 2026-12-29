/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The actual date and native glyph masks, on the hosted film framebuffer. */
#define main film_main
#define BIRD_LOOK "pigeonholes/look.h"
#include "../../../tools/look/film.c"
#undef main

static u32 actual[PW * PH];

/* Only date glyphs stay in the large font. No weekday may silently
 * turn into a space, including a translated accented capital. */
static int date_letters(const char *text) {
    text = look_said(text);
    while (*text) {
        int gap = *text == ' ';
        const struct pg_glyph *g = pg_next_glyph(&pg_big, &text);
        if ((!g->width || !g->height) && !gap) return 0;
        if (g->at + g->width * g->height > sizeof(pg_big_bits)) return 0;
    }
    return 1;
}

static int check_dates(void) {
    static u8 glyphs[1 + 8 + 24];
    glyphs[0] = 1U;
    for (u32 i = 1U; i < sizeof(glyphs); i++) glyphs[i] = 0xffU;
    menu_glyphs = glyphs;
    menu_wide_glyphs = 1U;
    fb = film_screen;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    look_drew = 1U; /* the actual look owns its footer, not the plain-menu fallback */
    struct pg_date now = {.year = 2026, .month = 12, .day = 24, .weekday = 4};
    language = 0U;
    if (!date_letters("Sun Mon Tue Wed Thu Fri Sat 0123456789/")) return 1;
    static const char *const days[] = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"};
    for (u32 i = 0; i < 7U; i++) {
        char date[16];
        snprintf(date, sizeof(date), "%s 12/28", days[i]);
        if (pg_width(&pg_big, date) > PG_DATE_W) {
            fprintf(stderr, "pigeonholes: truncated English date %s\n", date);
            return 1;
        }
    }
    pg_paper();
    pg_date_line(now);
    memcpy(actual, pg_back, sizeof(actual));
    pg_paper();
    pg_middle(&pg_big, 360, PG_DATE_Y, "Thu 12/24", 0x818183U, PW);
    if (memcmp(actual, pg_back, sizeof(actual))) { fprintf(stderr, "pigeonholes: literal English fallback differs\n"); return 1; }
    language = LANGUAGE_UNKNOWN;
    pg_paper();
    pg_date_line(now);
    if (memcmp(actual, pg_back, sizeof(actual))) return 1;
    for (u32 choice = 1U; choice < sizeof(bird_date_locales) / sizeof(bird_date_locales[0]); choice++) {
        language = choice;
        const struct bird_date_locale *locale = bird_date_selected();
        if (!locale) { fprintf(stderr, "pigeonholes: missing locale %u\n", choice); return 1; }
        for (u32 month = 1U; month <= 12U; month++)
            for (u32 weekday = 0U; weekday < 7U; weekday++) {
                char words[64];
                now.month = month, now.weekday = weekday, now.day = 28U;
                u32 n = bird_date_local(locale, words, now.year, now.month, now.day, now.weekday,
                                       BIRD_DATE_NUMERIC | BIRD_DATE_WEEKDAY);
                struct bird_date_glyph_context saved = bird_date_enter(locale);
                int fits = locale->glyphs ? n * 6U <= PG_DATE_W : pg_width(&pg_big, words) <= PG_DATE_W || pg_width(&pg_mid, words) <= PG_DATE_W;
                if (!locale->glyphs && !date_letters(words)) {
                    fprintf(stderr, "pigeonholes: missing date letter, locale %u weekday %u\n", choice, weekday);
                    return 1;
                }
                bird_date_leave(saved);
                if (!n || !fits) { fprintf(stderr, "pigeonholes: date width locale %u month %u weekday %u\n", choice, month, weekday); return 1; }
                pg_paper();
                memcpy(actual, pg_back, sizeof(actual));
                pg_date_line(now);
                if (menu_glyphs != glyphs || menu_wide_glyphs != 1U || fb != film_screen) { fprintf(stderr, "pigeonholes: glyph context locale %u\n", choice); return 1; }
                int changed = 0;
                for (int y = 0; y < PH; y++)
                    for (int x = 0; x < PW; x++)
                        if (actual[y * PW + x] != pg_back[y * PW + x]) {
                            if (x < 360 - PG_DATE_W / 2 - 2 || x >= 360 + PG_DATE_W / 2 + 2 || y < PG_DATE_Y - 24 || y >= PG_DATE_Y + 24) { fprintf(stderr, "pigeonholes: date bounds locale %u month %u weekday %u at %d,%d\n", choice, month, weekday, x, y); return 1; }
                            changed = 1;
                        }
                if (!changed) { fprintf(stderr, "pigeonholes: blank date locale %u month %u weekday %u\n", choice, month, weekday); return 1; }
            }
    }
    puts("pigeonholes: date widths, fallback and glyph restoration verified");
    return 0;
}

/* Compare the direct letter masks to the previous generic same-size call,
 * including its clipping at all four edges and partially covered pixels. */
static int check_masks(void) {
    static const int points[][2] = {{-12, 30}, {PW - 10, 30}, {100, -10},
                                  {100, PH - 2}, {-100, 30}, {PW + 10, 30}, {100, 100}};
    language = 0U;
    int partial = 0;
    for (u32 i = 0U; i < sizeof(points) / sizeof(points[0]); i++) {
        int x = points[i][0], y = points[i][1], pen = x;
        int top = y - pg_small.ascent * 60 / 100 - 2;
        const char *text = "Ab!";
        pg_paper();
        (void)pg_text(&pg_small, x, y, text, PG_INK, 200);
        memcpy(actual, pg_back, sizeof(actual));
        pg_paper();
        while (*text) {
            const struct pg_glyph *g = pg_next_glyph(&pg_small, &text);
            const u8 *bits = pg_small.bits + g->at;
            for (int at = 0; at < g->width * g->height; at++)
                if (bits[at] && bits[at] != 255U) partial = 1;
            pg_mask(pen + g->left, top + g->top, bits, g->width, g->height,
                    g->width, g->height, PG_INK, 256U);
            pen += g->advance;
        }
        if (memcmp(actual, pg_back, sizeof(actual))) return 1;
    }
    if (!partial) return 1;
    puts("pigeonholes: native letter masks match generic alpha and clip reference");
    return 0;
}

/* Home can be used before the card. A raised tile stays filled all the way
 * to its lower edge throughout the sweep of light. */
static int check_home(void) {
    sc.card = (struct pg_rect){100, 60, PG_LIFT_W, PG_LIFT_H};
    sc.inset = pg_insets(1);
    for (u32 scene = 0; scene < PG_HOME_ART; scene++) {
        if (!sc_ready(scene)) return 1;
        sc_draw(scene, 0U, 1);
        memcpy(actual, pg_back, sizeof(actual));
        pg_paper();
        /* Changing the title must erase its whole imprint and leave the
         * first picture available for when the English name comes back. */
        sc_draw(scene, 0U, 0);
        const struct pg_home_art *h = &pg_home[scene];
        int different = 0;
        if (h->x + h->w > SC_W || h->y + h->h > SC_H) return 1;
        for (u32 i = 0; i < SC_ART; i++) {
            if (sc_front[scene][i] == sc_back[scene][i]) continue;
            if (i % SC_W - h->x >= h->w || i / SC_W - h->y >= h->h) return 1;
            different++;
        }
        if (!different) return 1;
        sc_draw(scene, 900U, 1);
        int x = sc.card.x + sc.card.w / 2, y = sc.card.y + sc.card.h - 1;
        while (y > sc.card.y && sc.inset[y - sc.card.y] == sc.card.w / 2) y--;
        if (y < sc.card.y + (sc.card.h + SC_H) / 2 - 1) return 1;
        if (pg_back[y * PW + x] != (sc_back[scene][SC_ART - SC_W / 2] & 0xffffffU)) return 1;
        for (int row = sc.card.y; row <= y; row++) {
            int from, to;
            sc_span(row, &from, &to);
            if (memcmp(actual + row * PW + from, pg_back + row * PW + from,
                       (to - from) * sizeof(u32))) return 1;
        }
    }
    sc.inset = 0;
    storage_ready = 1;
    if (pg_reading()) return 1;
    look_apps_ready = 1;
    if (!pg_reading()) return 1;

    /* The launcher classifies a press before it asks look_press to act. */
    view = VIEW_MENU;
    menu_page = 0;
    menu_row_count = 2;
    menu_row[0] = MENU_NODE_PLAY;
    menu_row[1] = MENU_NODE_MANAGE;
    selection = 0;
    pg_dock = 1;
    int direction, redraw;
    u32 steps;
    if (look_move(BTN_EAST, &direction, &steps) || pg_dock != 1 ||
        look_press(BTN_EAST, &redraw) || pg_dock || selection != 1) return 1;
    puts("pigeonholes: Home art, deferred reads and the Settings shortcut verified");
    return 0;
}

/* A moving tile only repaints its inside. The translucent outer rim must
 * look the same at rest after a sweep as it did on the first frame. */
static int check_rim(void) {
    const struct pg_rect cell = {110, 32, PG_LIFT_W, PG_LIFT_H};
    sc.card = cell;
    sc.inset = pg_insets(1);
    for (u32 scene = 0; scene < PG_HOME_ART; scene++) {
        pg_paper();
        for (int i = 0; i < 3; i++) {
            pg_again = i != 0;
            sc_draw(scene, 0U, 1);
            if (i == 1) sc_gloss(569U, scene);
            pg_outline(cell, 1, 0xbfbfc1U);
            if (!i) memcpy(actual, pg_back, sizeof(actual));
            if (i == 1 && !memcmp(actual, pg_back, sizeof(actual))) {
                fprintf(stderr, "pigeonholes: no light on %s\n", pg_home[scene].name);
                return 1;
            }
        }
        pg_again = 0;
        if (memcmp(actual, pg_back, sizeof(actual))) {
            fprintf(stderr, "pigeonholes: rim changed on %s during a sweep of light\n", pg_home[scene].name);
            return 1;
        }
    }
    sc.inset = 0;
    /* Erasing an adjacent tile must leave this rim untouched. */
    pg_paper();
    pg_outline(pg_cell(0), 0, 0xbfbfc1U);
    memcpy(actual, pg_back, sizeof(actual));
    struct pg_rect next = pg_tile_area(1);
    pg_paper_rows(next.x, next.y, next.w, next.h);
    if (memcmp(actual, pg_back, sizeof(actual))) {
        fprintf(stderr, "pigeonholes: the next tile erased part of this rim\n");
        return 1;
    }
    puts("pigeonholes: moving selection preserves both rims");
    return 0;
}

/* Without a jacket the name goes in the middle, clear of the favorite
 * star. Test a page coming on and one going off the edges of the panel. */
static int check_titles(void) {
    const char *text = "A Long Name 2";
    static const int x0[] = {-68, 128, PW - 92};
    const struct pg_font *font = &pg_mid;
    int width = pg_width(font, "A Long Name");
    pg_paper();
    pg_two_lines(font, 260, 270, 22, text, PG_INK, width);
    memcpy(actual, pg_back, sizeof(actual));
    pg_paper();
    pg_middle(font, 260, 259, "A Long", PG_INK, width);
    pg_middle(font, 260, 281, "Name 2", PG_INK, width);
    if (memcmp(actual, pg_back, sizeof(actual))) return 1;
    /* Less room than the dots themselves. */
    if (pg_text(font, 99, 88, text, PG_INK, 2) != 99) return 1;
    for (u32 i = 0; i < sizeof(x0) / sizeof(x0[0]); i++) {
        const struct pg_rect cell = {x0[i], 42, PG_TILE_W, PG_TILE_H};
        pg_paper();
        sc.card = cell;
        sc.inset = pg_insets(0);
        pg_title_tile(cell, "", i * 7321U);
        memcpy(actual, pg_back, sizeof(actual));
        pg_title_tile(cell, "Mountain Biking 2", i * 7321U);
        int changes = 0;
        for (int j = 0; j < PW * PH; j++) {
            if (actual[j] == pg_back[j]) continue;
            int x = j % PW - cell.x, y = j / PW - cell.y;
            if (x < 0 || x >= cell.w || y < 0 || y >= cell.h ||
                (x >= cell.w - 29 && y < 27)) return 1;
            changes++;
        }
        if (!changes) return 1;
    }
    sc.inset = 0;
    puts("pigeonholes: title breaks, clipping and room for the favorite star verified");
    return 0;
}

/* Two sizes of a mark in one sector. A short read or a bad length must
 * leave the game on its cover. No leftover pixels from the previous game. */
static int check_marks(void) {
    static u8 store[ART_UNIT] = {
        2, 0, 1, 0, 14, 0, 0, 0,
        0xff, 1, 20, 200, 123, 0xc0,
        0xfe, 10, 20, 30, 0xc1,
    };
    struct art_entry entry = {.at = 0, .about = 1, .width = 3, .height = 1, .kind = 'Q'};
    FILE *file = tmpfile();
    if (!file) return 1;
    u32 pixels[4] = {0U, 0U, 0U, 12345U}, w = 0, h = 0;
    int was = art_pix_fd;
    art_pix_fd = fileno(file);
    if (pg_mark_read(&entry, 0, pixels, &w, &h)) return 1;
    if (fwrite(store, 1, sizeof(store), file) != sizeof(store) || fflush(file)) return 1;
    if (pg_mark_read(&entry, 0, pixels, &w, &h) != 2 || w != 2U || h != 1U ||
        pixels[0] != 0x7b0114c8U || pixels[1] != pixels[0] || pixels[2] != 0U) return 1;
    if (pg_mark_read(&entry, 1, pixels, &w, &h) != 2 || w != 3U || h != 1U ||
        pixels[0] != 0xff0a141eU || pixels[1] != pixels[0] || pixels[2] != pixels[0]) return 1;
    entry.width = 449;
    if (pg_mark_read(&entry, 1, pixels, &w, &h)) return 1;
    entry.width = 3;
    entry.height = 175;
    if (pg_mark_read(&entry, 1, pixels, &w, &h)) return 1;
    entry.height = 1;
    entry.about = 257;
    if (pg_mark_read(&entry, 0, pixels, &w, &h)) return 1;
    entry.about = 1;
    store[4] = 13; /* the last pixel crosses the boundary */
    rewind(file);
    if (fwrite(store, 1, sizeof(store), file) != sizeof(store) || fflush(file)) return 1;
    if (pg_mark_read(&entry, 0, pixels, &w, &h)) return 1;
    store[4] = 14;
    store[13] = 0xc2; /* a run past the end of the destination */
    rewind(file);
    if (fwrite(store, 1, sizeof(store), file) != sizeof(store) || fflush(file)) return 1;
    if (pg_mark_read(&entry, 0, pixels, &w, &h) || pixels[3] != 12345U) return 1;
    art_pix_fd = was;
    fclose(file);
    puts("pigeonholes: both mark sizes, alpha, short reads and invalid lengths verified");
    return 0;
}

int main(void) {
    return check_dates() || check_masks() || check_home() || check_rim() || check_titles() || check_marks();
}
