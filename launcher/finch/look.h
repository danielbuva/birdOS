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
