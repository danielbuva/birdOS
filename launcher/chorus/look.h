/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Dawn Chorus as a look (launcher/bird-look.h). */
#define LOOK_NAME "chorus"
#define LOOK_CODE "chorus/chorus.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) chorus_compose((wave) ? CD_Y : 0, (wave) ? CD_END : CH)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
