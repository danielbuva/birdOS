/* SPDX-License-Identifier: GPL-2.0-or-later */
/* bladebird as a look (launcher/bird-look.h). */
#define LOOK_NAME "bladebird"
#define LOOK_CODE "bladebird/bladebird.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
/* "full" draws pages and tabs anew, "wave" only the words over the kept copy. */
#define LOOK_FILM_COST(wave) ((wave) ? (void)0 : (void)(blade_kept_for = 0U), blade_compose())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
