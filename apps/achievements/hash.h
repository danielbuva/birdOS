/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef BIRD_CHEEVOS_HASH_H
#define BIRD_CHEEVOS_HASH_H
#include <stdbool.h>
#include <stdint.h>
#include <strings.h>
#include <rc_consoles.h>
#include <rc_hash.h>

/* The console of a file below ROMS, or 0 where birdOS can't offer achievements. */
uint32_t game_console(const char *roms, const char *path);
/* RetroAchievements' identity of a game. rcheevos decides how it is made. */
bool game_hash(char hash[33], uint32_t console, const char *path);
void disc_reader(rc_hash_iterator_t *iterator, const char *path);
#endif
