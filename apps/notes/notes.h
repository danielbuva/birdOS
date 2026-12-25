/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Notes pinned to a game, for the in-game menu and anything else built on
 * apps/kit. Compile notes.c in, with apps/kit and tools/phone's headers. The
 * caller has called kit_open() or kit_open_inside(). Nothing of this runs or is
 * loaded while the menu is closed. docs: apps/notes/README.md */
#ifndef BIRD_NOTES_H
#define BIRD_NOTES_H
#include <stdbool.h>

enum { NOTES_TO_MENU = 0, NOTES_TO_GAME = 1 };

/* Has this game (its full path) a note? One lookup, no file is read. */
bool notes_has(const char *game);
/* Lists, writes and deletes its notes. Runs its own kit_wait loop. B returns
 * NOTES_TO_MENU; a tap on Menu or a request to quit returns NOTES_TO_GAME.
 * Each change is on the card before the screen shows it. */
int notes_open(const char *game);

#endif
