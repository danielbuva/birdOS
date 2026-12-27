/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Avocet as a look (launcher/bird-look.h): the buttons keep the menu's own meaning. */
#define LOOK_NAME "avocet"
#define LOOK_CODE "avocet/avocet.h"
#define LOOK_PICTURES 1
#define LOOK_PANEL 1
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
#define LOOK_MOVES 1
#define LOOK_LEVEL_Y 388 /* the title is at the top */
