/* SPDX-License-Identifier: GPL-2.0-or-later */
/* rook as a look, the classic frontend CLASSIC 3 (launcher/harrier/harrier.h and
 * rook.h). L1 and R1 change console; Select changes the view.
 * Home is the consoles unless the person chose otherwise. */
#define LOOK_NAME "rook"
#define LOOK_THEMES 3
#define LOOK_THEME_NAMES "COUNTRIES", "STUDIO", "POSTER"
#define LOOK_VIEWS 6
#define LOOK_CODE "harrier/harrier.h"
#define CLASSIC 3
#define LOOK_PICTURES 2
#define LOOK_MOVES 1
#define LOOK_OWNS_LEFT_RIGHT (view == VIEW_GAMES || view == VIEW_SYSTEMS || view == VIEW_COLLECTIONS || \
                              (view == VIEW_MENU && !menu_page))
#define LOOK_OWNS_UP_DOWN (view == VIEW_GAMES)
#define LOOK_OWNS_SHOULDERS (view == VIEW_GAMES || view == VIEW_SYSTEMS || \
                             (view == VIEW_MENU && !menu_page))
#define LOOK_HOME_DEFAULT HOME_STYLE_SYSTEMS
#define LOOK_PANEL 1
#define LOOK_LEVEL_COLOURS 0x101218U, 0x3a4466U, 0xf0a030U, 0x2a3042U, 0xf4f5f8U
#define LOOK_FILM_COST(wave) ((void)(wave), fk_frame_at(boot_ms()))
