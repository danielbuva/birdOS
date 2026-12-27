/* SPDX-License-Identifier: GPL-2.0-or-later */
/* DraStic packs and writes a slot beside the game, in about a second (C, 2026-12-27), and doesn't
 * wait for it when it ends. This is set from the moment it opens the file until the slot has its
 * name, and drastic-touch.patch holds a request to end back for as long. */
#include <stdbool.h>
#define DRASTIC_SLOT_BESIDE "_savestate_temp.dss"
__attribute__((weak, visibility("hidden"))) bool drastic_slot_open;
