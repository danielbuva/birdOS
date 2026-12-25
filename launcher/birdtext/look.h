/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Birdtext as a look (launcher/bird-look.h). */
#define LOOK_NAME "birdtext"
#define LOOK_CODE "birdtext/birdtext.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((void)(wave), ttx_redraw())
