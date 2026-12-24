/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Robin as a look (launcher/bird-look.h). */
#define LOOK_NAME "robin"
#define LOOK_CODE "robin/robin.h"
#define LOOK_PICTURES 1
/* While the Seasons card is open the D-pad is its own. */
static int rb_card;
#define LOOK_OWNS_LEFT_RIGHT (rb_card)
#define LOOK_OWNS_UP_DOWN (rb_card)
#define LOOK_FILM_COST(wave) ((wave) ? rb_move_things() : (rb_forget(), (void)look_frame()))
#define LOOK_PANEL 1 /* the quick panel in its colours and letters */
