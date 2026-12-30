/* Terminal help panel; shared by the app and its display-only host check. */
#ifndef BIRD_TERMINAL_HELP_H
#define BIRD_TERMINAL_HELP_H
#include "../kit/bird-kit-layout.h"
#include <stdio.h>

#if KIT_NARROW || KIT_TALL
#define HELP_H 54
#else
#define HELP_H 24
#endif

static void draw_help(void)
{
    int y = typing ? KEYS_Y - HELP_H : KIT_H - HELP_H;
    char text[96];
    if (back)
        snprintf(text, sizeof(text), kit_word("%d LINES BACK   R2 DOWN   L2 UP   B GO TO END"), back);
    else if (control)
        snprintf(text, sizeof(text), "%s", kit_word("CTRL: PRESS ANOTHER KEY   L1 CANCEL"));
    else if (typing)
        snprintf(text, sizeof(text), "%s", kit_word("A TYPE  B DELETE  START ENTER  X LIST  Y SHIFT  SELECT HIDE"));
    else
        snprintf(text, sizeof(text), "%s", kit_word("A ENTER  B ESC  Y CTRL+C  X LIST  SELECT KEYS  MENU EXIT"));
    kit_fill(0, y, KIT_W, HELP_H, KIT_PANEL);
#if KIT_NARROW || KIT_TALL
    uint32_t color = back || control ? KIT_ACTIVE : KIT_QUIET;
    if (kit_hint_two_lines_gap(0, KIT_W, y + 5, 27, color, KIT_PANEL, text))
        return;
    kit_hint_center(0, KIT_W, y + (HELP_H - 24) / 2 + 5, color, KIT_PANEL, text);
#else
    kit_hint_center(0, KIT_W, y + 5, back || control ? KIT_ACTIVE : KIT_QUIET, KIT_PANEL, text);
#endif
}

#endif
