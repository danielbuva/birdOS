/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Siskin as a look (launcher/bird-look.h): the buttons keep the menu's own meaning. */
#define LOOK_NAME "siskin"
#define LOOK_CODE "siskin/siskin.h"
#define LOOK_PICTURES 1
#define LOOK_PANEL 1
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* a shelf of the games */
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
