/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Translations and hacks: which are known for a game, and what became of the
 * patches on the card (docs/PATCHES.md). Looked up on the handheld: nothing is
 * sent anywhere. Compile patches.c in, with apps/kit. The caller has called
 * kit_open() or kit_open_inside(). */
#ifndef BIRD_PATCHES_H
#define BIRD_PATCHES_H
#include <stdbool.h>

enum { PATCHES_TO_MENU = 0, PATCHES_TO_GAME = 1 };

/* Is there a list to look in, or a patch of this game's folder to tell about? */
bool patches_has(const char *game);
/* What is known for one game (its full path), or with NULL for every game on the
 * card. B returns PATCHES_TO_MENU; a tap on Menu or a request to quit returns
 * PATCHES_TO_GAME. */
int patches_open(const char *game);

/* The standalone app can supply the lines while checking the package against
 * the installed copy. The menu calls patches_open and reads the card. */
enum { PATCHES_LINE = 512 };
typedef void (*patches_row)(char *line);
int patches_open_from(const char *game, bool (*read_list)(patches_row));

#endif
