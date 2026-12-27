/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lyrebird as a look (launcher/bird-look.h). On the top screen the d-pad is the
 * look's: the roots, the shelf of favorites and the panel that changes how it
 * all looks. Inside a root it is the menu's own. */
#define LOOK_NAME "lyrebird"
#define LOOK_CODE "lyrebird/lyrebird.h"
#define LOOK_HOME_CAP 12U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_PICTURES 2
#define LOOK_FILM_COST(wave) lb_compose((wave) ? lb_step_box : lb_full)
#define LOOK_PANEL 1 /* the quick panel in its colours and letters */
#define LOOK_LEVEL_Y 388 /* the title is at the top */
