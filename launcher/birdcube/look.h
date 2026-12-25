/* SPDX-License-Identifier: GPL-2.0-or-later */
/* birdcube as a look (launcher/bird-look.h). The d-pad is the look's at the
 * top, where it turns the cube, and the menu's own inside a root. */
#define LOOK_NAME "birdcube"
#define LOOK_CODE "birdcube/birdcube.h"
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) cube_compose((wave) ? CUBE_TOP : 0, (wave) ? CUBE_END : CH)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
