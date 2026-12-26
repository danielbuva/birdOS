/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Shrike as a look (launcher/bird-look.h): the menu as an action anime
 * (apps/shrike/README.md). */
#define LOOK_NAME "shrike"
#define LOOK_CODE "shrike/shrike.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1 /* Left and Right jump letters in a list of games */
#define LOOK_FILM_COST(wave) ((void)(wave), shrike_compose())
