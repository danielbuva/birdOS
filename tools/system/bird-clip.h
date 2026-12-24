/* SPDX-License-Identifier: GPL-2.0-or-later
 * The last half minute of a game, shared between the recorder, which writes it
 * all the time, and the saver, which copies it when somebody asks.
 *
 * Nobody waits for anybody. The recorder counts up and never looks who reads.
 * The saver copies first and then drops what was overwritten meanwhile. */
#ifndef BIRD_CLIP_H
#define BIRD_CLIP_H
#include <stdatomic.h>
#include <stdint.h>

#ifndef CLIP_DIR
#define CLIP_DIR "/run/bird/clip"
#endif
#define CLIP_RING CLIP_DIR "/ring"
#define CLIP_HOLD CLIP_DIR "/hold" /* while it exists, time stands still */
#define CLIP_SAVED CLIP_DIR "/saved" /* there is a new file for Watch */

#define CLIP_MAGIC 0x31706c63u
#define CLIP_SECONDS 30
#define CLIP_RATE 48000
#define CLIP_BYTES 400000                       /* of picture a second, at most */
#define CLIP_VIDEO (CLIP_BYTES * 35)            /* 14 MB */
#define CLIP_SOUND (CLIP_RATE * 33)             /* frames of two 16-bit samples, 6.3 MB */
#define CLIP_PICTURES 4096                      /* 34 s at 120 a second */

struct clip_picture {
    int64_t at;      /* ns on the clip's own clock, which holds don't move */
    uint64_t from;   /* bytes of picture written before it */
    uint32_t size, key;
};

struct clip_ring {
    uint32_t magic, width, height;
    char path[1024];                    /* the game */
    _Atomic uint64_t pictures;          /* written so far */
    _Atomic uint64_t bytes;             /* being written up to here */
    _Atomic int64_t now;                /* the clip's clock */
    _Atomic int64_t sound;              /* the sample after the last one: its time times the rate */
    struct clip_picture picture[CLIP_PICTURES];
    int16_t sample[CLIP_SOUND][2];
    uint8_t video[CLIP_VIDEO];
};
#endif
