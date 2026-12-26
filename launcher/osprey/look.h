/* SPDX-License-Identifier: GPL-2.0-or-later */
/* osprey as a look, the classic frontend CLASSIC 2 (launcher/harrier/harrier.h). L1 and R1 change
 * console in a game list; the D-pad moves in the grid.
 * Home is the consoles unless the person chose otherwise. */
#define LOOK_NAME "osprey"
#define LOOK_THEMES 3
#define LOOK_VIEWS 2
#define LOOK_THEME_NAMES "NIGHT", "PAPER", "DEEP SEA"
#define LOOK_CODE "harrier/harrier.h"
#define CLASSIC 2
#define LOOK_PICTURES 2
#define LOOK_MOVES 1
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_GAMES || view == VIEW_SYSTEMS || \
                              (view == VIEW_MENU && !menu_page))
#define LOOK_OWNS_SHOULDERS (view == VIEW_GAMES)
#define LOOK_HOME_DEFAULT HOME_STYLE_SYSTEMS
#define LOOK_PANEL 1
#define LOOK_LEVEL_COLOURS 0x101218U, 0x3a4466U, 0xf0a030U, 0x2a3042U, 0xf4f5f8U
#define LOOK_LEVEL_Y 340 /* the tab at the top is the title; the dock is under this */
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
