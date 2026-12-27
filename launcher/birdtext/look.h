/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Birdtext as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "birdtext"
#define LOOK_CODE "birdtext/birdtext.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((void)(wave), ttx_redraw())
#define LOOK_LEVEL_COLOURS 0x000000U, 0x00ffffU, 0xffff00U, 0x0000ffU, 0xffffffU
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS ttx_colour[TTX_BLUE], ttx_colour[TTX_CYAN], ttx_colour[TTX_WHITE]
#define LOOK_LEVEL_Y 388 /* the title is at the top */
