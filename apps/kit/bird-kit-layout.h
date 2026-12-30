/* Drawing helpers for apps on the narrower panel. */
#ifndef BIRD_KIT_LAYOUT_H
#define BIRD_KIT_LAYOUT_H
#include "bird-kit.h"

#if defined(BIRD_CONTRACT_HEADER) && BIRD_DEVICE_FB_WIDTH < 720U
#define KIT_NARROW 1
/* True if a too-wide hint fits two complete groups, 24px apart. */
bool kit_hint_two_lines(int left, int width, int y, uint32_t color, uint32_t behind, const char *text);

/* App-owned panels may reserve a larger row gap. */
bool kit_hint_two_lines_gap(int left, int width, int y, int gap, uint32_t color, uint32_t behind, const char *text);

/* Height of the same wrapped text, without drawing. */
int kit_text_height(int w, int scale, const char *text);

void kit_status_margin(const char *text, int margin); /* app-owned wider status */
#else
#define KIT_NARROW 0
#endif
#endif
