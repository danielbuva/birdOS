/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Duckling as a look (launcher/bird-look.h): the menu for a child of 2 to 4,
 * shown while the menu is locked. Unlocked it is the plain menu, so what the
 * look takes over depends on the lock. */
#define LOOK_NAME "duckling"
#define LOOK_CODE "duckling/duckling.h"
#define LOOK_MOVES 1 /* locked: every direction is the friend before or after */
#define LOOK_PICTURES (menu_lock != 0U) /* locked: the chosen game's only */
/* Whether the look, not the plain menu, is on the screen: while locked, and on a
 * start until the card has said, unless a button was pressed before that. */
static int duck_early; /* one was: the plain menu until the lock is known */
#define LOOK_DRAWS (menu_lock != 0U || (!lock_known && !duck_early))
#define LOOK_FILM_COST(wave) ((void)(wave), duck_compose(0, DUCK_H))

/* A child who can't read: under the lock the quick panel is one big "surprise
 * me", a random favorite. */
#define LOOK_PANEL_SURPRISE 1
#define LOOK_PANEL_DRAWS 1
#define LOOK_PANEL_WHEN (menu_lock != 0U)

/* bird-toast.h: the small message. */
#define LOOK_TOAST_NONE 1
