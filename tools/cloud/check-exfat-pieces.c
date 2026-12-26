// SPDX-License-Identifier: GPL-2.0-or-later
/* PID 1 in the guest of check-exfat-pieces.py: seed=N, /dev/vda exFAT. The same seed does the same things in
 * the same order on every kernel. With read=1 the files are there already and are only read. */
#define _GNU_SOURCE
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
#include <sys/statvfs.h>
#include <unistd.h>

enum { FILES = 5, BLOCK = 4096 };
static unsigned char body[BLOCK], back[BLOCK * 16];
static long cluster, length[FILES];

static void fail(const char *what, long a, long b)
{
    printf("NO %s %ld %ld errno %d\n", what, a, b, errno);
}

static long around(long n) { return n ? random() % n : 0; }

static void drop(void)
{
    int fd = open("/proc/sys/vm/drop_caches", O_WRONLY);
    sync();
    write(fd, "3", 1);
    close(fd);
}

/* Every 4 KB say which file and which place they are. */
static const unsigned char *block(long file, long at)
{
    unsigned long v = (file + 1) * 1000003ul + at * 7919ul;
    for (size_t i = 0; i < sizeof body; i += 8) {
        v = v * 6364136223846793005ul + 1442695040888963407ul;
        memcpy(body + i, &v, 8);
    }
    return body;
}

static const char *name(long file)
{
    static char path[40];
    snprintf(path, sizeof path, "/m/f%ld", file);
    return path;
}

static void append(long file, long blocks)
{
    int fd = open(name(file), O_WRONLY | O_CREAT | O_APPEND, 0644);
    while (blocks--)
        if (write(fd, block(file, length[file]), BLOCK) != BLOCK)
            fail("append", file, length[file]);
        else
            length[file]++;
    if (fsync(fd))
        fail("fsync", file, 0);
    close(fd);
}

/* The longest run of free clusters, from the bitmap on the card, which mkfs.exfat puts first. */
static long free_run(void)
{
    unsigned char boot[512];
    unsigned int heap, count;
    long most = 0, run = 0;
    int fd = open("/dev/vda", O_RDONLY);
    pread(fd, boot, sizeof boot, 0);
    memcpy(&heap, boot + 88, 4), memcpy(&count, boot + 92, 4);
    unsigned char *map = malloc(count / 8 + 1);
    if (pread(fd, map, count / 8 + 1, (long)heap << boot[108]) != count / 8 + 1 || !(*map & 1))
        fail("bitmap", heap, count);
    for (unsigned int i = 0; i < count; i++) {
        run = map[i / 8] >> (i % 8) & 1 ? 0 : run + 1;
        if (run > most)
            most = run;
    }
    free(map);
    close(fd);
    return most;
}

/* How many pieces, and the first block. */
static long pieces(const char *path, long *first)
{
    int fd = open(path, O_RDONLY), step;
    struct stat s;
    long found = 0, last = 0;
    if (fd < 0 || fstat(fd, &s) || ioctl(fd, FIGETBSZ, &step))
        return -1;
    for (long i = 0; i < (s.st_size + cluster - 1) / cluster; i++) {
        int at = i * (cluster / step);
        if (ioctl(fd, FIBMAP, &at) || !at)
            return -1;
        if (!i)
            *first = at;
        found += at != last + cluster / step;
        last = at;
    }
    close(fd);
    return found;
}

static void disk(unsigned long *reads, unsigned long *sectors)
{
    FILE *f = fopen("/sys/block/vda/stat", "r");
    if (fscanf(f, "%lu %*u %lu", reads, sectors) != 2)
        fail("stat", 0, 0);
    fclose(f);
}

static void look(int expect)
{
    unsigned long before[2], after[2], reads = 0, sectors = 0;
    for (long file = 0; file < FILES; file++) {
        struct stat s;
        if (stat(name(file), &s)) {
            printf("NAMELESS %ld %d\n", file, errno);
            continue;
        }
        length[file] = s.st_size / BLOCK;
        for (int round = 0; round < 3; round++) {
            drop();
            int fd = open(name(file), O_RDONLY);
            long at = round ? around(length[file]) : length[file] - 1;
            pread(fd, back, BLOCK, 0);
            disk(&before[0], &before[1]);
            errno = 0;
            long got = pread(fd, back, BLOCK, at * BLOCK);
            disk(&after[0], &after[1]);
            reads += after[0] - before[0];
            sectors += after[1] - before[1];
            if (got != BLOCK || memcmp(back, block(file, at), BLOCK))
                printf("%s f%ld at %ld: %ld errno %d\n", expect ? "NO" : "BAD", file, at, got, errno);
            for (int k = 0; k < 12; k++) {
                long many = 1 + around(16);
                at = around(length[file]);
                if (many > length[file] - at)
                    many = length[file] - at;
                errno = 0;
                got = pread(fd, back, many * BLOCK, at * BLOCK);
                for (long i = 0; i < many; i++)
                    if (got < (i + 1) * BLOCK || memcmp(back + i * BLOCK, block(file, at + i), BLOCK)) {
                        printf("%s f%ld at %ld+%ld: %ld errno %d\n", expect ? "NO" : "BAD", file, at, i, got, errno);
                        break;
                    }
            }
            close(fd);
        }
        /* Whole, in order. */
        drop();
        int fd = open(name(file), O_RDONLY);
        for (long i = 0; i < length[file]; i++)
            if (read(fd, back, BLOCK) != BLOCK || memcmp(back, block(file, i), BLOCK)) {
                printf("%s f%ld whole %ld errno %d\n", expect ? "NO" : "BAD", file, i, errno);
                break;
            }
        close(fd);
    }
    printf("READS %lu %lu\n", reads, sectors);
}

