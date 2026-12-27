/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Compare the real Jay note area with a deliberately shortened reference.
 * These original test letters are not translations or user data. */
#define main film_main
#define BIRD_LOOK "jay/look.h"
#include "../../../tools/look/film.c"
#undef main

static void render_note(const char *note, u32 *to) {
    menu_setting[SETTING_BRIGHTNESS_STEP].choice[0].note = note;
    jy_compose(to);
}

static int check_note(const char *long_note, const char *visible) {
    static unsigned number; ++number;
    render_note(long_note, jy_back[0]);
    render_note("", jy_back[1]);
    /* Draw the literal expected reference, without passing it through note
     * sentence case a second time. A mixed note may have an ASCII prefix. */
    (void)jy_draw_text(&jy_note, 130, 424, visible, JRED, 224);
    if (memcmp(jy_back[0], jy_back[1], sizeof(jy_back[0]))) {
        fprintf(stderr,"jay: note case %u does not match its visible ellipsis\n",number);
        return 1;
    }
    return 0;
}

/* A cold date and the rectangle reused from the previous complete page
 * must match every pixel, including at midnight, a changed zone or locale.
 * The film's real-time origin is 2026-12-24, so test later days. */
static void date_surface(u32 *to) {
    ink_into(to, INK_SW, INK_FOOT);
    ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
    jy_date(16, 72);
}

static int check_date_cache(void) {
    const u8 *glyphs = menu_glyphs;
    u32 wide = menu_wide_glyphs;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    for (u32 choice = 0U; choice < sizeof(bird_date_locales) / sizeof(bird_date_locales[0]); choice++) {
        language = choice;
        for (u32 month = 1U; month <= 12U; month++) {
            film_ms = ((u64)ink_days(2027, month, 28) * 86400U - 1798143300U) * 1000U;
            const struct bird_date_locale *locale = bird_date_selected();
            if (locale && !locale->glyphs) {
                char words[64];
                struct bird_date_glyph_context saved = bird_date_enter(locale);
                (void)bird_date_local(locale, words, 2027U, month, 28U, 0U,
                                      BIRD_DATE_YEAR | BIRD_DATE_FULL_MONTH);
                if (ink_width(&jy_note, words) > 200)
                    (void)bird_date_local(locale, words, 2027U, month, 28U, 0U, BIRD_DATE_YEAR);
                int fits = ink_width(&jy_note, words) <= 200;
                bird_date_leave(saved);
                if (!fits) {
                    fprintf(stderr, "jay: year does not fit, language %u month %u\n", choice, month);
                    return 1;
                }
            }
            /* A changed day, including New Year's Day, cannot reuse the
             * previous date. Compare even the cold draw entering this day. */
            date_surface(jy_back[0]);
            date_surface(jy_back[1]);
            jy_date_surface = 0;
            date_surface(jy_next);
            if (memcmp(jy_back[0], jy_next, sizeof(jy_next)) ||
                memcmp(jy_back[1], jy_next, sizeof(jy_next)) ||
                menu_glyphs != glyphs || menu_wide_glyphs != wide) {
                fprintf(stderr, "jay: date cache mismatch, language %u month %u\n", choice, month);
                for (int q = 0, n = 0; q < INK_SW * INK_FOOT && n < 20; q++)
                    if (jy_back[0][q] != jy_next[q] || jy_back[1][q] != jy_next[q]) {
                        fprintf(stderr, "%d,%d %x %x %x\n", q % INK_SW, q / INK_SW, jy_back[0][q], jy_back[1][q], jy_next[q]);
                        n++;
                    }
                fprintf(stderr, "glyph state %d %d\n", menu_glyphs == glyphs, menu_wide_glyphs == wide);
                return 1;
            }
            if (locale && choice == 3U && month == 12U) {
                struct bird_date_glyph_context saved = bird_date_enter(locale);
                ink_into(jy_back[1], INK_SW, INK_FOOT);
                ink_fill(0, 0, INK_SW, INK_FOOT, INK_PAPER, 256U);
                (void)jy_draw_text(&jy_note, 16, 72, "28 D\303\211CEMBRE 2027", INK_TEXT, 200);
                bird_date_leave(saved);
                if (memcmp(jy_back[1], jy_next, sizeof(jy_next))) {
                    fprintf(stderr, "jay: French December must draw the accented capital\n");
                    return 1;
                }
            }
            film_ms += 86400U * 1000U; /* midnight has moved to the next date */
            date_surface(jy_back[0]);
            jy_date_surface = 0;
            date_surface(jy_next);
            if (memcmp(jy_back[0], jy_next, sizeof(jy_next))) return 1;
        }
    }
    /* Same UTC instant, but a zone across the date boundary. */
    language = 8U;
    strcpy(ink_clock.zone, "America/Los_Angeles");
    date_surface(jy_back[0]);
    jy_date_surface = 0;
    date_surface(jy_next);
    if (memcmp(jy_back[0], jy_next, sizeof(jy_next))) return 1;
    ink_clock.zone[0] = 0;
    language = LANGUAGE_UNKNOWN;
    date_surface(jy_back[1]);
    jy_date_surface = 0;
    date_surface(jy_next);
    if (memcmp(jy_back[1], jy_next, sizeof(jy_next)) ||
        menu_glyphs != glyphs || menu_wide_glyphs != wide) return 1;
    puts("jay: date cache, locale, zone and day changes match cold drawing");
    return 0;
}

int main(void) {
    static u8 glyphs[1 + 8 + 24];
    glyphs[0] = 1U;
    for (u32 i = 1U; i < sizeof(glyphs); i++) glyphs[i] = 0xffU;
    menu_glyphs = glyphs;
    menu_wide_glyphs = 1U;
    film_root = "/nonexistent-bird-jay-note-card";
    fb = film_screen;
    storage_ready = 1;
    view = VIEW_MENU;
    menu_page = menu_node[MENU_NODE_MANAGE_SCREEN_STEP_BRIGHTNESS].parent;
    menu_row_count = 1U;
    menu_row[0] = MENU_NODE_MANAGE_SCREEN_STEP_BRIGHTNESS;
    selection = 0U;
    (void)set_setting_value(menu_row[0], 0U);
    /* 15 cells plus dots; a lead byte in the final prefix cell must not
     * survive without its matching trail. A purely Latin prefix is also
     * permitted when the encoded character lies past the visible edge. */
    if (check_note("\1" "ABCDEFGHIJKLMN" "OPQRSTUV", "\1" "ABCDEFGHIJKLMN...") ||
        check_note("\1" "ABCDEFGHIJKLM" "\2\200" "NOPQRST", "\1" "ABCDEFGHIJKLM...") ||
        check_note("ABCDEFGHIJKLMNO" "\1" "PQRSTUV", "ABCDEFGHIJKLMNO..."))
        return 1;
    puts("jay: note ellipsis ends inside the note area");
    return check_date_cache();
}
