/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Warbler as a look (launcher/bird-look.h): the menu in three stacked windows of
 * a classic music player (apps/warbler/README.md). Every button does what it does
 * in the plain menu. */
#define LOOK_NAME "warbler"
#define LOOK_CODE "warbler/warbler.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 2
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* the list is your games */
/* What the film runner counts: the whole frame, or the player window alone. */
#define LOOK_FILM_COST(part) ((part) ? wb_top() : wb_compose())
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS wb_skin.ground, wb_skin.text, wb_skin.current
#define LOOK_LEVEL_COLOURS 0x212834U, 0x8991a5U, 0xeab544U, 0x0c141dU, 0xdae1edU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
