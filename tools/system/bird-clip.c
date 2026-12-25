/* SPDX-License-Identifier: GPL-2.0-or-later
 * Keeps the last half minute of a game in memory (docs/CLIPS.md).
 *
 *   bird-clip PATH      the game's owner starts it with the game's file, and
 *                       only while Bird/state/clips exists
 *
 * After each refresh it asks which picture is up. A new one goes to the
 * H700's encoder where it lies, and the result, some 5 KB, into the ring.
 * What the speaker plays comes from PipeWire. The game is never touched. */
#define _GNU_SOURCE
#include <pipewire/pipewire.h>
#include <spa/param/audio/format-utils.h>
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>

#include "bird-clip-ve.h"
#include "bird-clip-put.h"
#include "bird-screen.h"

#ifndef CLIP_DEVICE
#define CLIP_DEVICE "/dev/bird-clip"
#endif
#define MODPROBE "/usr/sbin/modprobe"
/* A trial on a unit puts the encoder's word for the screen's colours here
 * until the driver knows it: two numbers, "control stride". */
#ifndef CLIP_TRIAL
#define CLIP_TRIAL "/run/bird/clip-isp"
#endif
#define START_WAIT 2         /* s: a game's start has the machine to itself */

static _Atomic int64_t held;       /* ns that holds have lasted so far */
static _Atomic bool holding;

/* The owner waits for this, so the menu can have the display. */
static void stop(int signal)
{
    (void)signal;
    unlink(CLIP_RING);
    unlink(CLIP_RING ".new");
    _exit(0);
}

static int64_t clock_now(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * SECOND + t.tv_nsec;
}

/* ---- sound ---- */

static struct { struct pw_thread_loop *loop; struct pw_stream *stream; } sound;

static void sound_process(void *data)
{
    static bool known;
    struct pw_buffer *b;
    (void)data;
    /* A few microseconds a block, but a late one is a hole in the sound. So
     * this one thread isn't behind the game, as the picture's is. */
    if (!known)
        setpriority(PRIO_PROCESS, 0, -11);
    known = true;
    while ((b = pw_stream_dequeue_buffer(sound.stream))) {
        struct spa_data *d = &b->buffer->datas[0];
        if (d->data && d->chunk->size && !atomic_load(&holding)) {
            int64_t frames = d->chunk->size / 4;
            /* When it was mixed, and not when this thread got round to it: under
             * a heavy game that can be blocks later. It plays a block or so on,
             * as the picture that the refresh brought lights up over 16 ms. */
            sound_put((void *)((char *)d->data + d->chunk->offset), frames,
                      (int64_t)b->time - atomic_load(&held));
        }
        pw_stream_queue_buffer(sound.stream, b);
    }
}

static const struct pw_stream_events sound_events = {
    PW_VERSION_STREAM_EVENTS, .process = sound_process };

static void sound_start(void)
{
    uint8_t space[512];
    struct spa_pod_builder b = SPA_POD_BUILDER_INIT(space, sizeof(space));
    const struct spa_pod *format = spa_format_audio_raw_build(&b, SPA_PARAM_EnumFormat,
        &SPA_AUDIO_INFO_RAW_INIT(.format = SPA_AUDIO_FORMAT_S16, .rate = CLIP_RATE, .channels = 2,
                                 .position = { SPA_AUDIO_CHANNEL_FL, SPA_AUDIO_CHANNEL_FR }));
    pw_init(NULL, NULL);
    sound.loop = pw_thread_loop_new("sound", NULL);
    if (!sound.loop)
        return;
    pw_thread_loop_lock(sound.loop);
    if (pw_thread_loop_start(sound.loop) < 0)
        goto out;
    /* Passive: it must not keep the speaker awake. Async: the speaker never
     * waits for it. */
    sound.stream = pw_stream_new_simple(pw_thread_loop_get_loop(sound.loop), "bird-clip",
        pw_properties_new(PW_KEY_MEDIA_TYPE, "Audio", PW_KEY_MEDIA_CATEGORY, "Capture",
                          PW_KEY_STREAM_CAPTURE_SINK, "true", PW_KEY_NODE_PASSIVE, "true",
                          "node.async", "true", NULL), &sound_events, NULL);
    if (!sound.stream || pw_stream_connect(sound.stream, PW_DIRECTION_INPUT, PW_ID_ANY,
            PW_STREAM_FLAG_AUTOCONNECT | PW_STREAM_FLAG_MAP_BUFFERS, &format, 1) < 0)
        fputs("bird-clip: no sound\n", stderr);
out:
    pw_thread_loop_unlock(sound.loop);
}

/* ---- picture ---- */

static uint32_t trial_isp, trial_stride;

static bool encode(int clip, struct screen_picture *p, int qp, bool key, struct bird_clip_picture *job)
{
    *job = (struct bird_clip_picture){
        .out = (uintptr_t)coded, .room = sizeof(coded), .fd = p->memory, .offset = p->offset,
        .stride = p->stride, .format = p->format == DRM_FORMAT_NV12 ? BIRD_CLIP_NV12 : BIRD_CLIP_XRGB,
        .qp = qp, .idr = key, .isp = trial_isp, .isp_stride = trial_stride };
    return !screen_ask(clip, BIRD_CLIP_PICTURE, job);
}

