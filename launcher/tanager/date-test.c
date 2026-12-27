/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The actual clock widget, with the independent date table and a menu glyph
 * context that must survive the draw. The hosted clock covers month changes
 * without touching a device or real user data. */
#define BIRD_LOOK "tanager/look.h"
#define main film_main
#include "../../tools/look/film.c"
#undef main
#include "../bird-date.h"

static u32 picture[TN_W * TN_H];
static u8 menu_letters[192];

static int date_format(const struct bird_date_locale *locale, struct tn_date date,
                       char text[64], u32 *length)
{
    u32 flags = BIRD_DATE_WEEKDAY | BIRD_DATE_FULL_WEEKDAY;
    for (;;) {
        *length = bird_date_local(locale, text, date.year, date.month, date.day,
                                  date.weekday, flags);
        int width = locale->glyphs ? (int)*length * 12 : tn_width(&tn_small, text);
        if (width <= 196) return 2;
        if (flags & BIRD_DATE_FULL_WEEKDAY) flags &= ~BIRD_DATE_FULL_WEEKDAY;
        else if (!(flags & BIRD_DATE_NUMERIC)) flags |= BIRD_DATE_NUMERIC;
        else return locale->glyphs && *length * 6U <= 196U ? 1 : 0;
    }
}

static void prepare(void)
{
    memset(tn_back, 0, sizeof(tn_back));
    fb = film_screen;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    tn_clip = (struct tn_rect){0, 0, TN_W, TN_H};
    menu_glyphs = menu_letters;
    menu_wide_glyphs = 3U;
}

int main(void)
{
    /* Every possible weekday/month/day combination is bounded in the field.
     * The independent table selects text, not the surrounding menu's glyphs. */
    for (u32 l = 1U; l < sizeof(bird_date_locales) / sizeof(bird_date_locales[0]); l++) {
        language = l;
        const struct bird_date_locale *locale = bird_date_locales[l];
        struct bird_date_glyph_context saved = bird_date_enter(locale);
        for (u32 month = 1U; month <= 12U; month++)
            for (u32 day = 1U; day <= 31U; day++)
                for (u32 week = 0U; week < 7U; week++) {
                    char text[64];
                    u32 length;
                    if (!date_format(locale, (struct tn_date){.year=2027U,.month=month,.day=day,.weekday=week}, text, &length)) {
                        fprintf(stderr, "Date exceeds the clock field\n");
                        return 1;
                    }
                }
        bird_date_leave(saved);
    }
    /* Actual clock widget, twelve dates for each language. Independently
     * render the expected complete value in the existing clock field. */
    for (u32 sample = 0U; sample < 12U; sample++) {
        film_ms = (u64)sample * 31U * 86400000ULL + 1000U;
        struct tn_date now = tn_now();
        for (u32 l = 1U; l < sizeof(bird_date_locales) / sizeof(bird_date_locales[0]); l++) {
            const struct bird_date_locale *locale = bird_date_locales[l];
            char text[64];
            u32 length;
            language = l;
            prepare();
            tn_widgets();
            if (menu_glyphs != menu_letters || menu_wide_glyphs != 3U || fb != film_screen) {
                fprintf(stderr, "Date glyph context was not restored\n");
                return 1;
            }
            memcpy(picture, tn_back, sizeof(picture));
            prepare();
            tn_round((struct tn_rect){16, 58, 208, 122}, 24, TN_INK, 150U);
            struct bird_date_glyph_context saved = bird_date_enter(locale);
            int scale = date_format(locale, now, text, &length);
            if (!scale) return 1;
            if (locale->glyphs) {
                fb = (volatile u8 *)tn_back;
                draw_text(120 - (int)(length * 3U) * scale, 156 - 7 * scale / 2,
                          text, scale, TN_SUN);
                fb = film_screen;
            } else tn_middle(&tn_small, 120, 156, text, TN_SUN, 256U, 196);
            bird_date_leave(saved);
            for (u32 y = 137U; y < 176U; y++)
                if (memcmp(picture + y * TN_W, tn_back + y * TN_W, 224U * sizeof(u32))) {
                    fprintf(stderr, "Clock date differs in language %u, sample %u\n", l, sample);
                    return 1;
                }
        }
        language = 0U;
        prepare();
        tn_widgets();
        memcpy(picture, tn_back, sizeof(picture));
        language = LANGUAGE_UNKNOWN;
        prepare();
        tn_widgets();
        for (u32 y = 137U; y < 176U; y++)
            if (memcmp(picture + y * TN_W, tn_back + y * TN_W, 224U * sizeof(u32))) {
                fprintf(stderr, "Unknown language changed the English clock\n");
                return 1;
            }
    }
    return 0;
}
