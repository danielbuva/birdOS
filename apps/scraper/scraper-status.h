/* Native Scraper progress/status drawing only. */
#ifndef BIRD_SCRAPER_STATUS_H
#define BIRD_SCRAPER_STATUS_H
#include "../kit/bird-kit.h"
#include <stdarg.h>
#include <stdio.h>

/* Complete fixed messages fit the old 160-byte buffer without formatting.
 * Keep the shared paint inline for the ordinary formatted redraw path. */
static inline __attribute__((always_inline)) void line_text(int y, int scale, uint32_t color, const char *text)
{
#if KIT_NARROW
    if (y == 398) {
        /* Full two-line band; clear a previous second line on change. */
        kit_fill(12, 377, KIT_W - 24, 48, KIT_BACK);
        kit_text_wrap_spacing(12, 379, KIT_W - 24, 2, 24, color, text);
        return;
    }
    if (y == 364) {
        kit_fill(12, 340, KIT_W - 24, 37, KIT_BACK);
        kit_text_cut(12, 343, KIT_W - 24, scale, color, text);
        return;
    }
#endif
    kit_fill(50, y, KIT_W - 100, 9 * scale, KIT_BACK);
    kit_text_cut(50, y, KIT_W - 100, scale, color, text);
}

static void line(int y, int scale, uint32_t color, const char *format, ...)
{
    char text[160];
    va_list a;
    va_start(a, format);
    vsnprintf(text, sizeof(text), format, a);
    va_end(a);
    line_text(y, scale, color, text);
}

static void scraper_progress(int done, int all)
{
    if (KIT_W >= 720) {
        kit_progress(338, done, all);
        return;
    }
    /* Keep the two-line status clear even when the kit redraws its footer. */
    int room = KIT_W - 100;
    int width = all > 0 ? (int)((int64_t)room * (done < 0 ? 0 : done > all ? all : done) / all) : 0;
    kit_fill(50,330,width,10,KIT_ACTIVE);
    kit_fill(50+width,330,room-width,10,KIT_PANEL);
}
#endif
