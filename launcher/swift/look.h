/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Swift as a look (launcher/bird-look.h). */
#define LOOK_HAS_CLOCK 1
#define LOOK_NAME "swift"
#define LOOK_CODE "swift/swift.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
/* While stickers are placed, the D-pad moves a sticker and no row. */
#define LOOK_OWNS_LEFT_RIGHT sw_wall_on
#define LOOK_OWNS_UP_DOWN sw_wall_on
static unsigned char sw_wall_on;
#define LOOK_FILM_COST(wave) ((void)(wave), sw_redraw())
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS SW_INK, SW_SOFT, SW_WHITE
#define LOOK_LEVEL_COLOURS 0x1d1b33U, 0xc8fe3cU, 0xc8fe3cU, 0x302c50U, 0xffffffU
#define LOOK_LEVEL_Y 388 /* the title is at the top */
