/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Violetear, a look (launcher/bird-look.h): tiles that divide anew. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "violetear"
#define LOOK_CODE "violetear/violetear.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((void)(wave), vt_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS 0x1c1030U, VT_CYAN, 0xffffffU
