/* SPDX-License-Identifier: MIT
 * Copyright (c) 2026 birdOS
 *
 * Shared by the standalone button adapter and the artwork generator.
 * The portable sheet is eight bytes followed by three bytes per white
 * horizontal run (x, y, length). Each dot draws a 2 x 2 square. */
#define HELP_RUNS 8192
#define HELP_W 252
#define HELP_H 222
#define HELP_HEADER 8

static const char *const help_lines[] = {
    "SUNVOX BUTTONS",
    "",
#ifdef BIRD_PAD_SWITCH
    "M + X         ARROWS / POINTER",
#else
    "LEFT STICK    POINTER",
#endif
    "L1 HELD       SLOW POINTER",
    "A             CLICK, HOLD TO DRAG",
    "R1            RIGHT CLICK",
    "Y HELD        SHIFT",
#ifdef BIRD_PAD_SWITCH
    "L1 + UP/DOWN  SCROLL IN ARROW MODE",
#else
    "D-PAD         ARROW KEYS",
    "RIGHT STICK   SCROLL",
#endif
    "START         PLAY / STOP",
    "B             ESCAPE",
    "X             DELETE",
    "L2            UNDO",
    "R2            EDIT ON / OFF",
    "SELECT        SHOW THIS AGAIN",
    "",
    "PRESS ANY BUTTON",
};
