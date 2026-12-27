/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Dunnock as a look (launcher/bird-look.h): one row of squares on black
 * (apps/dunnock/README.md). */
#define LOOK_NAME "dunnock"
#define LOOK_CODE "dunnock/dunnock.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PICTURES 2
#define LOOK_MOVES 1
/* On a setting, Up and Down change it, as Left and Right go along the row. */
#define LOOK_OWNS_UP_DOWN (view == VIEW_MENU && selected_kind() == MENU_KIND_SETTING)
#define LOOK_FILM_COST(wave) ((void)(wave), dk_redraw())
/* bird-toast.h: the small message. Back, edge, letters. */
#define LOOK_TOAST_COLOURS DK_BLACK, DK_QUIET, DK_WHITE
#define LOOK_LEVEL_COLOURS 0x1b1b1bU, 0x1b1b1bU, 0xffffffU, 0x4a4a4aU, 0xffffffU
