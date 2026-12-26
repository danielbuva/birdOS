/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Hummingbird as a look (launcher/bird-look.h). At the top the d-pad walks the
 * charm bracelet; inside a root the buttons are the menu's own. */
#define LOOK_NAME "hummingbird"
#define LOOK_CODE "hummingbird/hummingbird.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) hb_compose((wave) ? hb_swung : hb_full)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0xfbeaf7U, 0xc9a0e0U, HB_INK
#define LOOK_TOAST_WIDTH(text) hb_width(&hb_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) hb_text(&hb_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO hb_back
#define LOOK_TOAST_BEGIN hb_clip = (struct hb_box){0, 0, HW, HH}
#define LOOK_TOAST_NAME hb_title
#define LOOK_TOAST_WORDS toast_sentence
#define LOOK_LEVEL_COLOURS 0xfbeef8U, 0xd42c78U, 0xd42c78U, 0xdccff4U, 0x6b2a5cU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
