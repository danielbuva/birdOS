/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lookout as a look (launcher/bird-look.h). */
#define LOOK_NAME "lookout"
#define LOOK_CODE "lookout/lookout.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((void)(wave), lk_compose())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS LK_CREAM, LK_INK, LK_INK
#define LOOK_TOAST_WIDTH(text) lk_width(&lk_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) lk_text(&lk_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO lk_back
#define LOOK_TOAST_NAME lk_title
#define LOOK_TOAST_WORDS(words, out, size) lk_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0x122421U, 0xeadec4U, 0xe8c568U, 0x3f6d65U, 0xf9f5ebU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
