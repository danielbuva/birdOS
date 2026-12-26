/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Goshawk as a look (launcher/bird-look.h): the menu as a mecha cockpit
 * (apps/goshawk/README.md). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "goshawk"
#define LOOK_CODE "goshawk/goshawk.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1 /* Left and Right jump letters in a list of games */
#define LOOK_FILM_COST(wave) ((void)(wave), gos_compose())
