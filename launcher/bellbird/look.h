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
