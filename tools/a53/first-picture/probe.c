/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Instrument for the original test games made by pictures.py. Keep the panel
 * reader outside the program being measured. Times use CLOCK_MONOTONIC. */
#define _GNU_SOURCE
/* A normal NOP on the handheld. The count.c plugin sees these only in
 * the static ARM64 observer on a single-threaded emulated board. */
#ifdef __aarch64__
#define MARK(n) __asm__ volatile ("mov xzr, #0xb17" #n ::: "memory")
#else
#define MARK(n) ((void)0)
#endif
#include "picture.h"
#include <drm.h>
#include <drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/dma-buf.h>
#include <poll.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>
#ifdef BIRD_FLIP_READER
#include <sys/stat.h>
#endif

static void die(const char *what)
{
    perror(what);
    exit(1);
}

static int64_t us(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t))
        die("clock");
    return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}

/* In the guest only. The menu and the game have their usual handover.
 * There is no session manager, automounter or sound daemon in this image. */
static void services(void)
{
    struct sockaddr_un at = { .sun_family = AF_UNIX, .sun_path = "/run/bird/init.sock" };
    int fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0);
    if (fd < 0 || bind(fd, (struct sockaddr *)&at, sizeof(at)))
        die("bind");
    for (;;) {
        struct sockaddr_un from;
        socklen_t n = sizeof(from);
        char msg[256];
        ssize_t r = recvfrom(fd, msg, sizeof(msg)-1, 0, (struct sockaddr *)&from, &n);
        if (r < 0)
            die("recvfrom");
        msg[r] = 0;
        const char *reply = strncmp(msg, "state ", 6) ? "ok" :
            !strcmp(msg + 6, "pipewire") ? "running" : "done";
        if (sendto(fd, reply, strlen(reply), 0, (struct sockaddr *)&from, n) < 0)
            perror("sendto");
    }
}

static void key(int fd, int code, int down)
{
    struct input_event press[] = {
        { .type = EV_KEY, .code = code, .value = down },
        { .type = EV_SYN, .code = SYN_REPORT },
    };
    if (write(fd, press, sizeof(press)) != sizeof(press))
        die("pad");
}

static void access_pixels(int fd, uint64_t op)
{
    struct dma_buf_sync sync = { .flags = DMA_BUF_SYNC_READ | op };
    while (ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync)) {
        if (errno != EINTR && errno != EAGAIN)
            die("DMA buffer CPU access");
    }
}

#ifdef BIRD_FLIP_ROWS
#ifndef BIRD_FLIP_READER
#error Row diagnostics need the completed flip reader
#endif
static uint32_t row_digest[64];
#endif

static bool sample(int fd, uint32_t fb, struct picture *out)
{
    struct drm_mode_fb_cmd2 b = { .fb_id = fb };
    if (ioctl(fd, DRM_IOCTL_MODE_GETFB2, &b) || !b.handles[0])
        return false;

    struct drm_prime_handle dma = { .handle = b.handles[0], .flags = O_CLOEXEC };
    struct drm_gem_close close_handle = { .handle = b.handles[0] };
    bool ok = !ioctl(fd, DRM_IOCTL_PRIME_HANDLE_TO_FD, &dma);
    if (ioctl(fd, DRM_IOCTL_GEM_CLOSE, &close_handle))
        die("GEM close");
    if (!ok)
        return false;
    if ((b.pixel_format != 0x34325258 && b.pixel_format != 0x34325241) ||
        b.width < 64 || b.height < 64 || b.pitches[0] < b.width * 4) {
        fprintf(stderr, "unexpected frame %ux%u %08x\n", b.width, b.height, b.pixel_format);
        exit(1);
    }
    /* KMS can already name a submitted buffer while the GPU is writing
     * it. Do not wait here and count the pixels at the previous refresh. */
    struct pollfd fence = { .fd = dma.fd, .events = POLLIN };
    int ready;
    do {
        ready = poll(&fence, 1, 0);
    } while (ready < 0 && errno == EINTR);
    if (ready < 0 || (fence.revents & (POLLERR | POLLNVAL)))
        die("DMA buffer fence");
    if (!ready || !(fence.revents & POLLIN)) {
        close(dma.fd);
        return false;
    }
    size_t size = b.offsets[0] + (size_t)b.pitches[0] * b.height;
    const uint8_t *map = mmap(NULL, size, PROT_READ, MAP_SHARED, dma.fd, 0);
    if (map == MAP_FAILED)
        die("mmap");
    const uint8_t *p = map + b.offsets[0];
    access_pixels(dma.fd, DMA_BUF_SYNC_START);
    *out = measure(p, b.width, b.height, b.pitches[0]);
#ifdef BIRD_FLIP_ROWS
    ok = measure_rows(p, b.width, b.height, b.pitches[0], row_digest);
#endif
    access_pixels(dma.fd, DMA_BUF_SYNC_END);
    munmap((void *)map, size);
    close(dma.fd);
    return ok;
}

static uint32_t current(int fd, uint32_t crtc)
{
    struct drm_mode_crtc c = { .crtc_id = crtc };
    if (ioctl(fd, DRM_IOCTL_MODE_GETCRTC, &c))
        die("read CRTC");
    return c.fb_id;
}

