/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Bellbird, an arena's scoreboard and broadcast graphics, as a look
 * (launcher/bird-look.h). Named for the loudest bird there is. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "bellbird"
#define LOOK_CODE "bellbird/bellbird.h"
#define LOOK_PICTURES 1
/* 0: a whole board. 1: one frame of a sweep. */
#define LOOK_FILM_COST(moving) bb_cost(moving)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS BB_CARD, BB_AMBER, BB_WHITE
#define LOOK_TOAST_WIDTH(text) bb_width(&bb_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) bb_write(&bb_small, x, (mid) + 6, text, colour, 640)
#define LOOK_TOAST_INTO bb_back
#define LOOK_LEVEL_COLOURS 0x0a090eU, 0xfbc040U, 0xfbc040U, 0x373f5bU, 0xe8ebf4U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
