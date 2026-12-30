/* Native Scraper progress/status drawing only. */
#ifndef BIRD_SCRAPER_STATUS_H
#define BIRD_SCRAPER_STATUS_H
#include "../kit/bird-kit.h"
#include <stdarg.h>
#include <stdio.h>

static void line(int y, int scale, uint32_t color, const char *format, ...)
{
    char text[160];
    va_list a;
    va_start(a, format);
    vsnprintf(text, sizeof(text), format, a);
    va_end(a);
    if (KIT_W < 720) {
        if (y == 398) {
            /* Full two-line band; clear a previous second line on change. */
            kit_fill(12, 387, KIT_W - 24, 48, KIT_BACK);
            kit_text_wrap_spacing(12, 389, KIT_W - 24, 2, 24, color, text);
            return;
        }
        if (y == 364) {
            kit_fill(12, 350, KIT_W - 24, 37, KIT_BACK);
            kit_text_cut(12, 353, KIT_W - 24, scale, color, text);
            return;
        }
    }
    kit_fill(50, y, KIT_W - 100, 9 * scale, KIT_BACK);
    kit_text_cut(50, y, KIT_W - 100, scale, color, text);
}

#endif
