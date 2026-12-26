/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Bowerbird as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "bowerbird"
#define LOOK_CODE "bowerbird/bowerbird.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) ((void)(wave), bw_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS BW_FACE, BW_INK, BW_INK
