/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Shrike as a look (launcher/bird-look.h): the menu as an action anime
 * (apps/shrike/README.md). */
#define LOOK_NAME "shrike"
#define LOOK_CODE "shrike/shrike.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1 /* Left and Right jump letters in a list of games */
#define LOOK_FILM_COST(wave) ((void)(wave), shrike_compose())
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS SHRIKE_INK, SHRIKE_PAPER, SHRIKE_PAPER
#define LOOK_TOAST_WIDTH(text) shrike_width(SHRIKE_S, text, (u32)string_length(text))
#define LOOK_TOAST_TEXT(x, mid, text, colour) shrike_word(SHRIKE_S, x, (mid) - (int)shrike_cap[SHRIKE_S] / 2, text, colour)
#define LOOK_TOAST_INTO shrike_buffer
#define LOOK_LEVEL_COLOURS 0x150929U, 0xc4fd1dU, 0xc4fd1dU, 0x3c3f53U, 0xfdf9e8U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
