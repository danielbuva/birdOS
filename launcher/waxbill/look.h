/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Waxbill as a look (launcher/bird-look.h): GamePal's soft light menu
 * (apps/waxbill/README.md). */
#define LOOK_NAME "waxbill"
#define LOOK_CODE "waxbill/waxbill.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1 /* Home is a row of four to a page */
#define LOOK_FILM_COST(wave) ((void)(wave), wx_redraw())
#define LOOK_PANEL 1 /* the quick panel in its colours and letters */

/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS WX_WHITE, WX_ACCENT, WX_INK
#define LOOK_LEVEL_Y 388 /* the title is at the top */
