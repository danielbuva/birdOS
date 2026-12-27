/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Included only by looks that draw Gregorian dates. The language is already
 * validated by the launcher; English and an unknown choice keep the old look
 * presentation. This table is independent of the card's menu glyph context. */
#ifndef BIRD_DATE_H
#define BIRD_DATE_H
#include "date-text.generated.h"

enum {
    BIRD_DATE_YEAR = 1U,
    BIRD_DATE_WEEKDAY = 2U,
    BIRD_DATE_FULL_MONTH = 4U,
    BIRD_DATE_FULL_WEEKDAY = 8U,
    BIRD_DATE_NUMERIC = 16U,
};

enum bird_date_layout {
    BIRD_DATE_ENGLISH, BIRD_DATE_SPANISH, BIRD_DATE_PORTUGUESE,
    BIRD_DATE_DAY_FIRST, BIRD_DATE_GERMAN, BIRD_DATE_RUSSIAN,
    BIRD_DATE_CHINESE, BIRD_DATE_JAPANESE, BIRD_DATE_KOREAN,
};

static inline const struct bird_date_locale *bird_date_selected(void) {
    return language < sizeof(bird_date_locales) / sizeof(bird_date_locales[0])
           ? bird_date_locales[language] : 0;
}

struct bird_date_glyph_context { const u8 *glyphs; u32 wide; };

/* Scope the independent encoding to a synchronous date draw, and restore the
 * actual menu's context before drawing any other text. */
static inline struct bird_date_glyph_context bird_date_enter(const struct bird_date_locale *date) {
    struct bird_date_glyph_context saved = {menu_glyphs, menu_wide_glyphs};
    menu_glyphs = date->glyphs;
    menu_wide_glyphs = date->wide;
    return saved;
}

static inline void bird_date_leave(struct bird_date_glyph_context saved) {
    menu_glyphs = saved.glyphs;
    menu_wide_glyphs = saved.wide;
}

static inline const char *bird_date_weekday(const struct bird_date_locale *date, u32 weekday, int full) {
    return date->word[(full ? 9U : 2U) + weekday];
}

static inline const char *bird_date_month(const struct bird_date_locale *date, u32 month, int full) {
    return date->word[(full ? 28U : 16U) + month - 1U];
}

/* A caller supplies 64 bytes; generated date words are bounded at build
 * time. A return of zero preserves the caller's original English path. */
static __attribute__((noinline, minsize, unused)) u32 bird_date_local(
    const struct bird_date_locale *date, char *out, u32 year, u32 month, u32 day, u32 weekday, u32 flags) {
    u32 layout = date ? date->layout : 0U, n = 0U;
    int east = layout >= BIRD_DATE_CHINESE;
    int numeric = (flags & BIRD_DATE_NUMERIC) != 0U;
    const char *week = date && (flags & BIRD_DATE_WEEKDAY) ?
                       bird_date_weekday(date, weekday % 7U, (flags & BIRD_DATE_FULL_WEEKDAY) != 0U) : 0;
    if (!layout || !month || month > 12U || !day || day > 31U) return 0U;
    if (week && !east) n = append_text(out, n, week), out[n++] = ' ';
    if (east) {
        if (flags & BIRD_DATE_YEAR) {
            n = append_number(out, n, year);
            if (numeric) n = append_text(out, n, layout == BIRD_DATE_KOREAN ? ". " : "/");
            else {
                n = append_text(out, n, date->word[0]);
                if (layout == BIRD_DATE_KOREAN) out[n++] = ' ';
            }
        }
        if (numeric) {
            n = append_number(out, n, month);
            n = append_text(out, n, layout == BIRD_DATE_KOREAN ? ". " : "/");
            n = append_number(out, n, day);
            if (layout == BIRD_DATE_KOREAN) out[n++] = '.';
        } else {
            n = append_text(out, n, bird_date_month(date, month, 0));
            if (layout == BIRD_DATE_KOREAN) out[n++] = ' ';
            n = append_number(out, n, day);
            n = append_text(out, n, date->word[1]);
        }
        if (week) {
            if (layout == BIRD_DATE_KOREAN) out[n++] = ' ';
            if (layout != BIRD_DATE_CHINESE) out[n++] = '(';
            n = append_text(out, n, week);
            if (layout != BIRD_DATE_CHINESE) out[n++] = ')';
        }
    } else {
        int full = (flags & BIRD_DATE_FULL_MONTH) != 0U;
        int de = layout == BIRD_DATE_PORTUGUESE || (layout == BIRD_DATE_SPANISH && full);
        int dot = layout == BIRD_DATE_GERMAN || layout == BIRD_DATE_RUSSIAN;
        n = append_number(out, n, day);
        if (numeric) {
            out[n++] = dot ? '.' : '/';
            n = append_number(out, n, month);
            if (flags & BIRD_DATE_YEAR) {
                out[n++] = dot ? '.' : '/';
                n = append_number(out, n, year);
            } else if (layout == BIRD_DATE_GERMAN) out[n++] = '.';
        } else {
            if (layout == BIRD_DATE_GERMAN) out[n++] = '.';
            n = append_text(out, n, de ? " DE " : " ");
            n = append_text(out, n, bird_date_month(date, month, full));
            if (flags & BIRD_DATE_YEAR) {
                n = append_text(out, n, de ? " DE " : " ");
                n = append_number(out, n, year);
                if (layout == BIRD_DATE_RUSSIAN)
                    out[n++] = ' ', n = append_text(out, n, date->word[0]);
            }
        }
    }
    out[n] = 0;
    return n;
}

#endif
