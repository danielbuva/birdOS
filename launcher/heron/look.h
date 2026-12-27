/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Heron as a look (launcher/bird-look.h): the buttons keep the menu's own meaning. */
#define LOOK_NAME "heron"
#define LOOK_CODE "heron/heron.h"
#define LOOK_PICTURES 2 /* it reads its covers itself, when nothing is pressed */
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* the wall hangs the games */
#define LOOK_PANEL 1
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
