/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Plumage as a look (launcher/bird-look.h): draws converted themes (docs/ES_THEMES.md). */
#define LOOK_NAME "plumage"
#define LOOK_CODE "plumage/plumage.h"
#define LOOK_PANEL_DRAWS 1
#define LOOK_PANEL_WHEN (pl_pack.place_count != 0U)
#define LOOK_PICTURES 1
#define LOOK_MOVES 1
#define LOOK_TRY 1 /* menu --try FILE (plumage.h) */
#define LOOK_FILM_COST(wave) pl_compose(boot_ms())
/* The theme's own file is on the card, and nothing of ours is read there
 * before applications are ready. */
#ifndef LOOK_ANIMATE_AFTER_APPS
#define LOOK_ANIMATE_AFTER_APPS
#endif
