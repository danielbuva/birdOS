// SPDX-License-Identifier: GPL-2.0-or-later
/* PID 1 in the guest of check-folder-writes.py: seed=N, /dev/vda exFAT, /dev/vdb FAT32. The same seed does
 * the same things in the same order on every kernel. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/loop.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <sys/time.h>
#include <unistd.h>

static char body[70000];
static unsigned long sum;
static int listed;

static void drop(void)
{
    int fd = open("/proc/sys/vm/drop_caches", O_WRONLY);
    sync();
    write(fd, "3", 1);
    close(fd);
}

static void note(const char *s)
{
    for (; *s; s++)
        sum = sum * 1000003 + (unsigned char)*s;
}

/* Every name and size, in the order in which the folder gives them. */
static void list(const char *where)
{
    char path[700], size[30];
    DIR *d = opendir(where);
    if (!d) {
        printf("NO folder %s %d\n", where, errno);
        return;
    }
    for (struct dirent *e; (e = readdir(d));) {
        struct stat s;
        if (e->d_name[0] == '.')
            continue;
        snprintf(path, sizeof path, "%s/%s", where, e->d_name);
        if (stat(path, &s))
            printf("NO stat %s %d\n", path, errno);
        note(path);
        snprintf(size, sizeof size, " %ld", S_ISDIR(s.st_mode) ? 0 : (long)s.st_size);
        note(size);
        listed++;
        if (S_ISDIR(s.st_mode))
            list(path);
    }
    closedir(d);
}

static void put(const char *path, int size, int sync_it)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0 || write(fd, body, (size_t)size) != size)
        sum = sum * 31 + (unsigned long)errno;
    if (fd >= 0 && sync_it)
        fsync(fd);
    close(fd);
}

static void name_of(char *to, size_t n, int folder, int id)
{
    static const char *const long_name = "A game with a name that takes several entries of its folder (World) (Rev 2)";
    int k = id * 7919 % 97;
    snprintf(to, n, "/m/f%d/%.*s%d.zip", folder, k % 70, long_name, id);
}

static void folders(void)
{
    char path[700], other[700];
    int many = 200 + (int)(random() % 1500);
    if (mount("/dev/vda", "/m", "exfat", MS_NOATIME, "iocharset=utf8"))
        printf("NO exfat %d\n", errno);
    for (int i = 0; i < 6; i++) {
        snprintf(path, sizeof path, "/m/f%d", i);
        mkdir(path, 0755);
    }
    for (int i = 0; i < many; i++) {
        int folder = random() % 3 ? 0 : (int)(random() % 6), id = (int)(random() % 900);
        name_of(path, sizeof path, folder, id);
        switch (random() % 9) {
        case 0: case 1: case 2: case 3:
            put(path, (int)(random() % (random() % 20 ? 3000 : (long)sizeof body)), random() % 5 == 0);
            break;
        case 4: case 5:
            unlink(path);
            break;
        case 6:
            name_of(other, sizeof other, (int)(random() % 6), (int)(random() % 900));
            rename(path, other);
            break;
        case 7:
            snprintf(other, sizeof other, "/m/f%d/sub%ld", folder, random() % 4);
            if (random() % 2 && mkdir(other, 0755))
                rmdir(other);
            break;
        case 8:
            if (random() % 6 == 0)
                drop();
            sum = sum * 31 + !access(path, F_OK);
        }
    }
    if (random() % 3 == 0)  /* Until it is full, and room again. */
        for (int i = 0; i < 5000; i++) {
            struct statvfs v;
            snprintf(path, sizeof path, "/m/f1/full %d with a name that is longer than one entry", i);
            put(path, sizeof body, 0);
            if (statvfs("/m", &v) || !v.f_bavail)
                break;
        }
    drop();
    list("/m");
    if (umount("/m") || mount("/dev/vda", "/m", "exfat", MS_NOATIME, "iocharset=utf8"))
        printf("NO again %d\n", errno);
    list("/m");
    umount("/m");
}

/* BIRD: a file attached read-only, then an update writes, with and without looking for room. */
static void boot_volume(void)
{
    struct loop_config c = { .info.lo_flags = LO_FLAGS_READ_ONLY | LO_FLAGS_AUTOCLEAR };
    struct statvfs v;
    char path[60];
    int looks = random() % 2, loop = open("/dev/loop0", O_RDONLY), written = 0, some = (int)(random() % 1200);
    if (mount("/dev/vdb", "/m", "vfat", MS_RDONLY, 0))
        printf("NO fat %d\n", errno);
    c.fd = (unsigned)open("/m/PACK", O_RDONLY);
    if (ioctl(loop, LOOP_CONFIGURE, &c))
        printf("NO loop %d\n", errno);
    if (mount(0, "/m", 0, MS_REMOUNT, 0))
        printf("NO rw %d\n", errno);
    if (looks && !statvfs("/m", &v))
        printf("ROOM %lu\n", (unsigned long)v.f_bavail);
    for (int i = 0; i < 4000; i++) {
        /* A name that needs no made-up short one, which has the time in it. */
        snprintf(path, sizeof path, "/m/NEW%d.TMP", i);
        int fd = open(path, O_WRONLY | O_CREAT, 0644);
        long n = fd < 0 ? -1 : write(fd, body, sizeof body);
        close(fd);
        if (n > 0)
            written += (int)n;
        if (n != (long)sizeof body || i == some)
            break;
        if (i % 3 == 1)
            unlink(path);
    }
    sync();
    statvfs("/m", &v);
    printf("WRITTEN %d LEFT %lu\n", written, (unsigned long)v.f_bavail);
    close(loop);
    close((int)c.fd);
    umount("/m");
}

int main(void)
{
    char line[1000] = { 0 };
    setvbuf(stdout, 0, _IONBF, 0);
    settimeofday(&(struct timeval){ .tv_sec = 1766600000 }, 0);
    mkdir("/proc", 0755), mkdir("/sys", 0755), mkdir("/dev", 0755), mkdir("/m", 0755);
    mount("p", "/proc", "proc", 0, 0);
    mount("d", "/dev", "devtmpfs", 0, 0);
    read(open("/proc/cmdline", O_RDONLY), line, sizeof line - 1);
    srandom((unsigned)atoi(strstr(line, "seed=") + 5));
    memset(body, 'x', sizeof body);
    folders();
    printf("LISTED %d %lx\n", listed, sum);
    boot_volume();
    puts("DONE");
    reboot(RB_POWER_OFF);
    pause();
}
