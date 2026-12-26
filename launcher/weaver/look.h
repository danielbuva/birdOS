/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Weaver as a look (launcher/bird-look.h). On Home the d-pad goes from part to
 * part of the drawing; on a sheet it keeps the menu's own meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "weaver"
#define LOOK_CODE "weaver/weaver.h"
#define LOOK_HOME_CAP 10U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? (wv_at.way = 1, wv_at.cx = 96, wv_at.cy = 76, wv_open(128)) : wv_compose(wv_back[0]))

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0x153964U, 0xcddef2U, 0xfebe4bU, 0x426691U, 0xcddef2U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
