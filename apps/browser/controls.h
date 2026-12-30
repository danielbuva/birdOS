/* Browser controls display only; browser and host fixture share the drawing. */
#ifndef BIRD_BROWSER_CONTROLS_H
#define BIRD_BROWSER_CONTROLS_H
#include "../kit/bird-kit.h"

#if defined(BIRD_CONTRACT_HEADER) && BIRD_DEVICE_FB_WIDTH < 720U
#define CONTROL_X 24
#define CAPTION_X 260
#else
#define CONTROL_X 50
#define CAPTION_X 230
#endif

#define BROWSER_CONTROLS { { "D-PAD", "Jump to the next link or field" }, { "LEFT STICK", "Move the pointer" }, \
        { "RIGHT STICK", "Scroll" }, { "A", "Select what's highlighted" }, { "B", "Back, or stop loading" }, \
        { "X", "Type an address or search" }, { "Y", "Your bookmarks" }, { "L1  R1", "Zoom out or in" }, \
        { "L2  R2", "Page up or down" }, { "START", "Menu" } }

static void show_buttons(void)
{
    static const char *const lines[][2] = BROWSER_CONTROLS;
    kit_page("CONTROLS");
    for (int i = 0; i < 10; i++) {
        kit_text(CONTROL_X, 84 + i * 32, 2, KIT_ACTIVE, lines[i][0]);
        kit_text(CAPTION_X, 84 + i * 32, 2, KIT_TEXT, lines[i][1]);
    }
    kit_help("B BACK");
    for (;;) {
        struct kit_event e = kit_wait_press(-1);
        if (e.type == KIT_PRESS && (e.code == KIT_B || e.code == KIT_A || e.code == KIT_SELECT))
            return;
    }
}

#endif
