// SPDX-License-Identifier: GPL-2.0-or-later
/* What one picture asks of the graphics chip: how many jobs a program hands over, how long each call and each
 * wait takes, and how long the chip's two job slots were busy between two pictures. Lab only, in no build.
 *
 *   echo 1 > /sys/devices/platform/soc/1800000.gpu/profiling      the chip's busy time per program, else 0
 *   BIRD_GPU_FRAME=/tmp/game.gf BIRD_GPU_FRAME_SECONDS=60 LD_PRELOAD=/tmp/gpu-frame.so game ...
 *   tools/a53/gpu_frame.py /tmp/game.gf
 *
 * It stands between the program and the kernel's ioctl, and between the program and eglSwapBuffers. A picture
 * ends at eglSwapBuffers, or at a page flip for a program that never calls it where we can see. It keeps
 * 16 bytes an event in memory of its own and writes the file once, after the seconds are over or when the
 * program ends, so a picture pays two clock reads a call and one small read at its end (the chip's counters).
 * BIRD_GPU_FRAME_ANY=1 takes every device for the chip, for the host test. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

enum { EVENTS = 1 << 20, FDS = 256 };
enum kind { JOB_GEOMETRY = 1, JOB_PIXELS, WAIT_BUFFER, WAIT_SYNC, FLIP, PICTURE, BUSY_PIXELS, BUSY_GEOMETRY };
struct event { uint64_t at; uint32_t took; uint8_t kind, source; uint16_t thread; };

static struct event events[EVENTS];
static unsigned used;               /* only ever grows; a slot is claimed with an atomic add */
static int (*real_ioctl)(int, unsigned long, void *);
static unsigned (*real_swap)(void *, void *);
static void *(*real_dlsym)(void *, const char *);
static signed char chip[FDS];       /* 0 not asked, 1 the chip, -1 something else */
static int chip_fd = -1, any, written, swaps_seen;
static uint64_t first, limit;
static const char *path;
static __thread uint16_t thread;

static uint64_t now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
}

static void note(enum kind kind, uint64_t at, uint64_t took, unsigned source)
{
    unsigned i = __atomic_fetch_add(&used, 1, __ATOMIC_RELAXED);
    if (i >= EVENTS) { __atomic_store_n(&used, EVENTS, __ATOMIC_RELAXED); return; }
    if (!thread) thread = (uint16_t)syscall(SYS_gettid);
    events[i] = (struct event){ at, took > 0xffffffffu ? 0xffffffffu : (uint32_t)took, (uint8_t)kind, (uint8_t)source, thread };
}

static void write_out(void)
{
    /* A helper program that inherits the variables and hands the chip nothing must not empty the game's file. */
    if (!path || !used || __atomic_exchange_n(&written, 1, __ATOMIC_RELAXED)) return;
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
    if (fd < 0) return;
    unsigned n = used > EVENTS ? EVENTS : used;
    const char *p = (const char *)events;
    size_t left = (size_t)n * sizeof *events;
    while (left) {
        ssize_t did = write(fd, p, left);
        if (did <= 0) break;
        p += did, left -= (size_t)did;
    }
    close(fd);
}

__attribute__((constructor)) static void start(void)
{
    path = getenv("BIRD_GPU_FRAME");
    any = getenv("BIRD_GPU_FRAME_ANY") != 0;
    const char *s = getenv("BIRD_GPU_FRAME_SECONDS");
    limit = (uint64_t)(s ? atoi(s) : 60) * 1000000000u;
    atexit(write_out);
}

__attribute__((destructor)) static void stop(void) { write_out(); }

/* "drm-engine-fragment:\t123 ns" in the chip's lines about this program. */
static uint64_t line_ns(const char *text, const char *key)
{
    const char *at = strstr(text, key);
    uint64_t v = 0;
    if (!at) return 0;
    for (at += strlen(key); *at == ' ' || *at == '\t'; at++) {}
    for (; *at >= '0' && *at <= '9'; at++) v = v * 10 + (uint64_t)(*at - '0');
    return v;
}

