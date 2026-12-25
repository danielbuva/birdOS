/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Albatross as a look (launcher/bird-look.h): the chosen row opens into a wide
 * banner and the list folds round it like an accordion
 * (apps/albatross/README.md). */
#define LOOK_NAME "albatross"
#define LOOK_CODE "albatross/albatross.h"
#define LOOK_PICTURES 2
#define LOOK_FILM_COST(wave) ((void)(wave), al_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
