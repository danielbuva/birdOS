/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pigeonholes as a look (launcher/bird-look.h). */
/* Hold card artwork and clock preferences until applications are ready. */
#ifndef LOOK_ANIMATE_AFTER_APPS
#define LOOK_ANIMATE_AFTER_APPS
#endif
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "pigeonholes"
#define LOOK_CODE "pigeonholes/pigeonholes.h"
#define LOOK_PICTURES 2 /* it reads them itself, for every compartment */
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) do { if (wave) pg_play(); else pg_scene(); } while (0)
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS PG_PAPER, PG_RING, PG_INK
#define LOOK_TOAST_WIDTH(text) pg_width(&pg_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) pg_text(&pg_small, x, mid, text, colour, 640)
#define LOOK_TOAST_INTO pg_back
#define LOOK_TOAST_NAME pg_name
#define LOOK_TOAST_WORDS(words, out, size) pg_case(words, out, size, 1)
#define LOOK_TOAST_MID 359
#define LOOK_LEVEL_COLOURS 0xffffffU, 0xc0c5cbU, 0x34b2e6U, 0xd5d9deU, 0x3b4046U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