static void picture(unsigned source)
{
    uint64_t at = now();
    if (written) return;
    if (!first) first = at;
    note(PICTURE, at, 0, source);
    if (chip_fd >= 0) {
        char name[40] = "/proc/self/fdinfo/", text[1024];
        int n = chip_fd, digits = 0, fd;
        char rev[12];
        do rev[digits++] = (char)('0' + n % 10); while (n /= 10);
        for (int i = 0; i < digits; i++) name[18 + i] = rev[digits - 1 - i];
        name[18 + digits] = 0;
        if ((fd = open(name, O_RDONLY | O_CLOEXEC)) >= 0) {
            ssize_t got = read(fd, text, sizeof text - 1);
            close(fd);
            if (got > 0) {
                text[got] = 0;
                /* The absolute counters, in microseconds so that 32 bits last an hour. */
                note(BUSY_PIXELS, at, line_ns(text, "drm-engine-fragment:") / 1000, 0);
                note(BUSY_GEOMETRY, at, line_ns(text, "drm-engine-vertex-tiler:") / 1000, 0);
            }
        }
    }
    if (at - first >= limit) write_out();
}

static int is_chip(int fd)
{
    if (fd < 0 || fd >= FDS) return 0;
    if (!chip[fd]) {
        struct { int major, minor, patch; size_t name_len; char *name; size_t date_len; char *date; size_t desc_len; char *desc; } v = { 0 };
        char name[16] = "";
        v.name = name, v.name_len = sizeof name - 1;
        /* DRM_IOCTL_VERSION */
        chip[fd] = any || (!real_ioctl(fd, 0xc0406400ul, &v) && !strcmp(name, "panfrost")) ? 1 : -1;
        if (chip[fd] == 1) chip_fd = fd;
    }
    return chip[fd] == 1;
}

int ioctl(int fd, unsigned long request, ...)
{
    va_list list;
    va_start(list, request);
    void *arg = va_arg(list, void *);
    va_end(list);
    if (!real_ioctl) real_ioctl = (int (*)(int, unsigned long, void *))dlsym(RTLD_NEXT, "ioctl");
    if (!path || written || ((request >> 8) & 0xff) != 'd') return real_ioctl(fd, request, arg);
    unsigned nr = request & 0xff;
    enum kind kind;
    if (nr == 0x40 && is_chip(fd)) {
        /* struct drm_panfrost_submit: the requirements are the 32 bits at byte 36; bit 0 is a job of pixels. */
        uint32_t needs;
        memcpy(&needs, (const char *)arg + 36, 4);
        kind = needs & 1 ? JOB_PIXELS : JOB_GEOMETRY;
    } else if (nr == 0x41 && is_chip(fd)) kind = WAIT_BUFFER;
    else if (nr == 0xc3 || nr == 0xca) kind = WAIT_SYNC;
    else if (nr == 0xb0 || nr == 0xbc) kind = FLIP;
    else return real_ioctl(fd, request, arg);
    uint64_t before = now();
    int result = real_ioctl(fd, request, arg);
    note(kind, before, now() - before, 0);
    if (kind == FLIP && !swaps_seen) picture(2);
    return result;
}

int close(int fd)
{
    static int (*real_close)(int);
    if (!real_close) real_close = (int (*)(int))dlsym(RTLD_NEXT, "close");
    if (fd >= 0 && fd < FDS) {
        chip[fd] = 0;
        if (fd == chip_fd) chip_fd = -1;
    }
    return real_close(fd);
}

static unsigned swap(void *display, void *surface)
{
    swaps_seen = 1;
    unsigned result = real_swap(display, surface);
    picture(1);
    return result;
}

unsigned eglSwapBuffers(void *display, void *surface)
{
    if (!real_swap) real_swap = (unsigned (*)(void *, void *))dlsym(RTLD_NEXT, "eglSwapBuffers");
    return swap(display, surface);
}

/* SDL asks the library it opened for eglSwapBuffers by name and never meets ours. Answer that question too. */
void *dlsym(void *handle, const char *name)
{
    if (!real_dlsym) {
        static const char *const versions[] = { "GLIBC_2.34", "GLIBC_2.17", "GLIBC_2.2.5" };
        for (unsigned i = 0; i < 3 && !real_dlsym; i++) real_dlsym = (void *(*)(void *, const char *))dlvsym(RTLD_NEXT, "dlsym", versions[i]);
        if (!real_dlsym) _exit(97);
    }
    void *found = real_dlsym(handle, name);
    if (path && found && handle != RTLD_NEXT && !strcmp(name, "eglSwapBuffers") && found != (void *)eglSwapBuffers) {
        real_swap = (unsigned (*)(void *, void *))found;
        return (void *)swap;
    }
    return found;
}
