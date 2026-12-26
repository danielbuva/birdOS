/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Courser as a look (launcher/bird-look.h). On Home the D-pad walks the map's
 * stations (look_move); on a line, Left and Right change line (look_press). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "courser"
#define LOOK_CODE "courser/courser.h"
#define LOOK_HOME_CAP 9U /* more are a page on */
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
/* "full" draws the whole screen anew, "wave" one frame of a glide. */
#define LOOK_FILM_COST(wave) ((wave) ? cr_blit_glide(96U) : (cr_forget(), cr_compose()))

/* The panel on the Menu button, in this look's own character. */
#define LOOK_PANEL_DRAWS 1
