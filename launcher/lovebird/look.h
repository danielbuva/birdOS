/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lovebird as a look (launcher/bird-look.h). Its lower panel is a grid, so the
 * D-pad is its own there; A, B and every other button mean what they do in the
 * plain menu. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "lovebird"
#define LOOK_CODE "lovebird/lovebird.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) lv_compose((wave) ? 128 : 256, 0, 256)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
