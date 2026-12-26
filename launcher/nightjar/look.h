/* SPDX-License-Identifier: GPL-2.0-or-later */
/* nightjar as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "nightjar"
#define LOOK_CODE "nightjar/nightjar.h"
/* The D-pad moves in two directions where there is a grid, and as usual elsewhere. */
#define LOOK_OWNS_LEFT_RIGHT nj_grid_view()
#define LOOK_OWNS_UP_DOWN nj_grid_view()
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((void)(wave), nj_compose())
static int nj_grid_view(void);
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
