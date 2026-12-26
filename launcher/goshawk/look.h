/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Goshawk as a look (launcher/bird-look.h): the menu as a mecha cockpit
 * (apps/goshawk/README.md). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "goshawk"
#define LOOK_CODE "goshawk/goshawk.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1 /* Left and Right jump letters in a list of games */
#define LOOK_FILM_COST(wave) ((void)(wave), gos_compose())
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS GOS_NIGHT, GOS_GRID, GOS_PAPER
#define LOOK_TOAST_WIDTH(text) gos_width(GOS_S, text, (u32)string_length(text))
#define LOOK_TOAST_TEXT(x, mid, text, colour) gos_word(GOS_S, x, (mid) - (int)gos_cap[GOS_S] / 2, text, colour)
#define LOOK_TOAST_INTO gos_buffer
#define LOOK_LEVEL_COLOURS 0x131c47U, 0x5aeafeU, 0xfe394cU, 0x3b367cU, 0xf2f5feU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
