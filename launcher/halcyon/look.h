/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Halcyon as a look (launcher/bird-look.h). Every button keeps the plain menu's
 * meaning, so it asks for no button of its own. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "halcyon"
#define LOOK_CODE "halcyon/halcyon.h"
#define LOOK_PICTURES 1
/* For FILM_COST: a whole screen, or the island alone. */
#define LOOK_FILM_COST(wave) ((wave) ? (void)0 : (void)(hy_shown = 0), hy_compose())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS HY_PAPER, HY_RIM, HY_INK
#define LOOK_TOAST_WIDTH(text) hy_width(&hy_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) hy_text(&hy_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO hy_back
#define LOOK_TOAST_BEGIN hy_x0 = 0, hy_x1 = HY_W, hy_y0 = 0, hy_y1 = HY_H
#define LOOK_TOAST_NAME hy_name
#define LOOK_TOAST_WORDS(words, out, size) hy_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0x08131eU, 0x27c1d4U, 0x27c1d4U, 0x113245U, 0xecf4f9U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
