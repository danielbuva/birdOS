/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Violetear, a look (launcher/bird-look.h): tiles that divide anew. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "violetear"
#define LOOK_CODE "violetear/violetear.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((void)(wave), vt_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
