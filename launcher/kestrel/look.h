/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Kestrel as a look (launcher/bird-look.h): the menu as the computer of a film
 * set, in thin glowing frames (apps/kestrel/README.md). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "kestrel"
#define LOOK_CODE "kestrel/kestrel.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1 /* Home is a grid of blocks */
#define LOOK_FILM_COST(wave) ((void)(wave), kes_redraw())
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS KES_BACK, KES_LINE, KES_SOFT
#define LOOK_LEVEL_COLOURS 0x060400U, 0xfeae00U, 0xfeae00U, 0x302514U, 0xfdd288U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