/* A length given at once: how many pieces, and does it hold what is written? */
static long reserve(const char *what, long clusters, long *first)
{
    int fd = open("/m/new", O_RDWR | O_CREAT | O_TRUNC, 0644);
    long found = -1, most;
    fsync(fd);
    most = free_run();
    if (ftruncate(fd, clusters * cluster)) {
        printf("PIECES %s, %ld clusters, longest run %ld: errno %d\n", what, clusters, most, errno);
    } else {
        fsync(fd);
        for (long i = 0; i < clusters * cluster / BLOCK; i++)
            if (pwrite(fd, block(99, i), BLOCK, i * BLOCK) != BLOCK)
                fail("write new", i, 0);
        fsync(fd);
        found = pieces("/m/new", first);
        printf("PIECES %s, %ld clusters, longest run %ld: %ld\n", what, clusters, most, found);
        drop();
        for (long i = 0; i < clusters * cluster / BLOCK; i++)
            if (pread(fd, back, BLOCK, i * BLOCK) != BLOCK || memcmp(back, block(99, i), BLOCK)) {
                fail("read new", i, 0);
                break;
            }
    }
    close(fd);
    return found;
}

static void away(const char *path)
{
    if (unlink(path))
        fail(path, 0, 0);
    sync();
    sync();
}

int main(void)
{
    char line[1024] = "", *at;
    struct statvfs v;
    long first = 0;
    mkdir("/proc", 0755), mkdir("/sys", 0755), mkdir("/m", 0755), mkdir("/dev", 0755);
    mount("proc", "/proc", "proc", 0, 0), mount("sys", "/sys", "sysfs", 0, 0), mount("dev", "/dev", "devtmpfs", 0, 0);
    int fd = open("/proc/cmdline", O_RDONLY);
    read(fd, line, sizeof line - 1);
    srandom((at = strstr(line, "seed=")) ? atoi(at + 5) : 1);
    setvbuf(stdout, 0, _IONBF, 0);
    klogctl(8, 0, 1); /* the kernel's lines would come in the middle of ours */
    if (mount("/dev/vda", "/m", "exfat", 0, 0)) {
        fail("mount", 0, 0);
    } else if (strstr(line, "read=1")) {
        look(0);
    } else {
        statvfs("/m", &v);
        cluster = v.f_bsize;
        long per = cluster / BLOCK ? cluster / BLOCK : 1;
        /* Files that grow in turn, so that each lies in many pieces. */
        for (int i = 0; i < 260; i++)
            append(around(FILES), per * (1 + around((around(4) ? 3 : 40) * (cluster > BLOCK ? 1 : 8))));
        look(1);
        if (cluster >= BLOCK) {
            /* A hole between two files, asked for whole and one cluster more. */
            long need = 20 + around(60);
            reserve("for a hole", need, &first);
            if (rename("/m/new", "/m/hole"))
                fail("rename", 0, 0);
            append(0, per * 3);
            away("/m/hole");
            reserve("one more than the hole", need + 1, &first);
            away("/m/new");
            reserve("the hole", need, &first);
            away("/m/new");
            /* Nothing but single free clusters and a run of 9. */
            statvfs("/m", &v);
            if (v.f_bfree > 200) {
                fd = open("/m/rest", O_WRONLY | O_CREAT, 0644);
                if (ftruncate(fd, (v.f_bfree - 200) * cluster))
                    fail("rest", v.f_bfree, 0);
                fsync(fd);
                close(fd);
                statvfs("/m", &v);
            }
            long many = v.f_bfree;
            for (long i = 0; i < many; i++) {
                char path[40];
                snprintf(path, sizeof path, "/m/s%ld", i);
                fd = open(path, O_WRONLY | O_CREAT, 0644);
                if (write(fd, "x", 1) != 1) { /* full: the folder grew too */
                    close(fd);
                    unlink(path);
                    many = i;
                    break;
                }
                close(fd);
            }
            sync();
            for (long i = 1; i < many && i < 60; i += 2) {
                char path[40];
                snprintf(path, sizeof path, "/m/s%ld", i);
                unlink(path);
            }
            for (long i = 70; i < many && i < 79; i++) {
                char path[40];
                snprintf(path, sizeof path, "/m/s%ld", i);
                unlink(path);
            }
            sync(), sync();
            statvfs("/m", &v);
            printf("FREE %ld\n", (long)v.f_bfree);
            reserve("the longest run", free_run(), &first);
            away("/m/new");
            reserve("scattered", 12, &first);
            away("/m/new");
            statvfs("/m", &v);
            reserve("all that is free", v.f_bfree, &first);
            away("/m/new");
            reserve("more than is free", v.f_bfree + 1, &first);
            unlink("/m/new");
        }
        look(1);
    }
    if (umount("/m"))
        fail("umount", 0, 0);
    static char log[1 << 20];
    int size = klogctl(3, log, sizeof log - 1);
    for (char *one = strtok(size > 0 ? log : 0, "\n"); one; one = strtok(0, "\n"))
        if (strstr(one, "exFAT-fs") || strstr(one, "BUG") || strstr(one, "WARN"))
            puts(strchr(one, ']') ? strchr(one, ']') + 2 : one);
    printf("DONE\n");
    sync();
    reboot(RB_POWER_OFF);
    for (;;)
        pause();
}
