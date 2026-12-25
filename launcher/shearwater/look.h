/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Shearwater as a look (launcher/bird-look.h): a shelf of covers turned in
 * depth, the reached one standing upright (apps/shearwater/README.md). */
#define LOOK_NAME "shearwater"
#define LOOK_CODE "shearwater/shearwater.h"
#define LOOK_PICTURES 2
#define LOOK_FILM_COST(wave) ((void)(wave), sw_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
