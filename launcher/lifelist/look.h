/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lifelist, a bird book, as a look (launcher/bird-look.h). */
#define LOOK_NAME "lifelist"
#define LOOK_CODE "lifelist/lifelist.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(turn) ll_film_cost(turn)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
