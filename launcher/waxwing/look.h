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
#define LOOK_LEVEL_COLOURS 0x2a0818U, 0xfe8c46U, 0xfe8c46U, 0x5c1a30U, 0xfef0deU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
