/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Goldcrest as a look (launcher/bird-look.h). On Home the d-pad goes from box
 * to box; inside one it keeps the menu's own meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "goldcrest"
#define LOOK_CODE "goldcrest/goldcrest.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? gc_zoom(128) : gc_compose(gc_back[0]))

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0xfdfcf5U, 0x0d984eU, 0x0d984eU, 0xd9e4cfU, 0x1f3a2aU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
