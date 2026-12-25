/* SPDX-License-Identifier: GPL-2.0-or-later */
/* wheelbird as a look (launcher/bird-look.h). */
#define LOOK_NAME "wheelbird"
#define LOOK_CODE "wheelbird/wheelbird.h"
#define LOOK_OWNS_LEFT_RIGHT 1
#define LOOK_PICTURES 2
#define LOOK_FILM_COST(wave) ((wave) ? wb_panel(item_on_row(selection)) : wb_draw(1))
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
