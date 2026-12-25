/* The guest of check-exfat-replace.py: replaces saves with bird-save.h, the code that RetroArch and PPSSPP save with. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define BIRD_SAVE_RAW
#include "../system/bird-save.h"

#define NAME "Pocket Adventure (World).srm"
#define SIZE 40000 /* Two clusters. */
static char body[SIZE], got[SIZE + 1];

static void end(const char *why)
{
    if (why)
        printf("BIRD_FAIL %s\n", why);
    fflush(stdout);
    if (!why)
        sync();
    reboot(RB_POWER_OFF);
    for (;;)
        pause();
}

static void fill(int version)
{
    for (int i = 0; i < SIZE; i++)
        body[i] = (char)('A' + version);
}

static void put(int dir, const char *name)
{
    int fd = openat(dir, name, O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (fd < 0 || write(fd, body, SIZE) != SIZE || fsync(fd) || close(fd))
        end("write");
}

static void replace(int dir, int version)
{
    fill(version);
    if (fchdir(dir) || !bird_save_buffer(NAME, body, SIZE, false))
        end("replace");
    if (chdir("/"))
        end("root");
}

/* What other programs do: empty the file, write it again. */
static void rewrite(int dir, int version)
{
    fill(version);
    int fd = openat(dir, "Settings.ini", O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0 || write(fd, body, SIZE) != SIZE || fsync(fd) || close(fd))
        end("rewrite");
}

/* A game deleted just before the next save. Each one is there once. */
#define MANY 100  /* More of them at once than the driver remembers. */
static const char *old(int version)
{
    static char name[24];
    snprintf(name, sizeof name, "Deleted %d.gba", version);
    return name;
}

/* A file whose name goes away with a rename, deleted before the next save. By folder:
 * moved to another one, renamed to a longer name that needs a new place, or
 * replaced by a file that was not synced. Each has a folder of its own, where three
 * files fill the rest of its 512 bytes: nothing else brings that block to the card. */
static void leave(int n, int version, int make)
{
    static const char *const kind[3] = { "moved", "renamed", "replaced" };
    char name[64], other[128];
    int i = n % 3, dir;
    snprintf(name, sizeof name, "/card/%d", 100 * version + n);
    if (make && mkdir(name, 0755))
        end("folder");
    dir = open(name, O_RDONLY | O_DIRECTORY);
    snprintf(name, sizeof name, "Deleted, %s %d", kind[i], version);
    if (make) {
        for (int k = 0; k < 3; k++) {
            snprintf(other, sizeof other, "Stays where it is %d", k);
            close(openat(dir, other, O_WRONLY | O_CREAT | O_EXCL, 0644));
        }
        int fd = openat(dir, name, O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd < 0 || write(fd, body, 100) != 100 || fsync(fd) || close(fd))
            end("write what a rename takes");
        close(dir);
        return;
    }
    snprintf(other, sizeof other, i ? "%s, to a much longer name that needs more room" : "/card/moved", name);
    if (i == 2) {
        int fd = openat(dir, "Not synced", O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd < 0 || close(fd) || renameat(dir, "Not synced", dir, name))
            end("replace without a sync");
    } else if (renameat(dir, name, dir, other) || unlinkat(dir, other, 0))
        end("rename and delete");
    close(dir);
}

/* The card refuses the block of a deleted name once. One fsync says so, the next
 * ones, in another folder, go through. */
static void refused(void)
{
    int one = open("/card/0", O_RDONLY | O_DIRECTORY), two = open("/card/1", O_RDONLY | O_DIRECTORY), bad = 0;
    if (one < 0 || two < 0 || unlinkat(one, old(1), 0))
        end("delete");
    for (int i = 0; i < 4; i++) {
        char name[24];
        snprintf(name, sizeof name, "Save %d", i);
        int fd = openat(two, name, O_WRONLY | O_CREAT | O_EXCL, 0644);
        if (fd < 0 || write(fd, body, 100) != 100)
            end("write after a refused block");
        bad = bad * 2 + !!fsync(fd);
        close(fd);
    }
    printf("REFUSED %d\n", bad);
    end(NULL);
}

/* What was deleted or cut off is free space at once, also on a full card without a sync. */
static long space(void)
{
    struct statvfs v;
    if (statvfs("/card", &v))
        end("statvfs");
    return (long)(v.f_bavail * (v.f_bsize >> 10));
}

static void full(void)
{
    static char block[1 << 20];
    long before = space();
    for (int i = 0; i < 6; i++) {
        long got = 0;
        ssize_t n;
        int fd = open("/card/Fills it", O_RDWR | O_CREAT | O_TRUNC, 0644);
        if (fd < 0)
            end("open on a full card");
        while ((n = write(fd, block, sizeof block)) > 0)
            got += n >> 10;
        if (errno != ENOSPC || space() || got != before)
            end("a full card holds less than before");
        if (i & 1 && (ftruncate(fd, 3 << 20) || space() != before - (3 << 10) || lseek(fd, 0, SEEK_END) < 0 ||
                      write(fd, block, sizeof block) != sizeof block || (i == 3 && fsync(fd))))
            end("cut shorter");
        if (close(fd) || (i % 3 == 2 && unlink("/card/Fills it")) || (i % 3 == 2 && space() != before))
            end("delete on a full card");
    }
    if (space() != before)
        end("space is gone");
    printf("FULL ok\n");
    end(NULL);
}

/* Nothing is synced after a delete, and the power goes long after it. */
static void forgotten(void)
{
    int dir = open("/card/0", O_RDONLY | O_DIRECTORY);
    if (dir < 0 || unlinkat(dir, old(1), 0) || close(openat(dir, "Settings.ini", O_WRONLY | O_TRUNC)))
        end("delete");
    sleep(50);
    printf("FORGOTTEN ok\n");
    fflush(stdout);
    reboot(RB_POWER_OFF);
}

/* Several programs write, empty, cut, rename, delete and sync at once. */
static void crowd(int seconds)
{
    time_t until = time(NULL) + seconds;
    for (int k = 0; k < 6; k++)
        if (!fork()) {
            char name[64], other[64];
            long rounds = 0;
            srand((unsigned)k);
            for (; time(NULL) < until; rounds++) {
                snprintf(name, sizeof name, "/card/%d/crowd %d", k / 2, rand() % 12);
                snprintf(other, sizeof other, "/card/%d/crowd %d", rand() % 3, rand() % 12);
                int fd = open(name, O_RDWR | O_CREAT | (rand() % 2 ? O_TRUNC : 0), 0644);
                if (fd >= 0 && (write(fd, body, (size_t)(rand() % SIZE)) < 0 || ftruncate(fd, rand() % SIZE)))
                    end("crowd");
                if (fd >= 0 && !(rand() % 4) && fsync(fd))
                    end("crowd's fsync");
                if (fd >= 0 && !(rand() % 40) && syncfs(fd))
                    end("crowd's sync");
                close(fd);
                if (rand() % 2)
                    rename(name, other);
                if (rand() % 2)
                    unlink(other);
                if (!k && !(rand() % 60) && mount(NULL, "/card", NULL, MS_REMOUNT | MS_NOATIME, NULL))
                    end("remount");
                space();
            }
            printf("CROWD %d: %ld rounds\n", k, rounds);
            fflush(stdout);
            _exit(0);
        }
    while (wait(NULL) > 0)
        ;
    end(umount("/card") ? "umount after the crowd" : NULL);
}

/* The card refuses the same block when everything is synced: syncfs or the next fsync says so. */
static void untold(int all)
{
    int one = open("/card/0", O_RDONLY | O_DIRECTORY), told = 0;
    int fd = open("/card/1/Later", O_WRONLY | O_CREAT | O_EXCL, 0644);
    if (one < 0 || fd < 0 || unlinkat(one, old(1), 0))
        end("delete");
    if (all)
        sync();
    else
        told = !!syncfs(fd);
    if (write(fd, body, 100) != 100)
        end("write after a refused block");
    told += !!fsync(fd);
    printf("TOLD %d\n", told);
    end(NULL);
}

static int version(int dir)
{
    int fd = openat(dir, NAME, O_RDONLY);
    ssize_t n = fd < 0 ? -1 : read(fd, got, sizeof got);
    if (fd >= 0)
        close(fd);
    fill(n > 0 ? got[0] - 'A' : 0);
    return n == SIZE && !memcmp(got, body, SIZE) ? got[0] - 'A' : -1;
}

/* Everything else a rename over a file can be. again: after a new mount. */
static void others(int again)
{
    static const struct { const char *from, *to, *old; int size, sync; } cases[] = {
        { "one/new", "one/Save", "one/Save", SIZE, 1 }, { "one/new", "two/Save", "two/Save", SIZE, 1 },
        { "one/not synced", "one/Other", "one/Other", SIZE, 0 }, { "two/not synced", "one/Third", "one/Third", SIZE, 0 },
        { "one/empty", "one/Was not empty", "one/Was not empty", 0, 1 },
        { "one/a much longer name than the one it takes", "one/s", "one/s", SIZE, 1 },
        { "one/s2", "one/a much longer name than the one it had", "one/a much longer name than the one it had", SIZE, 1 },
        { "one/case", "one/CAPITALS.srm", "one/capitals.srm", SIZE, 1 },
    };
    if (chdir("/card") || (!again && (mkdir("one", 0755) || mkdir("two", 0755))))
        end("others");
    for (unsigned i = 0; i < sizeof cases / sizeof *cases; i++) {
        struct stat st;
        if (!again) {
            fill(1);
            put(AT_FDCWD, cases[i].old);
            int old = open(cases[i].old, O_RDONLY);
            fill(2);
            int fd = open(cases[i].from, O_WRONLY | O_CREAT | O_EXCL, 0644);
            if (write(fd, body, cases[i].size) != cases[i].size || (cases[i].sync && fsync(fd)) || close(fd) ||
                rename(cases[i].from, cases[i].to) || !access(cases[i].from, F_OK))
                end("other rename");
            fill(1);
            if (read(old, got, sizeof got) != SIZE || memcmp(got, body, SIZE) || close(old))
                end("the replaced file is still open");
        }
        fill(2);
        int fd = open(cases[i].to, O_RDONLY);
        if (fd < 0 || fstat(fd, &st) || st.st_size != cases[i].size || read(fd, got, sizeof got) != cases[i].size ||
            memcmp(got, body, cases[i].size) || close(fd))
            end(cases[i].from);
    }
    if (chdir("/"))
        end("root");
}

static void card(int on)
{
    if (on ? mount("/dev/vda", "/card", "exfat", MS_NOATIME, NULL) : umount("/card"))
        end(on ? "mount" : "umount");
}

int main(int argc, char **argv)
{
    char line[512] = "", path[64];
    int folders = 0, first = 0, last = 0;
    (void)argc, (void)argv;
    mkdir("/dev", 0755), mkdir("/proc", 0755), mkdir("/card", 0755);
    mount("dev", "/dev", "devtmpfs", 0, NULL);
    mount("proc", "/proc", "proc", 0, NULL);
    int fd = open("/dev/console", O_RDWR);
    dup2(fd, 0), dup2(fd, 1), dup2(fd, 2);
    fd = open("/proc/cmdline", O_RDONLY);
    if (read(fd, line, sizeof line - 1) < 0 || !strstr(line, "bird=") ||
        sscanf(strstr(line, "bird="), "bird=%d,%d,%d", &folders, &first, &last) != 3)
        end("arguments");
    for (int i = 0; i < 100 && access("/dev/vda", F_OK); i++)
        usleep(50000);
    card(1);
    if (first == 7)
        refused();
    if (first == 11)
        untold(last);
    if (first == 8)
        full();
    if (first == 9)
        forgotten();
    if (first == 10)
        crowd(last);
    for (int n = 0; n < folders; n++) {
        snprintf(path, sizeof path, "/card/%d", n);
        if (!first)  /* A new card. Half of the folders have a hole before the save. */
            mkdir(path, 0755);
        int dir = open(path, O_RDONLY | O_DIRECTORY);
        if (dir < 0)
            end("folder");
        if (!first) {
            char name[64];
            for (int i = 0; i < 6 + n / 2; i++) {
                snprintf(name, sizeof name, i & 1 ? "A longer state's name number %d.state" : "%d.st", i);
                fill(0);
                if (i == 6 + n / 2 - 1)
                    replace(dir, 0);
                else
                    put(dir, name);
            }
            rewrite(dir, 0);
            for (int v = 1; v < 6; v++) {
                fill(20 + v);
                put(dir, old(v));
                leave(n, v, 1);
            }
            for (int i = 0; n == folders - 1 && i < MANY; i++)
                put(dir, old(100 + i));
            for (int i = 1; n & 1 && i < 4; i++) {
                snprintf(name, sizeof name, i & 1 ? "A longer state's name number %d.state" : "%d.st", i);
                unlinkat(dir, name, 0);
            }
            fsync(dir);
        }
        for (int v = first; first && v <= last; v++) {
            for (int i = 0; n == folders - 1 && v == 1 && i < MANY; i++)
                if (unlinkat(dir, old(100 + i), 0))
                    end("delete many");
            if (unlinkat(dir, old(v), 0))
                end("delete");
            leave(n, v, 0);
            replace(dir, v);
            rewrite(dir, v);
        }
        close(dir);
    }
    if (first == 6)
        others(0);
    sync();
    card(0);
    card(1);
    if (first == 6)
        others(1);
    for (int n = 0; n < folders; n++) {
        snprintf(path, sizeof path, "/card/%d", n);
        int dir = open(path, O_RDONLY | O_DIRECTORY);
        printf("FOLDER %d VERSION %d\n", n, version(dir));
        close(dir);
    }
    card(0);
    end(NULL);
}
