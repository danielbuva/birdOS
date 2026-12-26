/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Raven as a look (launcher/bird-look.h). */
#define LOOK_NAME "raven"
#define LOOK_CODE "raven/raven.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_PICTURES 1
#define LOOK_MOVES 1 /* Home is three floors of three rooms */
#define LOOK_FILM_COST(wave) ((wave) ? rv_tick_frame() : (rv_forget(), (void)look_frame()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS RV_PAGE, RV_GOLD, RV_INK
