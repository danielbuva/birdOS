/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The guest of check-exfat-room.py: a card that gets full, with bird-room.h and bird-save.h themselves.
 * bird=FOLDERS,MODE,_. MODE 0 makes the card, 1 fills it and saves on: the first save that finds no room takes
 * what is held, as RetroArch, PPSSPP and DraStic do. 2 takes the held room after a cut,
 * fills the card with other bytes and says which saves are still whole. */
#define _GNU_SOURCE
#include <errno.h>
#include <sys/mount.h>
#include <sys/reboot.h>

#define ROOM_MB (1ULL << 17) /* 8 MB are held on a card of 64, less than 4 is low, 32 is plenty */
#include "../system/bird-room.h"
#define BIRD_SAVE_RAW
#define BIRD_SAVE_ROOM "/card" ROOM_NAME
#include "../system/bird-save.h"

#define SIZE 40000 /* Two clusters. */
static char body[SIZE], got[SIZE + 1];

static void end(const char *why)
{
    if (why)
        printf("BIRD_FAIL %s: %s\n", why, strerror(errno));
    fflush(stdout);
    reboot(RB_POWER_OFF);
    for (;;)
        pause();
}

static bool save(int n, int version)
{
    char path[64];
    memset(body, 'A' + version, SIZE);
    snprintf(path, sizeof path, "/card/%d/Game.srm", n);
    return bird_save_buffer(path, body, SIZE, false);
}

/* -1: not one whole save. */
static int version(int n)
{
    char path[64];
    snprintf(path, sizeof path, "/card/%d/Game.srm", n);
    int fd = open(path, O_RDONLY);
    ssize_t size = fd < 0 ? 0 : read(fd, got, sizeof got);
    if (fd >= 0)
        close(fd);
    for (int i = 1; i < SIZE; i++)
        if (size != SIZE || got[i] != got[0])
            return -1;
    return got[0] - 'A';
}

static bool held(void)
{
    struct stat st;
    return !stat("/card" ROOM_NAME, &st) && st.st_size == (off_t)ROOM_HELD;
}

static uint64_t left(void)
{
    uint64_t bytes = 0;
    if (!room_free("/card", &bytes))
        end("free");
    return bytes;
}

/* A file that takes all that is left, as games copied to the card would. */
static void fill(void)
{
    int fd = open("/card/Games.bin", O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (fd < 0 || ftruncate(fd, (off_t)left()) || fsync(fd) || close(fd) || left())
        end("fill");
}

int main(void)
{
    int folders = 0, mode = 0, was[64];
    char line[512] = "", path[64];
    mkdir("/proc", 0755);
    mkdir("/dev", 0755);
    mkdir("/card", 0755);
    mkdir("/run", 0755);
    mkdir("/run/bird", 0755);
    mount("proc", "/proc", "proc", 0, "");
    mount("devtmpfs", "/dev", "devtmpfs", 0, "");
    FILE *f = fopen("/proc/cmdline", "r");
    if (!f || !fgets(line, sizeof line, f) || sscanf(strstr(line, "bird="), "bird=%d,%d", &folders, &mode) != 2 ||
        mount("/dev/vda", "/card", "exfat", 0, ""))
        end("start");
    if (mode == 0) {
        if (mkdir("/card/Bird", 0755))
            end("folder");
        for (int n = 0; n < folders; n++) {
            snprintf(path, sizeof path, "/card/%d", n);
            if (mkdir(path, 0755) || !save(n, 0))
                end("first save");
        }
    } else if (mode == 1) {
        room_look("/card", false);
        if (!held())
            end("nothing held");
        for (int n = 0; n < folders; n++)
            if (!save(n, 1))
                end("second save");
        fill();
        for (int n = 0; n < folders; n++)
            if (!save(n, 2))
                end("save on a full card");
        if (held() || access(ROOM_GIVEN, F_OK))
            end("it took no room that was held");
        if (unlink("/card/Games.bin"))
            end("make room");
        room_look("/card", false);
        if (!held())
            end("not held again");
        for (int n = 0; n < folders; n++)
            if (!save(n, 3))
                end("last save");
    } else {
        for (int n = 0; n < folders; n++)
            was[n] = version(n);
        if (unlink("/card" ROOM_NAME) && errno != ENOENT)
            end("take the room");
        sync();
        /* Whatever is free now gets other bytes. */
        int fd = open("/card/Other.bin", O_WRONLY | O_CREAT | O_TRUNC, 0644);
        memset(body, '#', SIZE);
        while (fd >= 0 && write(fd, body, SIZE) > 0)
            ;
        close(fd);
        sync();
        if (umount("/card") || mount("/dev/vda", "/card", "exfat", 0, ""))
            end("mount again");
        for (int n = 0; n < folders; n++)
            printf("FOLDER %d VERSION %d\n", n, version(n) == was[n] ? was[n] : -1);
    }
    sync();
    umount("/card");
    end(NULL);
}
