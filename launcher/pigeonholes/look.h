/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pigeonholes as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "pigeonholes"
#define LOOK_CODE "pigeonholes/pigeonholes.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) do { if (wave) pg_play(); else pg_scene(256U, 0U, 0U); } while (0)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
