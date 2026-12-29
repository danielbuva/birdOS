/* SPDX-License-Identifier: GPL-2.0-or-later */
/* birdcube as a look (launcher/bird-look.h). The d-pad is the look's at the
 * top, where it turns the cube, and the menu's own inside a root. */
#define LOOK_NAME "birdcube"
#define LOOK_CODE "birdcube/birdcube.h"
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 2
#define LOOK_HAS_CLOCK 1
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) cube_compose((wave) ? CUBE_TOP : 0, (wave) ? CUBE_END : CH)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x1b1240U, 0x9d8cffU, 0xf2efffU
#define LOOK_TOAST_WIDTH(text) cube_width(&cube_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) cube_text(&cube_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO cube_back
#define LOOK_TOAST_NAME cube_title
#define LOOK_TOAST_WORDS toast_sentence
#define LOOK_LEVEL_COLOURS 0x000000U, 0x5b60acU, 0xff6b78U, 0x101342U, 0xe8e8f0U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
