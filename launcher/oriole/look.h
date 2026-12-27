/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Oriole as a look (launcher/bird-look.h): the buttons keep the menu's own meaning. */
#define LOOK_NAME "oriole"
#define LOOK_CODE "oriole/oriole.h"
#define LOOK_PICTURES 2 /* it reads the cover itself, when nothing is pressed */
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* the drawer opens on the games */
#define LOOK_PANEL 1
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
