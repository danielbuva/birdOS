/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Roost as a look (launcher/bird-look.h). */
#define LOOK_NAME "roost"
#define LOOK_CODE "roost/roost.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? roost_tick() : (void)look_frame())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x141a30U, 0x8a93b8U, 0xf4efe6U
#define LOOK_TOAST_WIDTH(text) roost_width(&roost_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) roost_text(&roost_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_BEGIN roost_to = saver_hold
#define LOOK_TOAST_NAME roost_case
#define LOOK_TOAST_WORDS toast_sentence
#define LOOK_LEVEL_COLOURS 0x29345cU, 0xf2a67cU, 0xf2a67cU, 0x525682U, 0xffffffU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
