/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Gannet as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "gannet"
#define LOOK_CODE "gannet/gannet.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? gn_compose(56, 204) : gn_compose(0, GN_H))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x0b3a5aU, 0x5f9fc0U, GN_PAPER
#define LOOK_TOAST_WIDTH(text) gn_width(&gn_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) gn_text(&gn_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO gn_back
#define LOOK_TOAST_BEGIN gn_x0 = 0, gn_x1 = GN_W, gn_y0 = 0, gn_y1 = GN_H
#define LOOK_TOAST_NAME gn_name
#define LOOK_TOAST_WORDS(words, out, size) gn_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0x0b1c3cU, 0x2392bcU, 0xd5f5ffU, 0x0e3366U, 0xffffffU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
