/* SPDX-License-Identifier: GPL-2.0-or-later */
/* A game's start as seen from beside it: its pictures on the panel, its sound, and what
 * RetroArch was doing meanwhile. Laboratory only: no build contains it.
 *
 *   game-start SECONDS [stop PROGRAM WORD | watch PROGRAM...] >FILE
 *   aarch64-linux-gnu-gcc -O2 -static -pthread tools/bench/game-start.c -o game-start
 *
 * Start it before the game, for instance from the end of a trial's early archive. Every time
 * is in ms since Linux began, as /proc/uptime. Lines:
 *   picture AT FB plain|drawn     the panel shows another buffer, seen at the refresh after it
 *   sound AT RUNNING              the card's stream changed its state
 *   retroarch AT                  the process is there; core AT PATH, game AT PATH: opened by it.
 *                                 With "watch ppsspp bird-kiosk" each of these instead, and the first is the one followed
 *   work AT ran R waited W blocked B faults F read K card C
 *        every 50 ms: its main thread's ms on a processor and waiting for one, samples of 2 ms
 *        in which it slept in an uninterruptible wait, most of them for the card, all the
 *        process's page faults that had to wait for the card, KB it read from there, and KB that anybody
 *        read since Linux began. Our kernel keeps no W and no K, and R only in steps of 10 ms: then W is 0 and K is 0
 *   stopped AT PID                with "stop bird-ready unpack": the program with that first argument got TERM once a game was asked for
 *                                 (/run/bird/content-runner-*.state), to see what sharing the card costs
 * The sampler takes about 3 % of one core, the same in every arm. */
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <fcntl.h>
#include <glob.h>
#include <pthread.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

static double now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_BOOTTIME, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static double until;

static int slurp(const char *path, char *to, size_t space)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC);
    ssize_t got = fd < 0 ? -1 : read(fd, to, space - 1);
    if (fd >= 0)
        close(fd);
    to[got > 0 ? got : 0] = 0;
    return got > 0;
}

/* Kernel interfaces, as in include/uapi/drm/drm.h and drm_mode.h. */
struct vblank { uint32_t type, sequence; uint64_t signal, pad; };
struct crtc { uint64_t connectors; uint32_t count, id, fb, x, y, gamma, valid; char mode[68]; };
struct resources { uint64_t fbs, crtcs, connectors, encoders; uint32_t n[4], limits[4]; };
struct buffer { uint32_t fb, width, height, format, flags, handles[4], pitches[4], offsets[4]; uint64_t modifiers[4]; };
struct prime { uint32_t handle, flags; int32_t fd; };
#define DROP_MASTER _IO('d', 0x1f)
#define WAIT_VBLANK _IOWR('d', 0x3a, struct vblank)
#define PRIME_FD _IOWR('d', 0x2d, struct prime)
#define GET_RESOURCES _IOWR('d', 0xa0, struct resources)
#define GET_CRTC _IOWR('d', 0xa1, struct crtc)
#define GET_FB2 _IOWR('d', 0xce, struct buffer)
_Static_assert(sizeof(struct vblank) == 24 && sizeof(struct crtc) == 104 && sizeof(struct buffer) == 104 &&
               sizeof(struct resources) == 64, "as the kernel has them");

/* Whether every looked-at pixel is the same. */
static const char *drawn(int card, uint32_t fb)
{
    struct buffer b = { .fb = fb };
    struct prime p = { .flags = O_CLOEXEC, .fd = -1 };
    const char *what = "unread";
    if (ioctl(card, GET_FB2, &b) || !b.handles[0])
        return what;
    p.handle = b.handles[0];
    size_t size = b.offsets[0] + (size_t)b.pitches[0] * b.height;
    if (!ioctl(card, PRIME_FD, &p)) {
        const uint8_t *at = mmap(NULL, size, PROT_READ, MAP_SHARED, p.fd, 0);
        if (at != MAP_FAILED) {
            const uint32_t *first = (const uint32_t *)(at + b.offsets[0]);
            what = "plain";
            for (uint32_t y = 0; y < b.height && *what == 'p'; y += 24)
                for (uint32_t x = 0; x < b.pitches[0] / 4; x += 24)
                    if (((const uint32_t *)(at + b.offsets[0] + (size_t)y * b.pitches[0]))[x] != *first) {
                        what = "drawn";
                        break;
                    }
            munmap((void *)at, size);
        }
        close(p.fd);
    }
    return what;    /* The handle stays with this program, which ends soon. */
}

