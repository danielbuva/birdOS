// SPDX-License-Identifier: GPL-3.0-or-later
/* Drive the actual codec handoff. A running stream can be entirely silent. */
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sound/asound.h>

static bool play_talks;
static struct { bool fast; } core;
static int16_t played[48000 * 2];
static unsigned at;
static unsigned prepared;
static bool dry;
static bool short_write;

static int capture(unsigned long ask, void *arg, ...)
{
    if (ask == SNDRV_PCM_IOCTL_SW_PARAMS)
        assert(((struct snd_pcm_sw_params *)arg)->start_threshold >= 256);
    if (ask == SNDRV_PCM_IOCTL_PREPARE)
        prepared++;
    if (ask == SNDRV_PCM_IOCTL_DELAY) {
        if (dry) {
            dry = false;
            errno = EPIPE;
            return -1;
        }
        *(snd_pcm_sframes_t *)arg = 1280;
    }
    if (ask == SNDRV_PCM_IOCTL_WRITEI_FRAMES) {
        struct snd_xferi *t = arg;
        unsigned count = short_write && t->frames > 64 ? 64 : t->frames;
        assert(at + count < sizeof played / 4);
        memcpy(played + 2 * at, t->buf, 4 * count);
        at += count;
        t->result = count;
    }
    return 0;
}
#define PLAY_ROOT ""
#define PLAY_GUEST
#define PLAY_CORE_H
#define open(...) 5
#define close(fd) ((void)(fd))
#define access(...) (errno = ENOENT, -1)
#define flock(...) 0
#define fcntl(...) 0
#define ioctl(fd, cmd, ...) capture(cmd, ##__VA_ARGS__, NULL)
#include "../../apps/player/play-sound.h"

static void opened(void)
{
    sound_start();
    assert(sound.running);
    pthread_join(sound.thread, NULL);
    sound.running = false;
    assert(atomic_load(&sound.fd) == 5);
}

static int16_t tone[9600 * 2];

static void check(unsigned from, unsigned to, int level)
{
    assert(to > from && at >= to);
    for (unsigned i = from; i < to; i++) {
        /* Sum of the 16 Kaiser-windowed sinc taps, times 12000.
         * Phase 0 gives 11978.97, phase 1/2 gives 11999.84. */
        int want = level && (sound.rate == 48000 || !(i % 2)) ? 11979 : level;
        assert(played[2 * i] == want && played[2 * i + 1] == -want);
    }
}

int main(void)
{
    for (unsigned i = 0; i < sizeof tone / sizeof tone[0]; i++)
        tone[i] = i % 2 ? -12000 : 12000;
    sound_rate(48000);
    /* The first audio is due before the codec has opened. */
    sound_batch(tone, 800);
    opened();
    sound_batch(tone, 800);
    assert(prepared == 1);
    check(0, 480, 0);
    check(480, 2050, 12000);
    assert(at == 1280 + 800 - TAPS + 1);
    short_write = true;
    unsigned start = at;
    sound_batch(tone, 800);
    check(start, start + 800, 12000);
    dry = true;
    start = at;
    sound_batch(tone, 800);
    assert(prepared == 2 && sound.breaks == 1);
    check(start, start + 1280, 0);
    check(start + 1280, at, 12000);
    sound_end();
    /* Two game pictures may precede the first hardware flip. */
    at = 0;
    sound_batch(tone, 800);
    sound_batch(tone, 800);
    opened();
    sound_batch(tone, 800);
    assert(at == 2400 - TAPS + 1);
    check(0, at, 12000);
    sound_end();
    /* An arbitrarily slow handoff must not make a growing backlog. */
    at = 0;
    short_write = false;
    sound_rate(24000);
    sound_batch(tone, 9600);
    opened();
    sound_batch(tone, 400);
    assert(at < SOUND_ROOM);
    check(0, at, 12000);
    sound_end();
    /* Alarm, pause and fast forward cannot carry old audio into a new stream. */
    at = 0;
    sound_rate(48000);
    sound_batch(tone, 800);
    sound_pause(true);
    sound_batch(tone, 800);
    sound_pause(false);
    sound_away();
    sound_batch(tone, 800);
    sound.away = 0;
    core.fast = true;
    sound_batch(tone, 800);
    core.fast = false;
    opened();
    memset(tone, 0, sizeof(tone));
    sound_batch(tone, 800);
    assert(at >= 1280);
    check(0, at, 0);
    sound_end();
    puts("player: non-silent stereo handoff, short writes, recovery, bounded queue and silence ok");
}
