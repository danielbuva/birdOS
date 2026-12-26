/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Tumbler as a look (launcher/bird-look.h). On Home the d-pad turns the wheel;
 * inside a root it keeps the menu's own meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "tumbler"
#define LOOK_CODE "tumbler/tumbler.h"
#define LOOK_HOME_CAP 10U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? tm_draw(tm_back[0], 8.0f) : tm_draw(tm_back[0], 0.0f))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0x16112eU, 0x6c3a72U, 0xf5c76aU, 0x442c6bU, 0xf4ecf6U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
