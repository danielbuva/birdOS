/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Halcyon as a look (launcher/bird-look.h). Every button keeps the plain menu's
 * meaning, so it asks for no button of its own. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "halcyon"
#define LOOK_CODE "halcyon/halcyon.h"
#define LOOK_PICTURES 1
/* For FILM_COST: a whole screen, or the island alone. */
#define LOOK_FILM_COST(wave) ((wave) ? (void)0 : (void)(hy_shown = 0), hy_compose())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
