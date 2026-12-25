/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A game's guide, for the in-game menu and anything else built on apps/kit.
 * Compile guide.c in, with apps/kit. The caller has called kit_open() or
 * kit_open_inside(). Nothing of this runs or is loaded while the menu is closed.
 * docs: apps/guide/README.md */
#ifndef BIRD_GUIDE_H
#define BIRD_GUIDE_H
#include <stdbool.h>

enum { GUIDE_TO_MENU = 0, GUIDE_TO_GAME = 1 };

/* Is there a guide on the card for this game (its full path)? A few lookups,
 * no file is read: cheap enough each time a menu opens. */
bool guide_has(const char *game);
/* Shows it where it was left. Runs its own kit_wait loop. B returns
 * GUIDE_TO_MENU; a tap on Menu, Menu + Y or a request to quit returns
 * GUIDE_TO_GAME. The place is on the card a moment after every move. */
int guide_open(const char *game);
/* Offers to download one. May start Wi-Fi and take a while. Same returns. */
int guide_find(const char *game);

#endif
