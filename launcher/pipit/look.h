/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Pipit as a look (launcher/bird-look.h): your library as a game shop walked in
 * first person. On Home the D-pad and the stick walk and L1/R1 go to the next
 * part of the shop; in a list of games the box is in your hand. */
#define LOOK_NAME "pipit"
#define LOOK_CODE "pipit/pipit.h"
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && !menu_page)
#define LOOK_OWNS_X (view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT || view == VIEW_COLLECTION)
#define LOOK_PICTURES 2
#define LOOK_PANEL 1
#define LOOK_MOVES 1
#define LOOK_STICK 1
#define LOOK_FILM_COST(wave) ((void)(wave), pp_frame(boot_ms()))

/* bird-toast.h: the small message. */
#define LOOK_TOAST_MID 368
#define LOOK_LEVEL_Y 388 /* the title is at the top */
