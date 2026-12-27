/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roller as a look (launcher/bird-look.h). On Home the d-pad sends the ball
 * from bumper to bumper; inside a root it keeps the menu's own meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "roller"
#define LOOK_CODE "roller/roller.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) rl_compose((wave) ? 128 : 256)

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0x0d0e21U, 0xc1e2c9U, 0xf29a1fU, 0x333a51U, 0xc1e2c9U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
