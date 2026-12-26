/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Treecreeper as a look (launcher/bird-look.h). */
#define LOOK_NAME "treecreeper"
#define LOOK_CODE "treecreeper/treecreeper.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) ((void)(wave), tc_redraw())
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS 0x101410U, 0x7a6a4aU, 0xf0ead8U
