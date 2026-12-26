/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Dipper as a look (launcher/bird-look.h). The d-pad is the look's at the top,
 * where it walks round the screen's border, and the menu's own inside a root. */
#define LOOK_NAME "dipper"
#define LOOK_CODE "dipper/dipper.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_STICK 1
#define LOOK_FILM_COST(wave) dp_compose((wave) ? dp_move : dp_full)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS DP_WATER, DP_RIM, DP_CREAM
#define LOOK_TOAST_WIDTH(text) dp_width(&dp_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) dp_text(&dp_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO dp_back
#define LOOK_TOAST_BEGIN dp_clip = (struct dp_box){0, 0, DW, DH}
#define LOOK_TOAST_NAME dp_title
#define LOOK_TOAST_WORDS toast_sentence
#define LOOK_TOAST_MID 382
#define LOOK_TOAST_HIGH 28
#define LOOK_LEVEL_COLOURS 0x182534U, 0x425f6fU, 0xff7a86U, 0x2d4758U, 0xecf0f4U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
