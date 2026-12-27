/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Amber as a look (launcher/bird-look.h). Home is a grid, so there the four
 * directions are the look's; in lists the launcher moves as always. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "amber"
#define LOOK_CODE "amber/amber.h"
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page && !look_view)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page && !look_view)
#define LOOK_VIEWS 2 /* Home as a grid of tiles or as a list, on Select */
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
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS AM_DARK, AM_AMBER, AM_TEXT
#define LOOK_TOAST_WIDTH(text) am_width(&am_list_face, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) am_fitted(&am_list_face, x, (mid) - AM_LIST_LINE / 2, text, colour, 640, 0)
#define LOOK_TOAST_INTO am_back
#define LOOK_TOAST_BEGIN am_top = 0, am_bottom = AH
#define LOOK_TOAST_NAME am_name
#define LOOK_TOAST_WORDS(words, out, size) am_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0x1c1c1eU, 0xc8a80dU, 0xe0bd10U, 0x4b4e55U, 0xffffffU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
