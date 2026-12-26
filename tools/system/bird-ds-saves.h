/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Where the DS saves of whoever plays are (docs/PLAYERS.md). One answer for bird-owner.h,
 * which copies them, and bird-dsperate.h, which hands the folder on. start_drastic.sh finds
 * the same one. Part of bird-run.h. */
#ifndef BIRD_DS_SAVES_H
#define BIRD_DS_SAVES_H
#include "bird-player.h"
#ifndef DS_PROFILE
#define DS_PROFILE "/storage/.config/drastic"
#endif
#ifndef DS_PLAYERS
#define DS_PLAYERS "/storage/.config/bird-players/"
#endif

/* "backup" in DraStic's profile, or "savestates" for its numbered slots: a link to usual or, on
 * an old card, a real folder. Two different saves of one game in the two places are
 * nobody's to choose between (errno EEXIST). leaf is the file's name in them, or NULL. */
static bool ds_folder(const char *player, const char *name, const char *usual, const char *leaf, char *folder, size_t size)
{
    char profile[256], first[4400], second[4400];
    struct stat link, a, b;
    if (*player)
        snprintf(profile, sizeof(profile), DS_PLAYERS "%s/drastic/%s", player, name);
    else
        snprintf(profile, sizeof(profile), DS_PROFILE "/%s", name);
    snprintf(folder, size, "%s", usual);
    if (lstat(profile, &link))
        return errno == ENOENT || errno == ENOTDIR;
    if (S_ISDIR(link.st_mode) && leaf) {
        snprintf(first, sizeof(first), "%s/%s", profile, leaf);
        snprintf(second, sizeof(second), "%s/%s", usual, leaf);
        if (!stat(second, &b) && (stat(first, &a) || a.st_dev != b.st_dev || a.st_ino != b.st_ino)) {
            fprintf(stderr, "The DS game could not start. Check %s and %s.\n", profile, second);
            errno = EEXIST;
            return false;
        }
    }
    if (!stat(profile, &a) && S_ISDIR(a.st_mode) &&
        (stat(usual, &b) || a.st_dev != b.st_dev || a.st_ino != b.st_ino))
        snprintf(folder, size, "%s", profile);
    return true;
}

/* Who plays, empty for the first person. False: nobody can say. */
static bool ds_player(char player[PLAYER_ID + 1])
{
    struct stat st;
    *player = 0;
    return lstat(PLAYER_NOW, &st) ? errno == ENOENT : player_read(PLAYER_NOW, player);
}
#endif
