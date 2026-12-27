/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Cardinal as a look (launcher/bird-look.h): the buttons keep the menu's own
 * meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "cardinal"
#define LOOK_CODE "cardinal/cardinal.h"
#define LOOK_PICTURES 1
#define LOOK_THEMES 3
#define LOOK_THEME_NAMES "NIGHT", "SNOW", "CABIN"
#define LOOK_VIEWS 2 /* the flight of cards or names with one card, on Select */
#define LOOK_FILM_COST(wave) cd_compose((wave) ? 128 : 0, 256)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0xfdf7eeU, 0x0d984eU, 0x0d984eU, 0xcdd9c8U, 0x0e2b1cU
