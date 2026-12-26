/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Nightingale as a look (launcher/bird-look.h). Every button keeps the plain
 * menu's meaning, so it asks for no button of its own. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "nightingale"
#define LOOK_CODE "nightingale/nightingale.h"
#define LOOK_PICTURES 1
/* For FILM_COST: a whole screen, or one frame of a drawing constellation. */
#define LOOK_FILM_COST(wave) ((wave) ? ng_compose(NG_FIGURE) : ng_compose(NG_ALL))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x120f2aU, NG_GOLD, 0xf2ead0U
#define LOOK_TOAST_WIDTH(text) ng_width(&ng_small_font, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) ng_text(&ng_small_font, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO ng_back
#define LOOK_TOAST_BEGIN ng_x0 = 0, ng_x1 = NG_W, ng_y0 = 0, ng_y1 = NG_H
#define LOOK_TOAST_NAME ng_name
#define LOOK_TOAST_WORDS(words, out, size) ng_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0x1a1438U, 0xccc0a6U, 0xfff2ccU, 0x443862U, 0xffffffU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
