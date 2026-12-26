/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Kingfisher as a look (launcher/bird-look.h). Home is a grid of glass tiles,
 * so the D-pad is its own there; everywhere else every button keeps the plain
 * menu's meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "kingfisher"
#define LOOK_CODE "kingfisher/kingfisher.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
/* For FILM_COST: a whole scene and screen, or one overlay frame. */
#define LOOK_FILM_COST(wave) do { if (wave) kf_present(0); else { kf_scene_all(); kf_present(1); } } while (0)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0xeaf6fcU, 0x52c4f2U, 0x12a5e8U, 0xbcd8e8U, 0x0b2f4eU
