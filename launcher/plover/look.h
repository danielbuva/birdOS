/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Plover as a look (launcher/bird-look.h): the buttons keep the menu's own meaning. */
#define LOOK_NAME "plover"
#define LOOK_CODE "plover/plover.h"
#define LOOK_PICTURES 2 /* it reads its covers itself, when nothing is pressed */
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* the games stand on the world */
#define LOOK_PANEL 1
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
#define LOOK_LEVEL_Y 388 /* the title is at the top */
