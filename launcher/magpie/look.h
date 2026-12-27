/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Magpie as a look (launcher/bird-look.h). */
#define LOOK_NAME "magpie"
#define LOOK_CODE "magpie/magpie.h"
#define LOOK_PICTURES 1
#define LOOK_HOME_DEFAULT HOME_STYLE_GAMES /* the games are what is found on the island */
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) ((void)(wave), mp_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* Select finds things here: a game's page is on a click of the right stick. */
#define LOOK_PAGE_BUTTON BTN_THUMBR
#define LOOK_PAGE 0xf6e9c4U, 0x1c2430U, 0x6a6458U, 0x1f5f7aU, 0xffffffU /* the page (bird-details.h) */
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS MP_PAPER, MP_SEA, MP_INK
#define LOOK_TOAST_WIDTH(text) mp_width(&mp_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) mp_text(&mp_small, x, mid, text, colour, 640)
#define LOOK_TOAST_INTO mp_back
#define LOOK_TOAST_BEGIN mp_clip.x0 = 0, mp_clip.y0 = 0, mp_clip.x1 = MP_W, mp_clip.y1 = MP_H
#define LOOK_LEVEL_COLOURS 0xf4e7c5U, 0x1a232eU, 0xbe4e89U, 0xd8c89eU, 0x1a232eU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
