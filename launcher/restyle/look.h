/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A trial, in no build: two layouts, each drawn in three themes, to show that
 * the two can be chosen apart. -DRS_LAYOUT=1 the shelf (a grid of covers), 2 the
 * list beside a cover. -DRS_THEME=1 dusk, 2 paper, 3 poster. */
#ifndef RS_LAYOUT
#define RS_LAYOUT 1
#endif
#ifndef RS_THEME
#define RS_THEME 1
#endif
#define LOOK_NAME "restyle"
#define LOOK_CODE "restyle/restyle.h"
#if RS_LAYOUT == 1
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES
#else
#define LOOK_HOME_DEFAULT HOME_STYLE_SYSTEMS
#endif
#define LOOK_PANEL 1
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
#define LOOK_PICTURES 2
#define LOOK_MOVES 1
#define LOOK_OWNS_LEFT_RIGHT (view != VIEW_CHOICES && view != VIEW_ADD && view != VIEW_SEARCH)
#define LOOK_LEVEL_Y 388
