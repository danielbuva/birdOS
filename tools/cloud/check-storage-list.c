// SPDX-License-Identifier: GPL-2.0-or-later
/* PID 1 in the guest of check-storage-list.py.
 *   mode=work seed=N end=WAY   opens /dev/vda, deletes and shortens files that are open, ends in one of the ways
 *   mode=look                  opens every /dev/vd?, reads all files, closes it */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <termios.h>
#include <unistd.h>

static unsigned char body[400000];

static void off(void)
{
    fflush(stdout);
    tcdrain(1); /* A slow serial port still has the last lines. */
    reboot(RB_POWER_OFF);
    for (;;)
        pause();
}

static void fill(int id)
{
    for (unsigned i = 0; i < sizeof body; i++)
        body[i] = (unsigned char)(id * 7 + i / 512 + 1);
}

/* A file's name says what is in it: k is whole, s may have been shortened. */
static int make(int id, int size, int kept)
{
    char now[40], then[40];
    snprintf(now, sizeof now, "/m/new%d", id);
    snprintf(then, sizeof then, "/m/%c%d-%d", kept ? 'k' : 's', id, size);
    int fd = open(now, O_RDWR | O_CREAT | O_TRUNC, 0644);
    fill(id);
    if (fd < 0)
        return -1;
    if (write(fd, body, (size_t)size) != size || fsync(fd) || rename(now, then)) {
        unlink(now);
        close(fd);
        return -1;
    }
    return fd;
}

static int look(void)
{
    static unsigned char got[sizeof body];
    int bad = 0;
    DIR *d = opendir("/m");
    for (struct dirent *e; d && (e = readdir(d));) {
        int id, size, kept = e->d_name[0] == 'k';
        if (sscanf(e->d_name + 1, "%d-%d", &id, &size) != 2 || (!kept && e->d_name[0] != 's'))
            continue;
        int fd = openat(dirfd(d), e->d_name, O_RDONLY);
        long n = read(fd, got, sizeof got);
        close(fd);
        fill(id);
        if (n < 0 || n > size || (kept && n != size) || memcmp(got, body, (size_t)n)) {
            printf("DAMAGED %s %ld\n", e->d_name, n);
            bad++;
        }
    }
    if (d)
        closedir(d);
    return bad;
}

static void echo(const char *path, const char *text)
{
    int fd = open(path, O_WRONLY);
    if (fd < 0 || write(fd, text, strlen(text)) < 0)
        printf("NO %s\n", path);
    close(fd);
}

static void log_lines(void)
{
    static char text[1 << 18];
    int n = klogctl(3, text, sizeof text - 1);
    text[n < 0 ? 0 : n] = 0;
    for (char *l = strtok(text, "\n"); l; l = strtok(0, "\n"))
        if (strstr(l, "orphan") || strstr(l, "truncate") || strstr(l, "EXT4-fs error") || strstr(l, "BUG") || strstr(l, "WARN"))
            printf("LOG %s\n", l);
}

#define HELD 24
static void work(const char *end)
{
    int fd[HELD], ids = (int)(random() % 100000) * 100, full = random() % 3 == 0;
    char name[40], other[40];
    memset(fd, -1, sizeof fd);
    if (full) {  /* Leave about 1 MB. */
        struct { int fd; } big = { open("/m/fill", O_WRONLY | O_CREAT, 0644) };
        while (write(big.fd, body, sizeof body) > 0)
            ;
        fsync(big.fd);
        ftruncate(big.fd, lseek(big.fd, 0, SEEK_END) - (1 << 20));
        close(big.fd);
    }
    int steps = 40 + (int)(random() % 120);
    for (int i = 0; i < steps; i++) {
        int k = (int)(random() % HELD), size = 1 + (int)(random() % (random() % 4 ? 30000 : (long)sizeof body));
        if (fd[k] >= 0)
            close(fd[k]);
        fd[k] = -1;
        if (random() % 8 == 0) {
            fd[k] = open("/m", O_TMPFILE | O_RDWR, 0600);
            if (fd[k] >= 0 && write(fd[k], body, (size_t)size) < 0 && errno != ENOSPC)
                printf("NO tmpfile\n");
        } else {
            int kept = random() % 2, id = ids + i;
            fd[k] = make(id, size, kept);
            snprintf(name, sizeof name, "/m/%c%d-%d", kept ? 'k' : 's', id, size);
            if (fd[k] >= 0 && !kept && random() % 2)
                ftruncate(fd[k], random() % size);
            if (fd[k] >= 0 && random() % 3)
                unlink(name);
        }
        if (random() % 9 == 0) {
            snprintf(other, sizeof other, "/m/d%d", i);
            mkdir(other, 0755);
            if (random() % 2)
                rmdir(other);
        }
        if (random() % 6 == 0)
            sync();
        if (i == steps / 2 && !strcmp(end, "freeze")) {
            int m = open("/m", O_RDONLY);
            if (ioctl(m, FIFREEZE, 0) || ioctl(m, FITHAW, 0))
                printf("NO freeze\n");
            close(m);
        }
        if (i == steps / 2 && !strcmp(end, "readonly")) {
            for (int h = 0; h < HELD; h++)
                if (fd[h] >= 0)
                    close(fd[h]), fd[h] = -1;
            if (mount(0, "/m", 0, MS_REMOUNT | MS_RDONLY, 0) || mount(0, "/m", 0, MS_REMOUNT, 0))
                printf("NO readonly %d\n", errno);
        }
        if (i == steps / 2 && !strcmp(end, "error"))
            echo("/sys/fs/ext4/vda/trigger_fs_error", "tried");
    }
    if (full)
        unlink("/m/fill");
    if (!strcmp(end, "emergency")) {  /* With files open that are deleted. */
        echo("/proc/sysrq-trigger", "u");
        sleep(1);
    } else if (strcmp(end, "kill")) {
        for (int h = 0; h < HELD; h++)
            if (fd[h] >= 0)
                close(fd[h]);
        if (umount("/m"))
            printf("NO close %d\n", errno);
    }
}

int main(void)
{
    char line[1000] = { 0 }, *p, device[] = "/dev/vda";
    setvbuf(stdout, 0, _IONBF, 0);
    settimeofday(&(struct timeval){ .tv_sec = 1766600000 }, 0);  /* A file deleted in second 0 looks as if it was not. */
    mkdir("/proc", 0755), mkdir("/sys", 0755), mkdir("/dev", 0755), mkdir("/m", 0755);
    mount("p", "/proc", "proc", 0, 0);
    mount("s", "/sys", "sysfs", 0, 0);
    mount("d", "/dev", "devtmpfs", 0, 0);
    read(open("/proc/cmdline", O_RDONLY), line, sizeof line - 1);
    if (strstr(line, "mode=work")) {
        srandom((p = strstr(line, "seed=")) ? (unsigned)atoi(p + 5) : 1);
        char end[20] = "";
        sscanf(strstr(line, "end=") + 4, "%19s", end);
        if (mount(device, "/m", "ext4", MS_NOATIME, 0))
            printf("NO open %d\n", errno);
        else
            work(end);
        log_lines();
        puts("DONE");
        off();
    }
    for (; access(device, F_OK) == 0; device[7]++) {
        if (mount(device, "/m", "ext4", MS_NOATIME, 0)) {
            printf("VOLUME %c open %d\n", device[7], errno);
            continue;
        }
        int bad = look();
        printf("VOLUME %c damaged %d close %d\n", device[7], bad, umount("/m") ? errno : 0);
    }
    log_lines();
    puts("DONE");
    off();
}
