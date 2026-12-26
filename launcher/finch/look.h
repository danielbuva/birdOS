/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Finch as a look (launcher/bird-look.h). */
#define LOOK_NAME "finch"
#define LOOK_CODE "finch/finch.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) ((wave) ? fn_tick() : (fn_shown = 0, (void)look_frame()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
#define LOOK_PAGE 0xfff4e6U, 0x5a2f3cU, 0xa0737cU, 0xc7566fU, 0xffffffU /* a game's page (bird-details.h) */
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS FN_CREAM, FN_WOOD_DARK, FN_INK
#define LOOK_TOAST_WIDTH(text) fn_width(&fn_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) fn_text(&fn_small, x, mid, text, colour, 640)
#define LOOK_TOAST_INTO (fn_band - toast_at.y0 * 720)
#define LOOK_TOAST_BEGIN fn_x0 = 0, fn_x1 = 720, fn_y0 = toast_at.y0, fn_y1 = toast_at.y1
#define LOOK_TOAST_X (fn_home() || view == VIEW_SEARCH ? 360 : 234) /* a list: inside its card */
#define LOOK_TOAST_NAME fn_name
#define LOOK_TOAST_WORDS(words, out, size) fn_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0xfefaf2U, 0x8c5c4cU, 0xc7556cU, 0xe6d6d0U, 0x6a3f34U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
