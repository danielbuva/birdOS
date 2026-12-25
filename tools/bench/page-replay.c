/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Which parts of a file a game's start needed, and reading just those in one go the next time:
 * does one long read ahead of the loader beat reading block by block as programs ask?
 * The idea of ureadahead, for the one file that matters here, /flash/SYSTEM. Laboratory only.
 *
 *   page-replay save FILE >LIST      the stretches of FILE that are in memory now
 *   page-replay play FILE LIST       read them, in the file's order
 *   page-replay wait FILE LIST       the same, once a game is asked for
 *   aarch64-linux-gnu-gcc -O2 -static tools/bench/page-replay.c -o page-replay
 *
 * Trial: start from memory, start the game, `save` after its picture. In the next starts run
 * `wait` beside game-start. Stretches closer than 64 KB are read as one: one command costs
 * about as much as 8 KB, and one unwanted page is cheaper than a second request. */
#define _GNU_SOURCE
#include <fcntl.h>
#include <glob.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define JOIN (64 << 10)

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static int save(const char *path)
{
    size_t page = (size_t)sysconf(_SC_PAGESIZE);
    struct stat s;
    int file = open(path, O_RDONLY | O_CLOEXEC);
    if (file < 0 || fstat(file, &s) || !s.st_size)
        return perror(path), 1;
    size_t pages = ((size_t)s.st_size + page - 1) / page;
    void *at = mmap(NULL, (size_t)s.st_size, PROT_READ, MAP_SHARED, file, 0);
    unsigned char *in = malloc(pages);
    if (at == MAP_FAILED || !in || mincore(at, (size_t)s.st_size, in))
        return perror(path), 1;
    unsigned long long from = 0, end = 0, total = 0;
    for (size_t i = 0; i <= pages; i++) {
        unsigned long long here = (unsigned long long)i * page;
        if (i < pages && !(in[i] & 1))
            continue;
        if (end && (i == pages || here - end > JOIN)) {
            printf("%llu %llu\n", from, end - from);
            total += end - from;
            end = 0;
        }
        if (i < pages) {
            if (!end)
                from = here;
            end = here + page;
        }
    }
    fprintf(stderr, "%llu KB\n", total >> 10);
    return 0;
}

static int play(const char *path, const char *list, int wait)
{
    static char buffer[1 << 20];
    int file = open(path, O_RDONLY | O_CLOEXEC);
    FILE *lines = fopen(list, "r");
    if (file < 0 || !lines)
        return perror(file < 0 ? path : list), 1;
    posix_fadvise(file, 0, 0, POSIX_FADV_RANDOM);    /* Only what the list says. */
    for (double until = now() + 30e3; wait; usleep(2000)) {
        glob_t g;
        if (!glob("/run/bird/content-runner-*.state", 0, NULL, &g))
            break;
        if (now() > until)
            return fputs("page-replay: no game was asked for\n", stderr), 1;
    }
    double began = now();
    unsigned long long from, length, total = 0;
    while (fscanf(lines, "%llu %llu", &from, &length) == 2)
        while (length) {
            ssize_t got = pread(file, buffer, length < sizeof buffer ? length : sizeof buffer, (off_t)from);
            if (got <= 0)
                break;
            from += (size_t)got;
            total += (size_t)got;
            length -= (size_t)got < length ? (size_t)got : length;
        }
    printf("read %llu KB from %.1f to %.1f\n", total >> 10, began, now());
    return 0;
}

int main(int argc, char **argv)
{
    if (argc == 3 && !strcmp(argv[1], "save"))
        return save(argv[2]);
    if (argc == 4 && (!strcmp(argv[1], "play") || !strcmp(argv[1], "wait")))
        return play(argv[2], argv[3], *argv[1] == 'w');
    return 2;
}
