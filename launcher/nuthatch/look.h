/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Nuthatch as a look (launcher/bird-look.h). On Home the d-pad goes from
 * compartment to compartment; on the shelves it keeps the menu's own meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "nuthatch"
#define LOOK_CODE "nuthatch/nuthatch.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* stocked with games */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? (nh_at.way = 1, nh_at.from = nh_cell(0), nh_at.to = nh_crumb(0), nh_drop(128)) : nh_compose(nh_page))

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0x213042U, 0xc7d2ddU, 0xfdd56bU, 0x395877U, 0xffffffU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
