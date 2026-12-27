/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Compare the real Lifelist note area with a deliberately shortened reference.
 * These original test letters are not translations or user data. */
#define main film_main
#define BIRD_LOOK "lifelist/look.h"
#include "../../../tools/look/film.c"
#undef main

static void render_note(const char *note) {
    menu_setting[SETTING_BRIGHTNESS_STEP].choice[0].note = note;
    ll_compose();
}

static int check_note(const char *long_note, const char *visible) {
    static u32 actual[LW * LH];
    static unsigned number; ++number;
    render_note(long_note);
    memcpy(actual, ll_back, sizeof(actual));
    render_note("");
    /* Use literal reference letters, without taking sentence case again. */
    volatile u8 *display = fb;
    fb = (volatile u8 *)ll_back;
    (void)ll_text(&ll_note, 384, 428, visible, LL_LEAF, 220);
    fb = display;
    if (memcmp(actual, ll_back, sizeof(actual))) {
        fprintf(stderr, "lifelist: note case %u does not match its visible ellipsis\n", number);
        return 1;
    }
    return 0;
}

/* The date owns only its own draw. The other text on the page must keep
 * the active menu glyphs, even when the date has a different alphabet. */
static int check_dates(void) {
    const u8 *glyphs = menu_glyphs;
    u32 wide = menu_wide_glyphs;
    volatile u8 *display = fb;
    char words[64];
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    fb = (volatile u8 *)ll_back;
    for (u32 choice = 0U; choice < sizeof(bird_date_locales) / sizeof(bird_date_locales[0]); choice++) {
        language = choice;
        for (u32 month = 1U; month <= 12U; month++) {
            long local = ll_days(2025, month, 28) * 86400L;
            for (int year = 0; year <= 1; year++) {
                const struct bird_date_locale *date = ll_date_text(local, words, year);
                if (date != bird_date_locales[choice] || !*words) return 1;
                if (!date) continue;
                const struct ll_font *font = year ? &ll_body : &ll_note;
                int limit = year ? 196 : 90;
                struct bird_date_glyph_context saved = bird_date_enter(date);
                int fits = date->glyphs ? (int)string_length(words) * 6 <= limit
                                        : ll_width(font, words) <= limit;
                bird_date_leave(saved);
                if (!fits) {
                    fprintf(stderr, "lifelist: date does not fit, language %u month %u year %d\n",
                            choice, month, year);
                    return 1;
                }
                ll_paper();
                ll_date_draw(date, font, 350, 20, words, LL_INK, limit, 1);
                if (menu_glyphs != glyphs || menu_wide_glyphs != wide) return 1;
            }
        }
    }
    language = 2U; /* Portuguese status uses the compact numeric pattern. */
    if (!ll_date_text(ll_days(2026, 12, 24) * 86400L, words, 0) ||
        strcmp(words, "24/12")) return 1;
    language = 0U;
    if (ll_date_text(ll_days(2025, 6, 1) * 86400L, words, 1) ||
        strcmp(words, "Jun 1, 2025")) return 1;
    language = LANGUAGE_UNKNOWN;
    if (ll_date_text(ll_days(2025, 6, 1) * 86400L, words, 1) ||
        strcmp(words, "Jun 1, 2025")) return 1;
    fb = display;
    puts("lifelist: date widths, fallback and glyph restoration verified");
    return 0;
}

/* Reference the old per-pixel clipping at the four screen edges. */
static int check_proportional_clip(void) {
    static u32 actual[LW * LH];
    static const int points[][2] = {{-12, 30}, {LW - 10, 30}, {100, -10}, {100, LH - 2},
                                  {-100, 30}, {LW + 10, 30}};
    language = 0U;
    for (u32 i = 0U; i < sizeof(points) / sizeof(points[0]); i++) {
        int x = points[i][0], y = points[i][1], pen = x;
        const char *text = "Ab!";
        ll_paper();
        (void)ll_text(&ll_note, x, y, text, LL_INK, 200);
        memcpy(actual, ll_back, sizeof(actual));
        ll_paper();
        while (*text) {
            const struct ll_glyph *g = ll_next(&ll_note, &text);
            for (int row = 0; row < g->height; row++) {
                int at = y + ll_note.middle - 1 + g->top + row;
                if (at < 0 || at >= LH) continue;
                for (int column = 0; column < g->width; column++) {
                    int px = pen + g->left + column;
                    u32 a = ll_note.bits[g->at + row * g->width + column];
                    if (!a || px < 0 || px >= LW) continue;
                    ll_back[at * LW + px] = ll_mix(ll_back[at * LW + px], LL_INK, a + (a >> 7));
                }
            }
            pen += g->advance;
        }
        if (memcmp(actual, ll_back, sizeof(actual))) return 1;
    }
    puts("lifelist: clipped proportional letters match old per-pixel reference");
    return 0;
}

int main(void) {
    static u8 glyphs[1 + 8 + 24];
    glyphs[0] = 1U;
    for (u32 i = 1U; i < sizeof(glyphs); i++) glyphs[i] = 0xffU;
    menu_glyphs = glyphs;
    menu_wide_glyphs = 0U;
    film_root = "/nonexistent-bird-lifelist-note-card";
    fb = film_screen;
    storage_ready = 1;
    view = VIEW_MENU;
    menu_page = menu_node[MENU_NODE_MANAGE_SCREEN_STEP_BRIGHTNESS].parent;
    menu_row_count = 1U;
    menu_row[0] = MENU_NODE_MANAGE_SCREEN_STEP_BRIGHTNESS;
    selection = 0U;
    (void)set_setting_value(menu_row[0], 0U);
    /* A prefix using 15 cells, a wide lead on its last cell, and a
     * completely Latin prefix before a later encoded character. */
    if (check_note("\1" "ABCDEFGHIJKLMN" "OPQRSTUV", "\1" "ABCDEFGHIJKLMN...") ||
        check_note("ABCDEFGHIJKLMNO" "\1" "PQRSTUV", "ABCDEFGHIJKLMNO..."))
        return 1;
    menu_wide_glyphs = 1U;
    if (check_note("\1" "ABCDEFGHIJ" "\2\200" "KLMNOPQRST", "\1" "ABCDEFGHIJ..."))
        return 1;
    puts("lifelist: visible ellipsis ends inside the note area");
    return check_dates() || check_proportional_clip();
}
