/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Lorikeet as a look (launcher/bird-look.h): a list with one strong colour for
 * each console (apps/lorikeet/README.md). */
#define LOOK_NAME "lorikeet"
#define LOOK_CODE "lorikeet/lorikeet.h"
#define LOOK_PICTURES 2
/* Right opens a game's page and Left closes it; elsewhere they do what they do
 * in the plain menu. */
#define LOOK_OWNS_LEFT_RIGHT                                               \
    (view == VIEW_GAMES || view == VIEW_FAVORITES || view == VIEW_RECENT || \
     view == VIEW_COLLECTION)
#define LOOK_FILM_COST(wave) ((wave) ? lo_reveal(128U) : lo_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
