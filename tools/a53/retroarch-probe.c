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

struct point { uint64_t ns; char kind; };
static struct point points[32768];
static _Atomic unsigned used;
static int output = -1;
static pid_t owner;

static void mark(char kind)
{
    struct timespec t;
    int saved = errno;
    if (!clock_gettime(CLOCK_BOOTTIME, &t)) {
        unsigned i = atomic_fetch_add_explicit(&used, 1, memory_order_relaxed);
        if (i < sizeof(points) / sizeof(*points))
            points[i] = (struct point){1000000000ULL * t.tv_sec + t.tv_nsec, kind};
    }
    errno = saved;
}

static int (*flip)(int, uint32_t, uint32_t, uint32_t, void *);
static int (*handle)(int, void *);
static long (*pcm)(void *, const void *, unsigned long);
static int (*pulse)(void *, const void *, size_t, void (*)(void *), int64_t, int);
static int (*atomic)(int, void *, uint32_t, void *);
static int (*queue)(void *, void *);
static ssize_t (*original_read)(int, void *, size_t);

__attribute__((constructor)) static void begin(void)
{
    owner = getpid();
    original_read = dlsym(RTLD_NEXT, "read");
    flip = dlsym(RTLD_NEXT, "drmModePageFlip");
    handle = dlsym(RTLD_NEXT, "drmHandleEvent");
    pcm = dlsym(RTLD_NEXT, "snd_pcm_writei");
    pulse = dlsym(RTLD_NEXT, "pa_stream_write");
    atomic = dlsym(RTLD_NEXT, "drmModeAtomicCommit");
    queue = dlsym(RTLD_NEXT, "pw_stream_queue_buffer");
    /* birdOS plays through PipeWire. The others stay for older builds. */
    if (!flip || !handle || !(queue || pcm || pulse) || !original_read)
        _exit(125);
    output = open("/run/bird/ra-trace", O_CREAT | O_EXCL | O_CLOEXEC | O_WRONLY, 0600);
    mark('S');
}

__attribute__((destructor)) static void finish(void)
{
    if (getpid() != owner || output < 0)
        return;
    FILE *f = fdopen(output, "w");
    if (!f)
        return;
    unsigned n = atomic_load(&used);
    if (n <= sizeof(points) / sizeof(*points))
        for (unsigned i = 0; i < n; i++)
            fprintf(f, "%c %llu\n", points[i].kind, (unsigned long long)points[i].ns);
    fprintf(f, "end %u\n", n);
    fclose(f);
}

int drmModePageFlip(int fd, uint32_t crtc, uint32_t fb, uint32_t flags, void *cookie)
{
    int rc = flip(fd, crtc, fb, flags, cookie);
    mark(rc ? 'F' : 'Q');
    return rc;
}

/* The plane driver flips with commits. Tests and mode sets ask for no event. */
int drmModeAtomicCommit(int fd, void *request, uint32_t flags, void *cookie)
{
    int rc = atomic(fd, request, flags, cookie);
    if (flags & 1 /* DRM_MODE_PAGE_FLIP_EVENT */)
        mark(rc ? 'F' : 'Q');
    return rc;
}

/* The start of PipeWire's buffers (pw_buffer, spa_buffer, spa_data and
 * spa_chunk), which its ABI fixes. */
struct pw_piece {
    uint32_t type, flags;
    int64_t fd;
    uint32_t offset, size;
    void *data;
    struct { uint32_t offset, size; } *chunk;
};
struct pw_block { uint32_t metas, pieces; void *meta; struct pw_piece *piece; };

/* Its thread hands over a buffer every cycle, silence too. Only sound counts,
 * so W says when the game was first heard by the server. */
int pw_stream_queue_buffer(void *stream, void *buffer)
{
    const struct pw_block *b = *(struct pw_block **)buffer;
    int sound = 0;
    if (b && b->pieces && b->piece->data && b->piece->chunk) {
        const char *p = (const char *)b->piece->data + b->piece->chunk->offset;
        for (uint32_t i = 0; !sound && i < b->piece->chunk->size; i++)
            sound = p[i];
    }
    int rc = queue(stream, buffer);
    if (!rc && sound)
        mark('W');
    return rc;
}

int drmHandleEvent(int fd, void *context)
{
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
    // Only the known injected south button in the pinned udev joypad batch.
    if (size == 32 * sizeof(struct input_event) && n > 0) {
        const struct input_event *e = buf;
        for (size_t i = 0; i < (size_t)n / sizeof(*e); i++)
            if (e[i].type == EV_KEY && e[i].code == BTN_SOUTH && e[i].value == 1)
                mark('I');
    }
    return n;
}
