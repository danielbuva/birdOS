// SPDX-License-Identifier: GPL-2.0-or-later
/* Lab only: what RetroArch does between a tap on Menu and the menu on the panel, step by step.
 *
 *   cc -O2 -shared -fPIC -o menu-path.so menu-path.c -ldl
 *   LD_PRELOAD=/path/menu-path.so retroarch ...
 *
 * Each step is a line in /run/bird/menu-path.log: CLOCK_MONOTONIC in microseconds, the step, how long it
 * took. The Menu button's own events are read beside it, from every input device that has the button. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <pthread.h>
#include <spawn.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

struct pw_stream;
struct pw_thread_loop;
int drmIoctl(int, unsigned long, void *);
int drmModeSetPlane(int, uint32_t, uint32_t, uint32_t, uint32_t, int32_t, int32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t, uint32_t);
int pw_stream_set_active(struct pw_stream *, bool);
int pw_thread_loop_timed_wait(struct pw_thread_loop *, int);

#define NEXT(name) ({ static __typeof__(&name) next; if (!next) next = (__typeof__(&name))dlsym(RTLD_NEXT, #name); next; })

static int out = -1;

static int64_t now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

static void step(int64_t began, const char *what, const char *more)
{
    char line[160];
    int n = snprintf(line, sizeof(line), "%lld %s %.60s %lld\n", (long long)began, what, more, (long long)(now() - began));
    if (out >= 0 && write(out, line, (size_t)n) != n)
        out = -1;
}

static void *buttons(void *unused)
{
    struct pollfd pads[16];
    int n = 0, clock = CLOCK_MONOTONIC;
    (void)unused;
    for (int i = 0; i < 16; i++) {
        unsigned char keys[KEY_MAX / 8 + 1] = { 0 };
        char path[32];
        snprintf(path, sizeof(path), "/dev/input/event%d", i);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0)
            continue;
        if (ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(keys)), keys) < 0 || !(keys[BTN_MODE / 8] >> BTN_MODE % 8 & 1) ||
            ioctl(fd, EVIOCSCLOCKID, &clock)) {
            close(fd);
            continue;
        }
        pads[n++] = (struct pollfd){ fd, POLLIN, 0 };
    }
    while (n && poll(pads, (nfds_t)n, -1) > 0)
        for (int i = 0; i < n; i++) {
            struct input_event e;
            while (read(pads[i].fd, &e, sizeof(e)) == sizeof(e))
                if (e.type == EV_KEY && e.code == BTN_MODE)
                    step((int64_t)e.input_event_sec * 1000000 + e.input_event_usec, "MENU", e.value ? "down" : "up");
        }
    return NULL;
}

__attribute__((constructor)) static void begin(void)
{
    pthread_t thread;
    out = open("/run/bird/menu-path.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0644);
    if (!pthread_create(&thread, NULL, buttons, NULL))
        pthread_detach(thread);
}

int posix_spawn(pid_t *pid, const char *path, const posix_spawn_file_actions_t *files, const posix_spawnattr_t *how,
                char *const arguments[], char *const environment[])
{
    int64_t t = now();
    int result = NEXT(posix_spawn)(pid, path, files, how, arguments, environment);
    step(t, "start-program", path);
    return result;
}

/* The menu's words to RetroArch, and back. */
ssize_t recv(int fd, void *buffer, size_t size, int flags)
{
    ssize_t n = NEXT(recv)(fd, buffer, size, flags);
    char word[32];
    if (n > 0 && n < 200) {
        snprintf(word, sizeof(word), "%.*s", (int)strcspn(buffer, "\t"), (char *)buffer);
        step(now(), "hears", word);
    }
    return n;
}

ssize_t send(int fd, const void *buffer, size_t size, int flags)
{
    char word[32];
    snprintf(word, sizeof(word), "%.*s", size < 8 ? (int)size : 8, (const char *)buffer);
    word[strcspn(word, "\t")] = 0;
    step(now(), "says", word);
    return NEXT(send)(fd, buffer, size, flags);
}

int drmIoctl(int fd, unsigned long request, void *argument)
{
    int64_t t = now();
    int result = NEXT(drmIoctl)(fd, request, argument);
    if ((request & 0xff) == 0xb2)
        step(t, "memory", "for a picture");
    return result;
}

int drmModeSetPlane(int fd, uint32_t plane, uint32_t crtc, uint32_t fb, uint32_t flags,
                    int32_t x, int32_t y, uint32_t w, uint32_t h, uint32_t sx, uint32_t sy, uint32_t sw, uint32_t sh)
{
    int64_t t = now();
    int result = NEXT(drmModeSetPlane)(fd, plane, crtc, fb, flags, x, y, w, h, sx, sy, sw, sh);
    step(t, "plane", fb ? "on" : "off");
    return result;
}

int pw_stream_set_active(struct pw_stream *stream, bool active)
{
    int64_t t = now();
    int result = NEXT(pw_stream_set_active)(stream, active);
    step(t, "sound", active ? "on" : "off");
    return result;
}

int pw_thread_loop_timed_wait(struct pw_thread_loop *loop, int seconds)
{
    int64_t t = now();
    int result = NEXT(pw_thread_loop_timed_wait)(loop, seconds);
    if (now() - t > 500)
        step(t, "sound", "waited");
    return result;
}
