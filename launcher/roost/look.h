/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roost as a look (launcher/bird-look.h). */
#define LOOK_NAME "roost"
#define LOOK_CODE "roost/roost.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? roost_tick() : (void)look_frame())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
