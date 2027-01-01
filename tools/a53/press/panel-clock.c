/* SPDX-License-Identifier: GPL-3.0-or-later
 * Lab only. Listen to the active panel's vertical blanks with the menu
 * still on screen. Never allocate a framebuffer or send a commit.
 *
 * Replay actual scheduler wakes with a fixed amount of simulated work.
 * No button, core, GPU, sound, page flip or light is measured here. */
#define _POSIX_C_SOURCE 200809L
#include <drm/drm.h>
#include <drm/drm_mode.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include "../../system/bird-pace.h"

enum { COUNT = 900 };
static struct sample {
    int64_t planned, wake, ready, target, blank, delay;
    uint32_t sequence;
} samples[COUNT];

static int ask(int fd, unsigned long what, void *data)
{
    int result;
    do result = ioctl(fd, what, data); while (result < 0 && errno == EINTR);
    return result;
}

static int64_t now(void)
{
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC, &t)) exit(4);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

static void sleep_until(int64_t when)
{
    struct timespec t = { when / 1000000000, when % 1000000000 };
    int rc;
    do rc = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, NULL); while (rc == EINTR);
    if (rc) exit(5);
}

static int64_t blank(int fd, unsigned pipe, unsigned *seq, bool first)
{
    union drm_wait_vblank v = { .request = {
        .type = (first ? _DRM_VBLANK_RELATIVE : _DRM_VBLANK_ABSOLUTE) |
                (pipe << _DRM_VBLANK_HIGH_CRTC_SHIFT), .sequence = first ? 1 : *seq + 1 } };
    if (ask(fd, DRM_IOCTL_WAIT_VBLANK, &v)) {
        perror("vertical blank");
        exit(6);
    }
    if (!first && v.reply.sequence != *seq + 1) {
        fprintf(stderr, "lost refresh %u, got %u\n", *seq + 1, v.reply.sequence);
        exit(7);
    }
    *seq = v.reply.sequence;
    int64_t t = v.reply.tval_sec * 1000000000LL + v.reply.tval_usec * 1000LL;
    if (t <= 0 || llabs(t - now()) > 20000000) {
        fputs("panel clock mismatch\n", stderr);
        exit(8);
    }
    return t;
}

static int64_t panel(int fd, unsigned *pipe)
{
    uint32_t ids[8];
    struct drm_mode_card_res resources = { .crtc_id_ptr = (uintptr_t)ids, .count_crtcs = 8 };
    if (ask(fd, DRM_IOCTL_MODE_GETRESOURCES, &resources) || resources.count_crtcs > 8)
        return 0;
    int64_t period = 0;
    for (unsigned i = 0; i < resources.count_crtcs; ++i) {
        struct drm_mode_crtc c = { .crtc_id = ids[i] };
        if (ask(fd, DRM_IOCTL_MODE_GETCRTC, &c)) return 0;
        if (!c.mode_valid) continue;
        if (period || !c.mode.clock || c.mode.hdisplay != 720 || c.mode.vdisplay != 480) return 0;
        period = (int64_t)c.mode.htotal * c.mode.vtotal * 1000000LL / c.mode.clock;
        *pipe = i;
        fprintf(stderr, "%ux%u %u x %u at %u kHz\n", c.mode.hdisplay, c.mode.vdisplay,
                c.mode.htotal, c.mode.vtotal, c.mode.clock);
    }
    return period;
}

static void collect(struct bird_pace *p, struct sample *s, int fd, unsigned pipe, unsigned *seq)
{
    s->blank = blank(fd, pipe, seq, false);
    s->sequence = *seq;
    if (s->blank - p->flip < p->period * 3 / 4 || s->blank - p->flip > p->period * 5 / 4) {
        fprintf(stderr, "bad interval %u at %td %" PRId64 " ns to %" PRId64 " ns\n", *seq, s - samples, p->flip, s->blank);
        exit(9);
    }
    bird_pace_flip(p, s->blank);
    bird_pace_shown(p, s->ready);
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    const char *arm = argv[1];
    bool shrink = !strcmp(arm, "shrink") || !strcmp(arm, "both");
    bool late = !strcmp(arm, "late") || !strcmp(arm, "both");
    bool spare = shrink || !strcmp(arm, "three");
    bool probe = !strcmp(arm, "probe");
    if (!probe && !spare && !late && strcmp(arm, "two")) return 2;
    int fd = open("/dev/dri/card1", O_RDONLY | O_CLOEXEC);
    if (fd < 0) { perror("card"); return 3; }
    /* Give back ownership immediately if this open acquired it. */
    ioctl(fd, DRM_IOCTL_DROP_MASTER, 0);
    unsigned pipe = 0, seq = 0;
    int64_t period = panel(fd, &pipe);
    if (period < 16000000 || period > 17000000) {
        fputs("expected one active 60 Hz panel\n", stderr);
        return 3;
    }
    int64_t t = blank(fd, pipe, &seq, true);
    for (int i = 0; i < 6; ++i) {
        int64_t next = blank(fd, pipe, &seq, false);
        fprintf(stderr, "startup %u %" PRId64 " ns\n", seq, next - t);
        t = next;
    }
    if (probe) {
        int64_t end = 0;
        for (int i = 0; i < 60; i++) end = blank(fd, pipe, &seq, false);
        printf("period %" PRId64 " ns, measured %" PRId64 " ns\n", period, (end - t) / 60);
        close(fd);
        return 0;
    }
    struct bird_pace pace;
    bird_pace_start(&pace, period, 1);
    pace.checked = true;
    pace.budget = 9000000;
    pace.floor = pace.delay = spare ? -period : 0;
    bird_pace_sent(&pace);
    bird_pace_flip(&pace, t);
    for (int i = 0; i < COUNT; i++) {
        struct sample *s = &samples[i];
        s->target = pace.flip + (pace.ahead + 1) * period;
        s->planned = now();
        if (shrink || late) {
            int64_t until = bird_pace_read(&pace, s->planned, shrink ? -1 : 0, late ? -1 : 0, 32000000);
            if (until) {
                s->planned = until;
                sleep_until(until);
            }
        }
        s->wake = now();
        s->delay = pace.delay;
        sleep_until(s->wake + 3000000);
        s->ready = now();
        if (pace.ahead) {
            if (i == 0) return 10;
            collect(&pace, s - 1, fd, pipe, &seq);
        }
        bird_pace_sent(&pace);
        if (!spare) collect(&pace, s, fd, pipe, &seq);
    }
    if (pace.ahead) collect(&pace, samples + COUNT - 1, fd, pipe, &seq);
    close(fd);
    for (int i = 0; i < COUNT; i++) {
        const struct sample *s = &samples[i];
        printf("%u %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 "\n",
               s->sequence, s->planned, s->wake, s->ready, s->target, s->blank, s->delay);
    }
    printf("end %s %d %d %d %u\n", arm, COUNT, pace.blind, pace.stopped, pace.late);
    return 0;
}
