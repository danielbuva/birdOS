/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Kingfisher as a look (launcher/bird-look.h). Home is a grid of glass tiles,
 * so the D-pad is its own there; everywhere else every button keeps the plain
 * menu's meaning. */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "kingfisher"
#define LOOK_CODE "kingfisher/kingfisher.h"
#define LOOK_PICTURES 1
#define LOOK_THEMES 3
#define LOOK_THEME_NAMES "LAGOON", "MIDNIGHT", "SUNSET"
#define LOOK_MOVES 1
/* For FILM_COST: a whole scene and screen, or one overlay frame. */
#define LOOK_FILM_COST(wave) do { if (wave) kf_present(0); else { kf_scene_all(); kf_present(1); } } while (0)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_LEVEL_COLOURS 0xeaf6fcU, 0x52c4f2U, 0x12a5e8U, 0xbcd8e8U, 0x0b2f4eU

/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0xeaf6fcU, 0x52c4f2U, 0x0b2f4eU
#define LOOK_TOAST_WIDTH(text) kf_width(&kf_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) kf_text(&kf_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO saver_hold
#define LOOK_TOAST_BEGIN kf_to = saver_hold, kf_top = 0, kf_clip(0, 0, KF_W, KF_H)
#define LOOK_TOAST_NAME(name, out, size) kf_case(name, out, size, 0)
#define LOOK_TOAST_WORDS(words, out, size) kf_case(words, out, size, 1)
#define LOOK_LEVEL_Y 388 /* the title is at the top */
