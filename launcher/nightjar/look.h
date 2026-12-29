/* SPDX-License-Identifier: GPL-2.0-or-later */
/* nightjar as a look (launcher/bird-look.h). */
#ifndef LOOK_ANIMATE_AFTER_APPS
#define LOOK_ANIMATE_AFTER_APPS 1
#endif
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "nightjar"
#define LOOK_CODE "nightjar/nightjar.h"
/* The D-pad moves in two directions where there is a grid, and as usual elsewhere. */
#define LOOK_OWNS_LEFT_RIGHT nj_grid_view()
#define LOOK_OWNS_UP_DOWN nj_grid_view()
#define LOOK_PICTURES 2
#define LOOK_FILM_COST(wave) ((void)(wave), nj_compose())
static int nj_grid_view(void);
/* The quick panel in the look's own drawing. */
#define LOOK_PANEL_DRAWS 1
/* bird-toast.h: the small message. Back, edge, letters, and how this look writes. */
#define LOOK_TOAST_COLOURS 0x070b1cU, 0x35508fU, 0xe8eefcU
#define LOOK_TOAST_WIDTH(text) nj_width(&nj_small, text)
#define LOOK_TOAST_TEXT(x, mid, text, colour) nj_text(&nj_small, x, mid, text, colour, 256U, 640)
#define LOOK_TOAST_INTO nj_back
#define LOOK_TOAST_NAME nj_name
#define LOOK_TOAST_WORDS(words, out, size) nj_case(words, out, size, 1)
#define LOOK_LEVEL_COLOURS 0x080b1dU, 0x485064U, 0x8490daU, 0x303647U, 0xdfe4f4U
#define LOOK_LEVEL_Y 388 /* the title is at the top */
