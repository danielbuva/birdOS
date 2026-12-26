/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Waxwing as a look (launcher/bird-look.h): the buttons keep the menu's own
 * meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "waxwing"
#define LOOK_CODE "waxwing/waxwing.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) wx_compose((wave) ? 128 : 0)

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
