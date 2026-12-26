/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Condor as a look (launcher/bird-look.h): the menu in the biggest letters the
 * screen can carry (apps/condor/README.md). */
#define LOOK_NAME "condor"
#define LOOK_CODE "condor/condor.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1 /* Left and Right jump letters in a list of games */
#define LOOK_FILM_COST(wave) ((void)(wave), condor_redraw())
#define LOOK_PANEL 1 /* the quick panel in its colours and letters */

/* bird-toast.h: the small message. */
#define LOOK_TOAST_MID 386
#define LOOK_TOAST_HIGH 46
#define LOOK_LEVEL_Y 388 /* the title is at the top */
