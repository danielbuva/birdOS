/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Jay as a look (launcher/bird-look.h). On the front page the d-pad goes from
 * story to story; on the pages inside it keeps the menu's own meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "jay"
#define LOOK_CODE "jay/jay.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 2
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* the front page is your games */
#define LOOK_FILM_COST(wave) ((wave) ? (jy_at.way = 1, jy_fold(96)) : jy_compose(jy_back[0]))

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_PAGE 0xf1ead8U, 0x1b1a17U, 0x6e675aU, 0xb3261eU, 0xffffffU /* a game's page (bird-details.h) */
#define LOOK_LEVEL_COLOURS 0xeee7d7U, 0x37312aU, 0xb32f20U, 0xc1baaaU, 0x211d17U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
