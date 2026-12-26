/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lorikeet as a look (launcher/bird-look.h): a list with one strong colour for
 * each console (apps/lorikeet/README.md). */
#define LOOK_NAME "lorikeet"
#define LOOK_CODE "lorikeet/lorikeet.h"
#define LOOK_PICTURES 2
/* Right opens a game's page and Left closes it; elsewhere they do what they do
 * in the plain menu. */
#define LOOK_OWNS_LEFT_RIGHT                                               \
    (view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT || \
     view == VIEW_COLLECTION)
#define LOOK_FILM_COST(wave) ((wave) ? lo_reveal(128U) : lo_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS LO_DARK, LO_WHITE, LO_WHITE
#define LOOK_TOAST_WIDTH(text) lo_width(LO_SMALL, text, (u32)string_length(text))
#define LOOK_TOAST_TEXT(x, mid, text, colour) lo_word(LO_SMALL, x, (mid) - 8, text, colour)
#define LOOK_TOAST_INTO lo_canvas
#define LOOK_TOAST_BEGIN lo_x0 = 0, lo_y0 = 0, lo_x1 = LO_W, lo_y1 = LO_H
#define LOOK_LEVEL_COLOURS 0x141318U, 0xffffffU, 0xffffffU, 0x4a4852U, 0xffffffU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
