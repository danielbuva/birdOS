/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Room for saves on a card that people fill to the last byte (docs/DATA_V1.md, "Room for saves").
 * The file takes 64 MB that games and pictures can't use. exFAT gives them to it at once, and
 * nothing is written into it. With less than 32 MB left beside it the file goes, so the next game
 * can save, and the menu asks for room. It comes back when there is plenty.
 * Looked at behind the menu, once a start and after each game. A card can also be filled from the
 * menu or over Wi-Fi during a game: the start of a game looks too, and a save that finds no room
 * takes the file itself (bird-save.h). */
#pragma once
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>
#if __has_include("bird-notice.h") /* console.sh: -I/kit/launcher */
#include "bird-notice.h"
#else
#include "../../launcher/bird-notice.h"
#endif

#define ROOM_NAME "/Bird/room-for-saves"
#ifndef ROOM_MB /* a test has a small card */
#define ROOM_MB (1ULL << 20)
#endif
#define ROOM_HELD (64 * ROOM_MB)
#define ROOM_LOW (32 * ROOM_MB)    /* for a game's saves and states, and a new one beside the old */
#define ROOM_PLENTY (256 * ROOM_MB)
#ifndef ROOM_GIVEN /* the file went to a save, and the person hasn't been told yet */
#define ROOM_GIVEN "/run/bird/room-given"
#endif

/* What is free on the card, or false when it can't be written or won't say. */
static bool room_free(const char *data, uint64_t *left)
{
    struct statvfs fs;
    if (statvfs(data, &fs) || fs.f_flag & ST_RDONLY)
        return false;
    *left = (uint64_t)fs.f_bavail * fs.f_frsize;
    return true;
}

/* Give the room to whoever needs it now. True when there was some to give. */
static bool room_give(const char *data)
{
    char path[512];
    struct stat st;
    uint64_t left;
    int length = snprintf(path, sizeof(path), "%s" ROOM_NAME, data);
    if (length <= 0 || length >= (int)sizeof(path) || !room_free(data, &left) || left >= ROOM_HELD ||
        lstat(path, &st) || !S_ISREG(st.st_mode) || unlink(path) || !st.st_size)
        return false;
    int fd = open(ROOM_GIVEN, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd >= 0)
        close(fd);
    return true;
}

/* A game or an app has been open for a moment, and isn't waiting for this. */
static __attribute__((unused)) void room_for_game(const char *data)
{
    uint64_t left;
    if (room_free(data, &left) && left < ROOM_LOW)
        room_give(data);
}

/* A game that was never played here needs folders for its saves and positions before it can
 * start, and a full card has no room for those either. */
static __attribute__((unused)) void room_for_folders(const char *data, const char *saves, const char *states)
{
    if (access(saves, F_OK) || access(states, F_OK))
        room_for_game(data);
}

/* `quiet`: the menu has something worse to say. */
static void room_look(const char *data, bool quiet)
{
    char path[512];
    struct stat st;
    uint64_t left;
    int length = snprintf(path, sizeof(path), "%s" ROOM_NAME, data);
    if (length <= 0 || length >= (int)sizeof(path) || !room_free(data, &left))
        return;
    bool low = left < ROOM_LOW;
    if (low)
        room_give(data);
    if (!quiet && (!unlink(ROOM_GIVEN) || low))
        bird_notice("warning", 8000, "almost-full");
    if (low)
        return;
    if (left < ROOM_PLENTY || (!lstat(path, &st) && (!S_ISREG(st.st_mode) || st.st_size)))
        return;
    int fd = open(path, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0644);
    if (fd < 0)
        return;
    /* On exFAT a longer file has its blocks at once. With the fsync they are marked used on the card before
     * the name leads to them (exfat-new-file.patch): deleting it can't free what a save got meanwhile. */
    bool held = !ftruncate(fd, (off_t)ROOM_HELD) && !fsync(fd);
    if (close(fd) || !held)
        unlink(path);
}
