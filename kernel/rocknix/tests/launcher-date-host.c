/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The real language reader, independent date table and scoped glyph context. */
#define main film_main
#define FILM_PLAIN 1
#include "../../../tools/look/film.c"
#undef main
#include "../../../launcher/bird-date.h"

static int fallback(void) {
    char date[64] = "unchanged";
    return !bird_date_local(bird_date_selected(), date, 2026U, 12U, 24U, 4U, BIRD_DATE_YEAR) &&
           !strcmp(date, "unchanged");
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    film_root = argv[1];
    fb = film_screen;
    if (!fallback() || use_language(0U) != 1 || !fallback()) return 3;
    u32 choice = (u32)strtoul(argv[2], 0, 10);
    if (!use_language(choice)) return 4;
    const struct bird_date_locale *locale = bird_date_selected();
    if (!locale || language != choice) return 5;
    const u8 *menu_before = menu_glyphs;
    u32 wide_before = menu_wide_glyphs;
    const char *row = menu_node[MENU_NODE_MANAGE].label;
    static const unsigned options[] = {
        BIRD_DATE_YEAR | BIRD_DATE_FULL_MONTH, 0U, BIRD_DATE_WEEKDAY,
        BIRD_DATE_WEEKDAY | BIRD_DATE_NUMERIC,
    };
    for (unsigned i = 0; i < sizeof(options) / sizeof(options[0]); i++) {
        char date[64];
        u32 n = bird_date_local(locale, date, 2026U, 12U, 24U, 4U, options[i]);
        if (!n || n >= sizeof(date) || date[n]) return 6;
        for (u32 j = 0; j < n; j++) printf("%02x", (u8)date[j]);
        putchar('\n');
        struct bird_date_glyph_context restore = bird_date_enter(locale);
        if (menu_glyphs != locale->glyphs || menu_wide_glyphs != locale->wide) return 7;
        draw_text(40, 40, date, 1, 1U);
        bird_date_leave(restore);
        if (menu_glyphs != menu_before || menu_wide_glyphs != wide_before ||
            menu_node[MENU_NODE_MANAGE].label != row) return 8;
    }
    for (u32 month = 1U; month <= 12U; month++)
        for (u32 day = 1U; day <= 31U; day++)
            for (u32 weekday = 0U; weekday <= 6U; weekday++)
                for (u32 flags = 0U; flags < 32U; flags++) {
                    char date[66];
                    memset(date, 0x7f, sizeof(date));
                    u32 n = bird_date_local(locale, date + 1, ~0U, month, day, weekday, flags);
                    if (!n || n >= 64U || date[n + 1U] ||
                        date[0] != 0x7f || date[65] != 0x7f) return 9;
                }
    if (!use_language(0U) || !fallback() || menu_glyphs || menu_wide_glyphs) return 10;
    language = LANGUAGE_UNKNOWN;
    if (!fallback()) return 11;
    language = 777U;
    if (!fallback()) return 12;
    return 0;
}
