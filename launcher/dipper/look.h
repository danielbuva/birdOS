/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Dipper as a look (launcher/bird-look.h). The d-pad is the look's at the top,
 * where it walks round the screen's border, and the menu's own inside a root. */
#define LOOK_NAME "dipper"
#define LOOK_CODE "dipper/dipper.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_STICK 1
#define LOOK_FILM_COST(wave) dp_compose((wave) ? dp_move : dp_full)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
