/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Magpie as a look (launcher/bird-look.h). */
#define LOOK_NAME "magpie"
#define LOOK_CODE "magpie/magpie.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) ((void)(wave), mp_redraw())
