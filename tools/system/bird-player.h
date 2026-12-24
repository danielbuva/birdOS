/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Who is playing (docs/PLAYERS.md). For programs that read a list of the
 * person's own from Bird/state. PLAYER_NOW exists only while someone other
 * than the first person plays, so a card without players pays one failed open. */
#ifndef BIRD_PLAYER_H
#define BIRD_PLAYER_H
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#ifndef PLAYER_NOW
#define PLAYER_NOW "/run/bird/player"
#endif
#ifndef PLAYER_ROOT
#define PLAYER_ROOT "/storage/bird-data/Bird/"
#endif
#define PLAYER_ID 16

/* An ID is a whole name of a-z and 0-9, so it can never lead out of a folder. */
static inline bool player_id_valid(const char *id)
{
    size_t n = strspn(id, "abcdefghijklmnopqrstuvwxyz0123456789");
    return n && n <= PLAYER_ID && !id[n];
}

/* The ID in a file, one line. False: no file, or not an ID. */
static inline bool player_read(const char *path, char id[PLAYER_ID + 1])
{
    char text[PLAYER_ID + 3];
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    ssize_t n = read(fd, text, sizeof(text) - 1);
    close(fd);
    /* Without its end the line was cut. */
    if (n < 2 || text[n - 1] != '\n')
        return false;
    text[n - 1] = 0;
    if (strlen(text) != (size_t)n - 1 || !player_id_valid(text))
        return false;
    strcpy(id, text);
    return true;
}

/* favorites.txt, recent.txt and collections of whoever plays now. */
static inline const char *player_file(char *out, size_t size, const char *name)
{
    char id[PLAYER_ID + 1];
    if (player_read(PLAYER_NOW, id))
        snprintf(out, size, PLAYER_ROOT "players/%s/%s", id, name);
    else
        snprintf(out, size, PLAYER_ROOT "state/%s", name);
    return out;
}
#endif
