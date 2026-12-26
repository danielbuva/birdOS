/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Nightingale as a look (launcher/bird-look.h). Every button keeps the plain
 * menu's meaning, so it asks for no button of its own. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "nightingale"
#define LOOK_CODE "nightingale/nightingale.h"
#define LOOK_PICTURES 1
/* For FILM_COST: a whole screen, or one frame of a drawing constellation. */
#define LOOK_FILM_COST(wave) ((wave) ? ng_compose(NG_FIGURE) : ng_compose(NG_ALL))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
