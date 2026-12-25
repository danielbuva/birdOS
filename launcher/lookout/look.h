/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lookout as a look (launcher/bird-look.h). */
#define LOOK_NAME "lookout"
#define LOOK_CODE "lookout/lookout.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((void)(wave), lk_compose())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
