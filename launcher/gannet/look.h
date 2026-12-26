/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Gannet as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "gannet"
#define LOOK_CODE "gannet/gannet.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? gn_compose(56, 204) : gn_compose(0, GN_H))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
