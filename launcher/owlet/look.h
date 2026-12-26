/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Owlet as a look (launcher/bird-look.h). */
#define LOOK_NAME "owlet"
#define LOOK_CODE "owlet/owlet.h"
#define LOOK_PICTURES 1
#define LOOK_FILM_COST(wave) ((wave) ? ow_tick_frame() : (ow_forget(), (void)look_frame()))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS OW_PANEL, 0x6a4632U, OW_TEXT
#define LOOK_LEVEL_COLOURS 0x1a1120U, 0xf1b765U, 0xf1b765U, 0x463343U, 0xf4edd9U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
