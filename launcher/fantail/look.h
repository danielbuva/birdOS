/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Fantail as a look (launcher/bird-look.h): the buttons keep the menu's own
 * meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "fantail"
#define LOOK_CODE "fantail/fantail.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ft_compose((wave) ? 128 : 0, 256)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0xfdfcf5U, 0x0d984eU, 0x0d984eU, 0xc6e4cfU, 0x1d2a20U
