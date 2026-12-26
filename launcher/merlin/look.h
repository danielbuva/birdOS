/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Merlin as a look (launcher/bird-look.h): the buttons keep the menu's own meaning. */
#define LOOK_NAME "merlin"
#define LOOK_CODE "merlin/merlin.h"
#define LOOK_PICTURES 1
#define LOOK_PANEL 1
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
#define LOOK_MOVES 1
#define LOOK_LEVEL 1 /* volume and brightness turn the knob */
