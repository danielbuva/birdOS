/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The actual date and native glyph masks, on the hosted film framebuffer. */
#define main film_main
#define BIRD_LOOK "pigeonholes/look.h"
#include "../../../tools/look/film.c"
#undef main

static u32 actual[PW * PH];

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
    pg_paper();
    pg_date_line(now);
    memcpy(actual, pg_back, sizeof(actual));
    pg_paper();
    pg_middle(&pg_big, 360, PG_DATE_Y, "Thu 12/24", 0x7a7a7cU, 180);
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
                int fits = locale->glyphs ? n * 6U <= 180U : pg_width(&pg_big, words) <= 180 || pg_width(&pg_mid, words) <= 180;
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
                            if (x < 268 || x >= 452 || y < PG_DATE_Y - 24 || y >= PG_DATE_Y + 24) { fprintf(stderr, "pigeonholes: date bounds locale %u month %u weekday %u at %d,%d\n", choice, month, weekday, x, y); return 1; }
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
        sc_draw(scene, 0U);
        memcpy(actual, pg_back, sizeof(actual));
        pg_paper();
        sc_draw(scene, 900U);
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

int main(void) {
    return check_dates() || check_masks() || check_home();
}
