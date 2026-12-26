/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Tanager as a look (launcher/bird-look.h). It is a grid, so the D-pad is its
 * own; A, B and every other button mean what they do in the plain menu. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "tanager"
#define LOOK_CODE "tanager/tanager.h"
#define LOOK_PICTURES 2
#define LOOK_MOVES 1
/* For FILM_COST: a whole screen anew, or one frame of a moving cursor. */
#define LOOK_FILM_COST(wave) ((wave) ? tn_move_frame(128U) : tn_scene(256U))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
