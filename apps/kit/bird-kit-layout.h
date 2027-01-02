/* Drawing helpers for apps on the narrower panel. */
#ifndef BIRD_KIT_LAYOUT_H
#define BIRD_KIT_LAYOUT_H
#include "bird-kit.h"

#if KIT_NARROW || KIT_TALL
/* True if a too-wide hint fits two complete groups, 24px apart. */
bool kit_hint_two_lines(int left, int width, int y, uint32_t color, uint32_t behind, const char *text);

/* App-owned panels may reserve a larger row gap. */
bool kit_hint_two_lines_gap(int left, int width, int y, int gap, uint32_t color, uint32_t behind, const char *text);

#endif

#if KIT_NARROW || KIT_TALL
/* Height of the same wrapped text, without drawing. */
int kit_text_height(int w, int scale, const char *text);
#endif

#if KIT_NARROW
/* Choose the same fitting scale as measuring then wrapping; use the accepted
 * line breaks for drawing. Height is the vertical room on this panel. */
void kit_text_wrap_fit(int x, int y, int w, int scale, int height, uint32_t color, const char *text);
void kit_status_margin(const char *text, int margin); /* app-owned wider status */
#endif
#endif
