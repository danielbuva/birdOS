/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Peacock as a look (launcher/bird-look.h): one level at a time, as very
 * large cards of art (apps/peacock/README.md). */
#define LOOK_NAME "peacock"
#define LOOK_CODE "peacock/peacock.h"
#define LOOK_PICTURES 2 /* it reads them itself, behind the frame */
#define LOOK_MOVES 1    /* Left and Right go along the row of cards */
#define LOOK_FILM_COST(wave) ((wave) ? pk_compose_moving() : pk_rebuild())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
