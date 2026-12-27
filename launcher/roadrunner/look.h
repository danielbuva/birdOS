/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roadrunner as a look (launcher/bird-look.h): the buttons keep the menu's own
 * meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "roadrunner"
#define LOOK_CODE "roadrunner/roadrunner.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) rr_compose((wave) ? 1U : 0U)

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0x0d0320U, 0xf33399U, 0xff7e85U, 0x2c084bU, 0xfeb676U
