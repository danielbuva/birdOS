/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Albatross as a look (launcher/bird-look.h): the chosen row opens into a wide
 * banner and the list folds round it like an accordion
 * (apps/albatross/README.md). */
#define LOOK_NAME "albatross"
#define LOOK_CODE "albatross/albatross.h"
#define LOOK_PICTURES 2
#define LOOK_FILM_COST(wave) ((void)(wave), al_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x000000U, PT_ACCENT, PT_INK
#define LOOK_TOAST_WIDTH(text) pt_wide(PT_SMALL, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) pt_word(PT_SMALL, x, (mid) - pt_cap[PT_SMALL] / 2, text, colour)
#define LOOK_TOAST_BEGIN pt_into(saver_hold, PT_W, PT_H)
