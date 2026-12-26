/* SPDX-License-Identifier: GPL-2.0-or-later */
/* sparrow as a look (launcher/basics/basics.h). A grid or a row with a dock under
 * it, so the D-pad is its own. */
#define LOOK_NAME "sparrow"
#define LOOK_THEMES 3
#define LOOK_THEME_NAMES "BLUE", "ROSE", "GREEN"
#define LOOK_VIEWS 2
#define LOOK_CODE "basics/basics.h"
#define BASICS 3
#define LOOK_HOME_DEFAULT HOME_STYLE_SYSTEMS
#define LOOK_PICTURES 2
#define LOOK_MOVES 1
#define LOOK_OWNS_LEFT_RIGHT (view != VIEW_CHOICES)
#define LOOK_PANEL 1
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
#define LOOK_LEVEL_Y 388 /* the title is at the top */
