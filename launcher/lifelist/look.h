/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lifelist, a bird book, as a look (launcher/bird-look.h). */
#define LOOK_NAME "lifelist"
#define LOOK_CODE "lifelist/lifelist.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(turn) ll_film_cost(turn)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS LL_PAPER, 0x6a4a30U, LL_INK
#define LOOK_TOAST_WIDTH(text) ll_width(&ll_note, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) ll_text(&ll_note, x, mid, text, colour, 640)
#define LOOK_TOAST_INTO ll_back
#define LOOK_TOAST_NAME ll_name
#define LOOK_TOAST_WORDS(words, out, size) ll_case(words, out, size, 1)
#define LOOK_GROUPED_HOME 1 /* a made Home is one category, before the roots */
