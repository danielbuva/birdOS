/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Linnet, a journal of pressed flowers, as a look (launcher/bird-look.h). */
#define LOOK_NAME "linnet"
#define LOOK_CODE "linnet/linnet.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(turn) ln_film_cost(turn)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0xf6f1e6U, 0x3b2f2aU, 0xa83c68U, 0xd9cdbcU, 0x3b2f2aU
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS LN_PAPER, 0xcbbba4U, LN_INK
#define LOOK_TOAST_WIDTH(text) ln_width(&ln_note, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) ln_text(&ln_note, x, mid, text, colour, 640)
#define LOOK_TOAST_INTO ln_back
#define LOOK_TOAST_NAME ln_name
#define LOOK_TOAST_WORDS(words, out, size) ln_case(words, out, size, 1)
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
#define LOOK_LEVEL_Y 388 /* the title is at the top */
