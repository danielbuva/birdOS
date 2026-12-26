/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Magpie as a look (launcher/bird-look.h). */
#define LOOK_NAME "magpie"
#define LOOK_CODE "magpie/magpie.h"
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
#define LOOK_FILM_COST(wave) ((void)(wave), mp_redraw())
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* Select finds things here: a game's page is on a click of the right stick. */
#define LOOK_PAGE_BUTTON BTN_THUMBR
#define LOOK_PAGE 0xf6e9c4U, 0x1c2430U, 0x6a6458U, 0x1f5f7aU, 0xffffffU /* the page (bird-details.h) */
