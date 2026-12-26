/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Amber as a look (launcher/bird-look.h). Home is a grid, so there the four
 * directions are the look's; in lists the launcher moves as always. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "amber"
#define LOOK_CODE "amber/amber.h"
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
/* For the film's counts: "full" is Home drawn whole, "wave" one frame of the
 * turning disk, with what lies over it already kept. */
#define LOOK_FILM_COST(motion) \
    do { \
        if (motion) { \
            while (am_unkept) \
                am_keep(); \
            am_phase++; \
            am_spin(); \
        } else { \
            am_compose(0, AH); \
        } \
    } while (0)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
