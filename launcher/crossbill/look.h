/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Crossbill as a look (launcher/bird-look.h). On Home the d-pad goes from word
 * to word of the grid; inside one it keeps the menu's own meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "crossbill"
#define LOOK_CODE "crossbill/crossbill.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? cw_frame(128) : cw_compose(cw_page))

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0xfffffbU, 0x1b1915U, 0x0d984eU, 0xd8d2c2U, 0x1b1915U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
