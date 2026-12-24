/* SPDX-License-Identifier: GPL-2.0-or-later
 * The recorder's side of the ring: how sound and coded pictures get in. */
#ifndef BIRD_CLIP_PUT_H
#define BIRD_CLIP_PUT_H
#include <string.h>
#include "bird-clip-ve.h"
#include "bird-clip.h"

#define SECOND 1000000000LL
#define QP_FIRST 28
#define QP_BEST 22
#define QP_WORST 44

static struct clip_ring *ring;
static uint8_t coded[512 * 1024];
static int64_t sound_at;

/* Where a sample lies in the ring follows from when it was played, so sound
 * and picture can't drift apart and a pause needs no notes. */
static void sound_put(const int16_t (*from)[2], int64_t frames, int64_t at)
{
    int64_t want = at / 1000 * CLIP_RATE / 1000000, here = sound_at;
    if (want - here > CLIP_RATE / 100 || here - want > CLIP_RATE / 100) {
        /* The first sound, one after silence, or a clock 10 ms off. */
        int64_t empty = want - here;
        if (empty > CLIP_SOUND)
            empty = CLIP_SOUND;
        for (int64_t i = want - empty; i < want; i++)
            ring->sample[i % CLIP_SOUND][0] = ring->sample[i % CLIP_SOUND][1] = 0;
        here = want;
    }
    if (here < 0)
        return;
    for (int64_t left = frames; left > 0;) {
        int64_t place = here % CLIP_SOUND, n = CLIP_SOUND - place < left ? CLIP_SOUND - place : left;
        memcpy(ring->sample[place], from, n * 4);
        from += n;
        here += n;
        left -= n;
    }
    sound_at = here;
    atomic_store_explicit(&ring->sound, here, memory_order_release);
}

/* How sharp the next picture may be. A picture costs what it costs, and the
 * account fills at the rate the ring can hold. */
static int quality(int64_t *account, int64_t passed, uint32_t size)
{
    const int64_t most = CLIP_BYTES * 2;
    *account += size - passed / 1000 * CLIP_BYTES / 1000000;
    if (*account < -most / 4)
        *account = -most / 4;
    int qp = QP_FIRST + *account * 24 / most;
    return qp < QP_BEST ? QP_BEST : qp > QP_WORST ? QP_WORST : qp;
}

static void picture_put(const struct bird_clip_picture *job, int64_t at)
{
    uint64_t from = atomic_load(&ring->bytes), n = atomic_load(&ring->pictures);
    uint32_t size = job->size, unit = size - 4;
    /* MP4 wants the unit's length where a stream has a start code. */
    coded[0] = unit >> 24;
    coded[1] = unit >> 16;
    coded[2] = unit >> 8;
    coded[3] = unit;
    /* Say what is about to go before it goes. */
    atomic_store_explicit(&ring->bytes, from + size, memory_order_relaxed);
    atomic_thread_fence(memory_order_seq_cst);
    uint32_t place = from % CLIP_VIDEO, first = CLIP_VIDEO - place < size ? CLIP_VIDEO - place : size;
    memcpy(ring->video + place, coded, first);
    memcpy(ring->video, coded + first, size - first);
    ring->picture[n % CLIP_PICTURES] = (struct clip_picture){ at, from, size, job->idr };
    atomic_store_explicit(&ring->pictures, n + 1, memory_order_release);
}
#endif
