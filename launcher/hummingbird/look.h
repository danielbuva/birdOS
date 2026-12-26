/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Hummingbird as a look (launcher/bird-look.h). At the top the d-pad walks the
 * charm bracelet; inside a root the buttons are the menu's own. */
#define LOOK_NAME "hummingbird"
#define LOOK_CODE "hummingbird/hummingbird.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) hb_compose((wave) ? hb_swung : hb_full)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
