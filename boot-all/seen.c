// SPDX-License-Identifier: GPL-2.0-or-later
/* What a start has read by a moment: the card's bytes every 5 ms until then, then every
 * file of SYSTEM of which something is in memory, with its blocks of 128 KiB.
 * seen MS OUT      MS of Linux's clock. It only looks: mincore brings nothing in. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <ftw.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static FILE *out;
static dev_t device;

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static int look(const char *name, const struct stat *st, int type, struct FTW *f)
{
    static unsigned char there[1 << 16];
    (void)f;
    if (type != FTW_F || !S_ISREG(st->st_mode) || !st->st_size || st->st_dev != device)
        return 0;
    size_t pages = (st->st_size + 4095) >> 12;
    if (pages > sizeof there)
        return 0;
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return 0;
    void *at = mmap(NULL, st->st_size, PROT_READ, MAP_SHARED, fd, 0);
    if (at != MAP_FAILED && !mincore(at, st->st_size, there)) {
        size_t all = 0;
        for (size_t n = 0; n < pages; n++)
            all += there[n] & 1;
        if (all) {
            fprintf(out, "file %s %lld %zu", name, (long long)st->st_size, all);
            for (size_t block = 0; block << 5 < pages; block++) {
                unsigned in = 0;
                for (size_t n = block << 5; n < pages && n < (block + 1) << 5; n++)
                    in += there[n] & 1;
                if (in)
                    fprintf(out, " %zu:%u", block, in);
            }
            fputc('\n', out);
        }
    }
    if (at != MAP_FAILED)
        munmap(at, st->st_size);
    close(fd);
    return 0;
}

int main(int argc, char **argv)
{
    struct stat st;
    if (argc != 3 || !(out = fopen(argv[2], "we")) || stat("/usr", &st))
        return 2;
    device = st.st_dev;
    double until = atof(argv[1]);
    int stat_file = open("/sys/block/mmcblk0/stat", O_RDONLY | O_CLOEXEC);
    char text[256];
    while (now() < until) {
        ssize_t n = pread(stat_file, text, sizeof text - 1, 0);
        unsigned long long reads, merged, sectors, ms, w, wm, ws, wt, flying, busy;
        text[n > 0 ? n : 0] = 0;
        if (sscanf(text, "%llu %llu %llu %llu %llu %llu %llu %llu %llu %llu", &reads, &merged, &sectors, &ms, &w, &wm, &ws, &wt, &flying, &busy) == 10)
            fprintf(out, "card %.1f %llu %llu %llu %llu\n", now(), reads, sectors / 2, busy, ws / 2);
        usleep(5000);
    }
    fprintf(out, "look %.1f\n", now());
    nftw("/usr", look, 32, FTW_PHYS | FTW_MOUNT);
    fprintf(out, "done %.1f\n", now());
    return fclose(out) != 0;
}
