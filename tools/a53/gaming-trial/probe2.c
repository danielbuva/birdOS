// Private copy of tools/a53/retroarch-probe.c: adds the framebuffer id and key code.
// Lab only. Load into one direct AArch64 RetroArch process on an isolated
// save tree. No event payloads, ROM names or user paths are collected.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include <sys/syscall.h>
#include <unistd.h>

#ifdef BIRD_PRESS_CAPTURE
#define MARK_CLOCK CLOCK_MONOTONIC
#else
#define MARK_CLOCK CLOCK_BOOTTIME
#endif

struct point { uint64_t ns; uint32_t arg; char kind; };
static struct point points[65536];
static _Atomic unsigned used;
static int output = -1;
static pid_t owner;

static void mark2(char kind, uint32_t arg)
{
    struct timespec t;
    int saved = errno;
    if (!clock_gettime(MARK_CLOCK, &t)) {
        unsigned i = atomic_fetch_add_explicit(&used, 1, memory_order_relaxed);
        if (i < sizeof(points) / sizeof(*points))
            points[i] = (struct point){1000000000ULL * t.tv_sec + t.tv_nsec, arg, kind};
    }
    errno = saved;
}

static void mark(char kind) { mark2(kind, 0); }

static int (*flip)(int, uint32_t, uint32_t, uint32_t, void *);
static int (*handle)(int, void *);
static long (*pcm)(void *, const void *, unsigned long);
static int (*pulse)(void *, const void *, size_t, void (*)(void *), int64_t, int);
static ssize_t (*original_read)(int, void *, size_t);

__attribute__((constructor)) static void begin(void)
{
    owner = getpid();
    original_read = dlsym(RTLD_NEXT, "read");
    flip = dlsym(RTLD_NEXT, "drmModePageFlip");
    handle = dlsym(RTLD_NEXT, "drmHandleEvent");
    pcm = dlsym(RTLD_NEXT, "snd_pcm_writei");
    pulse = dlsym(RTLD_NEXT, "pa_stream_write");
    if (!flip || !handle || !original_read)   /* some builds have neither ALSA nor PulseAudio */
        _exit(125);
    output = open("/run/bird-lab/trace", O_CREAT | O_EXCL | O_CLOEXEC | O_WRONLY, 0600);
    mark('S');
}

__attribute__((destructor)) static void finish(void)
{
    if (getpid() != owner || output < 0)
        return;
#ifdef BIRD_PRESS_CAPTURE
    bird_write_costs();
#endif
    FILE *f = fdopen(output, "w");
    if (!f)
        return;
    unsigned n = atomic_load(&used);
    if (n <= sizeof(points) / sizeof(*points))
        for (unsigned i = 0; i < n; i++)
            fprintf(f, "%c %llu %u\n", points[i].kind, (unsigned long long)points[i].ns, points[i].arg);
    fprintf(f, "end %u\n", n);
    fclose(f);
}

int drmModePageFlip(int fd, uint32_t crtc, uint32_t fb, uint32_t flags, void *cookie)
{
    int rc = flip(fd, crtc, fb, flags, cookie);
    mark2(rc ? 'F' : 'Q', fb);
    return rc;
}

/* A flip's own time, from the kernel's event ('V', its number the refresh count). The
 * program may read the event much later: with a spare picture, not before its next
 * one ('D'). */
struct context {    /* drmEventContext up to version 2 */
    int version;
    void (*vblank)(int, unsigned, unsigned, unsigned, void *);
    void (*flipped)(int, unsigned, unsigned, unsigned, void *);
};
static void (*flipped)(int, unsigned, unsigned, unsigned, void *);

static void on_flip(int fd, unsigned frame, unsigned sec, unsigned usec, void *data)
{
    unsigned i = atomic_fetch_add_explicit(&used, 1, memory_order_relaxed);
    uint64_t ns = 1000000000ULL * sec + 1000ULL * usec;
#ifndef BIRD_PRESS_CAPTURE
    struct timespec up, mono;
    clock_gettime(MARK_CLOCK, &up);
    clock_gettime(CLOCK_MONOTONIC, &mono);
    ns += 1000000000LL * (up.tv_sec - mono.tv_sec) + (up.tv_nsec - mono.tv_nsec);
#endif
    if (i < sizeof(points) / sizeof(*points))
        points[i] = (struct point){ns, frame, 'V'};
    flipped(fd, frame, sec, usec, data);
}

int drmHandleEvent(int fd, void *context)
{
    struct context *c = context;
    if (c->version >= 2 && c->flipped && c->flipped != on_flip) {
        flipped = c->flipped;
        c->flipped = on_flip;
    }
    int rc = handle(fd, context);
    mark(rc ? 'E' : 'D');
    return rc;
}

long snd_pcm_writei(void *stream, const void *data, unsigned long frames)
{
    long rc = pcm(stream, data, frames);
    if (rc > 0 || rc == -EPIPE)
        mark(rc > 0 ? 'A' : 'X');
    return rc;
}

int pa_stream_write(void *stream, const void *data, size_t bytes,
                    void (*release)(void *), int64_t offset, int seek)
{
    int rc = pulse(stream, data, bytes, release, offset, seek);
    if (!rc && bytes)
        mark('P');
    return rc;
}

ssize_t read(int fd, void *buf, size_t size)
{
    if (!original_read)
        return syscall(SYS_read, fd, buf, size);
    ssize_t n = original_read(fd, buf, size);
    // Key edges in the pinned udev joypad batch.
    if (size == 32 * sizeof(struct input_event) && n > 0) {
        const struct input_event *e = buf;
        for (size_t i = 0; i < (size_t)n / sizeof(*e); i++)
            if (e[i].type == EV_KEY && e[i].value == 1)
                mark2('I', e[i].code);
#ifdef BIRD_PRESS_CAPTURE
            else if (e[i].type == EV_KEY && e[i].value == 0)
                mark2('U', e[i].code);
#endif
    }
    return n;
}

/* The game now ends with _exit once its save is handed over. */
void _exit(int code)
{
    finish();
    syscall(SYS_exit_group, code);
    __builtin_unreachable();
}
