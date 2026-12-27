/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Stopover, a departures board of split flaps, as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "stopover"
#define LOOK_CODE "stopover/stopover.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
/* 0: a whole board. 1: one frame with every flap turning. */
#define LOOK_FILM_COST(turning) sp_cost(turning)
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS SP_BOARD, 0x5a5a5aU, 0xf4efe0U
#define LOOK_LEVEL_COLOURS 0x0c0c09U, 0xd39b23U, 0xe6b337U, 0x272724U, 0xeeede6U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
