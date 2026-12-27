// SPDX-License-Identifier: GPL-2.0-or-later
/* The guest of check-storage-mark.py: opens a volume again and again and changes it at the moment its mark is written. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/fs.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/klog.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

#define CHANGERS 4
static int round_now, wrong;

/* What the disk itself has, past Linux's memory: 1 needs_recovery, 0 closed. */
static int mark(void)
{
    static __thread unsigned char body[8192];
    unsigned char *page = (unsigned char *)(((unsigned long)body + 4095) & ~4095UL);
    int fd = open("/dev/vda", O_RDONLY | O_DIRECT);
    long n = pread(fd, page, 4096, 0);
    close(fd);
    if (n != 4096 || page[1024 + 0x38] != 0x53)
        return -1;
    return page[1024 + 0x60] >> 2 & 1;
}

static void fault(const char *what)
{
    printf("WRONG round %d: %s\n", round_now, what);
    __atomic_add_fetch(&wrong, 1, __ATOMIC_RELAXED);
}

static void nap(unsigned us)
{
    usleep(us);
}

static void *change(void *arg)
{
    long id = (long)arg;
    char name[64];
    nap(id >> 8);
    snprintf(name, sizeof name, "/m/%ld", id & 255);
    int fd = open(name, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
        fault("no file");
    else if (mark() != 1)
        fault("a change, and the disk does not say so");
    if (fd >= 0) {
        if (write(fd, name, sizeof name) != sizeof name)
            fault("no write");
        close(fd);
    }
    return 0;
}

/* A card that takes no write. The volume opens, and whoever waits at errors_count is woken when the mark fails. */
static void refused(void)
{
    char text[16] = "";
    mkdir("/sys", 0755), mount("sys", "/sys", "sysfs", 0, 0);
    if (mount("/dev/vda", "/m", "ext4", MS_NOATIME, "")) {
        printf("REFUSED no mount: %s\n", strerror(errno));
        return;
    }
    struct pollfd p = { .fd = open("/sys/fs/ext4/vda/errors_count", O_RDONLY), .events = POLLPRI };
    long n = read(p.fd, text, sizeof text - 1);
    int before = n > 0 ? atoi(text) : -1, woken = poll(&p, 1, 5000);
    n = pread(p.fd, text, sizeof text - 1, 0);
    text[n > 0 ? n : 0] = 0;
    int fd = open("/m/new", O_WRONLY | O_CREAT, 0644), why = errno;
    printf("REFUSED mounted, errors %d, woken %d, errors %d, a new file: %s\n", before, woken, atoi(text), fd < 0 ? strerror(why) : "opened");
}

int main(void)
{
    char line[512] = "";
    mkdir("/proc", 0755), mkdir("/dev", 0755), mkdir("/m", 0755);
    mount("proc", "/proc", "proc", 0, 0), mount("dev", "/dev", "devtmpfs", 0, 0);
    int fd = open("/proc/cmdline", O_RDONLY);
    if (read(fd, line, sizeof line - 1) < 0)
        line[0] = 0;
    close(fd);
    if (strstr(line, "refused")) {
        refused();
        fflush(stdout), tcdrain(1), reboot(RB_POWER_OFF);
    }
    char *at = strstr(line, "rounds=");
    int rounds = at ? atoi(at + 7) : 100, late = 0, alone = 0, counts[5] = {0};
    for (round_now = 0; round_now < rounds; round_now++) {
        srandom(round_now);
        if (mark() != 0)
            fault("not closed before");
        if (mount("/dev/vda", "/m", "ext4", MS_NOATIME, "")) {
            fault("no mount");
            break;
        }
        late += mark() == 0;
        int what = random() % 5;
        counts[what]++;
        pthread_t changer[CHANGERS];
        unsigned when = random() % 40000;
        if (what == 0) /* closed at any moment, also while the mark is written */
            nap(when);
        if (what == 1) { /* long enough: it has come by itself */
            nap(120000);
            if (mark() != 1)
                fault("the mark did not come by itself");
            else
                alone++;
        }
        if (what == 2) { /* frozen and thawed */
            nap(when);
            int root = open("/m", O_RDONLY | O_DIRECTORY);
            if (ioctl(root, FIFREEZE, 0))
                fault("no freeze");
            if (mark() != 0)
                fault("frozen, but not closed");
            nap(random() % 30000);
            if (ioctl(root, FITHAW, 0))
                fault("no thaw");
            close(root);
        }
        if (what == 3) { /* read-only and back */
            nap(when);
            if (mount("/dev/vda", "/m", 0, MS_REMOUNT | MS_RDONLY, ""))
                fault("not read-only");
            if (mark() != 0)
                fault("read-only, but not closed");
            nap(random() % 30000);
            if (mark() != 0)
                fault("marked while read-only");
            if (mount("/dev/vda", "/m", 0, MS_REMOUNT | MS_NOATIME, ""))
                fault("not writable again");
            if (mark() != 1)
                fault("writable again, and the disk does not say so");
        }
        if (what >= 2) {
            for (long i = 0; i < CHANGERS; i++)
                pthread_create(&changer[i], 0, change, (void *)((when + random() % 300) << 8 | i));
            for (int i = 0; i < CHANGERS; i++)
                pthread_join(changer[i], 0);
        }
        if (umount("/m"))
            fault("no close");
    }
    if (mark() != 0)
        fault("not closed at the end");
    static char log[1 << 17];
    int n = klogctl(3, log, sizeof log - 1);
    for (char *l = strtok(n > 0 ? log : "", "\n"); l; l = strtok(0, "\n"))
        if (strstr(l, "WARN") || strstr(l, "BUG") || strstr(l, "possible") || strstr(l, "EXT4-fs error") || strstr(l, "I/O error") ||
            strstr(l, "blocked for"))
            printf("LOG %s\n", l), wrong++;
    printf("ROUNDS %d late %d alone %d closed %d waited %d frozen %d read-only %d changed %d WRONG %d\n", round_now, late, alone,
           counts[0], counts[1], counts[2], counts[3], counts[4], wrong);
    puts("DONE");
    fflush(stdout);
    tcdrain(1);
    reboot(RB_POWER_OFF);
    for (;;)
        pause();
}