static void *panel(void *none)
{
    int card = -1;
    struct resources r = { 0 };
    uint32_t ids[8] = { 0 }, last = ~0u, seen = 0;
    char path[32];
    (void)none;
    while (now() < until && !ids[0]) {    /* The card with a screen, once its driver is there. */
        for (int i = 0; i < 3 && !ids[0]; i++) {
            snprintf(path, sizeof path, "/dev/dri/card%d", i);
            if ((card = open(path, O_RDWR | O_CLOEXEC)) < 0)
                continue;
            ioctl(card, DROP_MASTER, 0);
            r = (struct resources){ .crtcs = (uintptr_t)ids, .n = { 0, 8 } };
            if (ioctl(card, GET_RESOURCES, &r) || !r.n[1]) {
                ids[0] = 0;
                close(card);
            }
        }
        if (!ids[0])
            usleep(5000);
    }
    while (now() < until && ids[0]) {
        struct vblank v = { .type = 1, .sequence = 1 };
        struct crtc c = { .id = ids[0] };
        if (ioctl(card, WAIT_VBLANK, &v))
            usleep(4000);    /* The panel is off. */
        double at = now();
        if (ioctl(card, GET_CRTC, &c) || c.fb == last)
            continue;
        last = c.fb;
        if (seen++ < 60)
            printf("picture %.1f %u %s\n", at, last, last ? drawn(card, last) : "none");
    }
    return NULL;
}

static void *sound(void *none)
{
    char text[512], last[24] = "";
    (void)none;
    for (; now() < until; usleep(4000)) {
        if (!slurp("/proc/asound/card0/pcm0p/sub0/status", text, sizeof text))
            continue;
        text[strcspn(text, "\n")] = 0;
        if (strncmp(text, last, sizeof last - 1)) {
            snprintf(last, sizeof last, "%.23s", text);
            printf("sound %.1f %s\n", now(), last);
        }
    }
    return NULL;
}

static pid_t find(const char *name, const char *word)
{
    DIR *all = opendir("/proc");
    pid_t found = 0;
    for (struct dirent *e; all && !found && (e = readdir(all));) {
        char path[300], text[32];
        if (!isdigit((unsigned char)*e->d_name))
            continue;
        snprintf(path, sizeof path, "/proc/%s/comm", e->d_name);
        if (slurp(path, text, sizeof text) && (text[strcspn(text, "\n")] = 0, !strcmp(text, name))) {
            char line[256];
            snprintf(path, sizeof path, "/proc/%s/cmdline", e->d_name);
            if (!word || (slurp(path, line, sizeof line) && !strcmp(line + strlen(line) + 1, word)))
                found = atoi(e->d_name);
        }
    }
    if (all)
        closedir(all);
    return found;
}

/* What it has opened or mapped of a core and a game. */
static void look(pid_t pid, int *core, int *game)
{
    static char maps[1 << 18];
    char path[64], *at;
    snprintf(path, sizeof path, "/proc/%d/maps", pid);
    int fd = *core ? -1 : open(path, O_RDONLY | O_CLOEXEC);
    size_t got = 0;
    for (ssize_t n; fd >= 0 && (n = read(fd, maps + got, sizeof maps - 1 - got)) > 0;)
        got += (size_t)n;
    if (fd >= 0) {
        close(fd);
        maps[got] = 0;
        if ((at = strstr(maps, "_libretro.so"))) {
            char *from = at;
            while (from > maps && from[-1] != ' ')
                from--;
            printf("core %.1f %.*s\n", now(), (int)(at + 12 - from), from);
            *core = 1;
        }
    }
    for (int i = 3; !*game && i < 64; i++) {
        char file[512];
        snprintf(path, sizeof path, "/proc/%d/fd/%d", pid, i);
        ssize_t n = readlink(path, file, sizeof file - 1);
        if (n > 0 && (file[n] = 0, strstr(file, "/roms/"))) {
            printf("game %.1f %s\n", now(), file);
            *game = 1;
        }
    }
}