static int watch(int pad, const char *card, bool stripes)
{
    int fd = open(card, O_RDWR | O_CLOEXEC);
    if (fd < 0)
        die("display");
    ioctl(fd, DRM_IOCTL_DROP_MASTER, 0);
    uint32_t ids[8] = {0};
    struct drm_mode_card_res res = { .count_crtcs = 8, .crtc_id_ptr = (uintptr_t)ids };
    if (ioctl(fd, DRM_IOCTL_MODE_GETRESOURCES, &res) || !ids[0])
        die("display resources");
    uint32_t menu = current(fd, ids[0]);
    struct picture before = {0};
    if (!menu || !sample(fd, menu, &before)) {
        fputs("could not read the menu buffer before A\n", stderr);
        return 1;
    }
#ifdef BIRD_FLIP_READER
    const char *pipe = "/run/bird/first-picture";
    if (mkfifo(pipe, 0600))
        die("create first-picture FIFO");
    int events = open(pipe, O_RDWR | O_NONBLOCK | O_CLOEXEC);
    if (events < 0)
        die("open first-picture FIFO");
#endif
    int64_t start = us(), up = start + 45000;
    MARK(1);
    key(pad, BTN_EAST, 1);
    printf("press %lld menu=%u digest=%08x\n", (long long)start, menu, before.digest);
    uint32_t previous = 0, digest = 0;
    bool released = false;
    int count = 0, seen = 0;
    while (us() < start + 30000000LL) {
#ifdef BIRD_FLIP_READER
        struct pollfd waiter = { .fd = events, .events = POLLIN };
        int ready = poll(&waiter, 1, released ? 250 : 5);
        if (ready < 0)
            die("wait for flip");
#else
        union drm_wait_vblank v = { .request = { .type = _DRM_VBLANK_RELATIVE, .sequence = 1 } };
        int error = ioctl(fd, DRM_IOCTL_WAIT_VBLANK, &v);
#endif
        MARK(2);
        int64_t t = us();
        if (!released && up <= t) {
            key(pad, BTN_EAST, 0);
            released = true;
        }
#ifdef BIRD_FLIP_READER
        /* The CRTC can already name the next queued buffer. The flip
         * event identifies the one the display accepted. Each report
         * fits in a single atomic write to the private FIFO. */
        if (!ready)
            continue;
        uint32_t event[4];
        if (read(events, event, sizeof(event)) != sizeof(event))
            die("read flip");
        uint32_t sequence = event[0], fb = event[3];
        int64_t blank = event[1] * 1000000LL + event[2];
        if (!fb || blank < start || blank > t) {
            fprintf(stderr, "invalid flip report\n");
            exit(1);
        }
#else
        if (error) {
            usleep(5000);
            continue;
        }
        uint32_t sequence = v.reply.sequence;
        int64_t blank = v.reply.tval_sec * 1000000LL + v.reply.tval_usec;
        uint32_t fb = current(fd, ids[0]);
        if (!fb || fb == menu)
            continue;
#endif
        struct picture p;
#ifdef BIRD_FLIP_READER
        if (!sample(fd, fb, &p) || poll(&waiter, 1, 0) != 0) {
            fprintf(stderr, "missed a flip or a buffer\n");
            exit(1);
        }
        if (p.digest == before.digest)
            continue;
#else
        if (!sample(fd, fb, &p) || p.digest == before.digest ||
            current(fd, ids[0]) != fb)
            continue;
#endif
        if (fb == previous && p.digest == digest)
            continue;
        previous = fb;
        digest = p.digest;
        bool ok = game_picture(&p, stripes);
        if (++count <= 18 || (ok && !seen))
            printf("scan %lld at=%lld seq=%u buffer=%u sig=%08x colors=%06x,%06x,%06x spread=%u inner=%u lit=%u rows=%06x wrong=%u\n",
                   (long long)(blank - start), (long long)(t - start), sequence,
                   fb, p.digest, p.samples[0], p.samples[1], p.samples[2], p.spread, p.inner, p.lit, p.rows, p.wrong);
        if (ok && !seen++) {
            MARK(3);
#ifdef BIRD_FLIP_ROWS
            fputs("hashes", stdout);
            for (unsigned i = 0; i < 64; ++i)
                printf(" %08x", row_digest[i]);
            putchar('\n');
#endif
            printf("picture %lld sampled=%lld sig=%08x\n",
                   (long long)(blank - start), (long long)(t - start), p.digest);
        }
        if (seen && released)
            break;
    }
    if (!released)
        key(pad, BTN_EAST, 0);
#ifdef BIRD_FLIP_READER
    close(events);
    if (unlink(pipe))
        die("remove first-picture FIFO");
#endif
    close(fd);
    return !seen;
}

int main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (argc == 2 && !strcmp(argv[1], "services"))
        services();
    if (argc < 3)
        return 2;
    int pad = open(argv[1], O_RDWR | O_CLOEXEC);
    if (pad < 0)
        die("pad");
    if (argc == 4 && !strncmp(argv[2], "/dev/dri/card", 13)) {
        if (strcmp(argv[3], "bands") && strcmp(argv[3], "pattern"))
            return 2;
        return watch(pad, argv[2], !strcmp(argv[3], "bands"));
    }
    for (int i = 2; i < argc; i++) {
        int code = atoi(argv[i]);
        if (code <= 0 || code > KEY_MAX)
            return 2;
        key(pad, code, 1);
        usleep(50000);
        key(pad, code, 0);
        usleep(150000);
    }
    return 0;
}