static void load_driver(void)
{
    if (!access(CLIP_DEVICE, F_OK))
        return;
    pid_t pid = fork();
    if (!pid) {
        execl(MODPROBE, MODPROBE, "bird-clip-ve", (char *)NULL);
        _exit(127);
    }
    if (pid > 0)
        waitpid(pid, NULL, 0);
}

static bool ring_open(const char *path)
{
    mkdir(CLIP_DIR, 0755);
    unlink(CLIP_RING ".new");
    unlink(CLIP_RING);
    int fd = open(CLIP_RING ".new", O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0 || ftruncate(fd, sizeof(*ring)))
        return false;
    ring = mmap(NULL, sizeof(*ring), PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (ring == MAP_FAILED)
        return false;
    ring->magic = CLIP_MAGIC;
    snprintf(ring->path, sizeof(ring->path), "%s", path);
    return true;
}

static void record(int clip, struct screen *s)
{
    struct screen_picture p;
    struct bird_clip_picture job;
    int64_t account = 0, last = 0, last_key = 0, hold_from = 0;
    int qp = QP_FIRST, failed = 0;
    uint32_t shown = 0;
    bool key = true, listed = false;

    for (;;) {
        int64_t at = screen_refresh(s);
        if (!at) {
            /* The lid is closed, or the display is changing hands. */
            shown = 0;
            nanosleep(&(struct timespec){ 1, 0 }, NULL);
            continue;
        }
        bool hold = !access(CLIP_HOLD, F_OK);
        if (hold != atomic_load(&holding)) {
            if (hold)
                hold_from = at;
            else
                atomic_fetch_add(&held, at - hold_from);
            atomic_store(&holding, hold);
        }
        if (hold)
            continue;
        uint32_t fb = screen_now(s);
        int64_t now = at - atomic_load(&held);
        atomic_store(&ring->now, now);
        /* Late: the game may be drawing into it again before we are through. */
        if (!fb || fb == shown || clock_now() - at > SECOND / 100)
            continue;
        if (!screen_picture(s, fb, &p))
            continue;
        uint32_t width = p.width & ~15u, height = p.height & ~15u;
        if (width != ring->width || height != ring->height) {
            struct bird_clip_size size = { width, height };
            /* One clip has one size. The first full screen decides it. */
            if (ring->width || screen_ask(clip, BIRD_CLIP_SIZE, &size)) {
                close(p.memory);
                if (!ring->width) {
                    fprintf(stderr, "bird-clip: %ux%u: %s\n", width, height, strerror(errno));
                    return;
                }
                continue;
            }
            ring->width = width;
            ring->height = height;
        }
        key = key || now - last_key >= SECOND;
        bool ok = encode(clip, &p, qp, key, &job);
        close(p.memory);
        if (!ok) {
            /* Too big for its buffer: try coarser. Anything else that goes on
             * is a fault nobody can mend during a game. */
            qp = errno == ENOSPC ? QP_WORST : qp;
            key = true;
            if (++failed < 30)
                continue;
            fprintf(stderr, "bird-clip: the encoder: %s\n", strerror(errno));
            return;
        }
        failed = 0;
        shown = fb;
        picture_put(&job, now);
        if (job.idr)
            last_key = now;
        key = false;
        qp = quality(&account, last ? now - last : 0, job.size);
        last = now;
        /* Now there is something to save, so the menu may offer it. */
        if (!listed)
            listed = !rename(CLIP_RING ".new", CLIP_RING);
    }
}

int main(int argc, char **argv)
{
    struct sigaction act = { .sa_handler = stop };
    struct screen s;
    FILE *trial;
    if (argc != 2)
        return 2;
    sigaction(SIGTERM, &act, NULL);
    prctl(PR_SET_PDEATHSIG, SIGTERM);
    /* After the game's threads. A picture is on the screen for 16 ms and this
     * needs two of them. */
    setpriority(PRIO_PROCESS, 0, 10);
    nanosleep(&(struct timespec){ START_WAIT, 0 }, NULL);
    if ((trial = fopen(CLIP_TRIAL, "re"))) {
        if (fscanf(trial, "%i %i", (int *)&trial_isp, (int *)&trial_stride) != 2)
            trial_isp = 0;
        fclose(trial);
    }
    load_driver();
    int clip = open(CLIP_DEVICE, O_RDWR | O_CLOEXEC);
    if (clip < 0) {
        fprintf(stderr, "bird-clip: no encoder: %s\n", strerror(errno));
        return 1;
    }
    if (!ring_open(argv[1]) || !screen_open(&s)) {
        fprintf(stderr, "bird-clip: %s\n", strerror(errno));
        return 1;
    }
    unlink(CLIP_HOLD);
    sound_start();
    record(clip, &s);
    stop(0);
}
