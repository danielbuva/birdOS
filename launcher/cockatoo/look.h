/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Cockatoo as a look (launcher/bird-look.h): the menu for a child of five to
 * seven who is just learning to read (apps/cockatoo/README.md). */
#define LOOK_NAME "cockatoo"
#define LOOK_CODE "cockatoo/cockatoo.h"
#define LOOK_PICTURES 2
#define LOOK_MOVES 1 /* only listens: tricks on the shoulder buttons */
#define LOOK_FILM_COST(wave) ((void)(wave), ckt_redraw())
/* The quick panel as big cards, a picture and a word each. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS CKT_PAPER, CKT_INK, CKT_INK
#define LOOK_LEVEL_COLOURS 0xfef8efU, 0x39274eU, 0xfe6989U, 0xd9cfe0U, 0x39274eU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