int main(int argc, char **argv)
{
    pthread_t a, b;
    bool stops = argc == 5 && !strcmp(argv[2], "stop"), watches = argc > 3 && argc < 12 && !strcmp(argv[2], "watch");
    if (argc != 2 && !stops && !watches)
        return 2;
    const char *names[9] = { "retroarch" };    /* ends with NULL */
    for (int i = 3; watches && i < argc; i++)
        names[i - 3] = argv[i];
    setvbuf(stdout, NULL, _IOLBF, 0);
    until = now() + atof(argv[1]) * 1e3;
    pthread_create(&a, NULL, panel, NULL);
    pthread_create(&b, NULL, sound, NULL);
    const char *victim = stops ? argv[3] : NULL;
    pid_t pid = 0;
    int core = 0, game = 0, blocked = 0;
    double next = 0;
    for (unsigned turn = 0; now() < until; turn++, usleep(2000)) {
        glob_t g;
        if (victim && turn % 2 == 0 && !glob("/run/bird/content-runner-*.state", 0, NULL, &g)) {
            pid_t other = find(victim, argv[4]);
            if (other)
                kill(other, SIGTERM);
            printf("stopped %.1f %d\n", now(), other);
            victim = NULL;
            globfree(&g);
        }
        for (int i = 0; turn % 5 == 0 && i < 8; i++) {
            pid_t one = names[i] && *names[i] ? find(names[i], NULL) : 0;
            if (!one)
                continue;
            printf("%s %.1f\n", names[i], now());
            names[i] = "";
            if (!i)
                pid = one;
        }
        if (!pid)
            continue;
        char path[64], text[1024], *at;
        unsigned long faults = 0;
        snprintf(path, sizeof path, "/proc/%d/stat", pid);
        if (!slurp(path, text, sizeof text))
            break;
        if ((at = strrchr(text, ')')))
            blocked += at[2] == 'D';
        if (turn % 4 == 0 && (!core || !game))
            look(pid, &core, &game);
        if (now() < next)
            continue;
        next = now() + 50;
        if (at)
            sscanf(at + 2, "%*c %*d %*d %*d %*d %*d %*u %*u %*u %lu", &faults);
        unsigned long long ran = 0, waited = 0, bytes = 0, sectors = 0;
        unsigned long user = 0, kernel = 0;
        if (at)
            sscanf(at + 2, "%*c %*d %*d %*d %*d %*d %*u %*u %*u %*u %*u %lu %lu", &user, &kernel);
        snprintf(path, sizeof path, "/proc/%d/task/%d/schedstat", pid, pid);
        if (slurp(path, text, sizeof text))
            sscanf(text, "%llu %llu", &ran, &waited);
        else
            ran = (user + kernel) * 10000000ull;
        snprintf(path, sizeof path, "/proc/%d/io", pid);
        if (slurp(path, text, sizeof text) && (at = strstr(text, "\nread_bytes: ")))
            bytes = strtoull(at + 13, NULL, 10);
        if (slurp("/sys/block/mmcblk0/stat", text, sizeof text))
            sscanf(text, "%*u %*u %llu", &sectors);
        printf("work %.1f ran %.1f waited %.1f blocked %d faults %lu read %llu card %llu\n",
               now(), ran / 1e6, waited / 1e6, blocked, faults, bytes >> 10, sectors / 2);
    }
    pthread_join(a, NULL);
    pthread_join(b, NULL);
    return 0;
}
