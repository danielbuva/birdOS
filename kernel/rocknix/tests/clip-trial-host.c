/* SPDX-License-Identifier: GPL-2.0-or-later */
/* tools/system/bird-clip-trial.c with a made-up encoder that knows RGB as 13
 * and BGR as 14, and everything else as something wrong (test-clip.py). */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <string.h>
#include "bird-clip-ve.h"

static uint32_t made[640 * 480 * 4];
static uint32_t *paint(int *memory) { *memory = 3; return made; }
static int pretend(struct bird_clip_picture *job);
#define open(...) 3
#define TRIAL_ENCODE(clip, job) pretend(job)
#define screen_ask(clip, what, with) ((void)(with), 0)
#define BIRD_SCREEN_H
#include "../../../tools/system/bird-clip-trial.c"

static int pretend(struct bird_clip_picture *job)
{
    struct bits { uint8_t *at; int n, zeros; } b = { (uint8_t *)(uintptr_t)job->out, 0, 0 };
    uint32_t code = job->isp >> 27;
    if (code == 7) {
        errno = EIO;
        return -1;
    }
    /* Prefix, IDR slice: 0 in ue, slice I, pps 0, frame 0, idr 0, order 0,
     * marking, quality 0, filter on: the bits clip_slice_header puts. */
    const uint8_t head[] = { 0, 0, 0, 1, 0x45 };
    memcpy(b.at, head, 5);
    b.n = 40;
#define BIT(v) do { if (!(b.n % 8)) b.at[b.n / 8] = 0; \
        b.at[b.n / 8] |= (v) << (7 - b.n % 8); b.n++; } while (0)
#define BITS(v, c) do { for (int i_ = (c); i_--;) BIT((v) >> i_ & 1); } while (0)
    BITS(1, 1); BITS(3, 3); BITS(1, 1); BITS(0, 8); BITS(1, 1); BITS(0, 8); BITS(0, 2);
    BITS(1, 1); BITS(1, 1); BITS(1, 1); BITS(1, 1);
    for (int mb = 0; mb < 1200; mb++) {
        BITS(26, 9);
        while (b.n % 8)
            BIT(0);
        for (int i = 0; i < 384; i++) {
            int c = i < 256 ? 0 : i < 320 ? 1 : 2, s = c ? 8 : 16, k = c ? (i - 256) % 64 : i;
            int x = mb % 40 * 16 + k % s * 16 / s, y = mb / 40 * 16 + k / s * 16 / s;
            uint32_t rgb = made[(y * job->isp_stride * 4 + x) % (640 * 480 * 4)];
            double yuv[3];
            if (code == 14)
                rgb = (rgb & 0xff00) | rgb >> 16 | (rgb & 255) << 16;
            expected(0, code == 13 || code == 14 ? rgb : rgb * (code + 3), yuv);
            b.at[b.n / 8] = yuv[c] < 16 ? 16 : yuv[c] + .5;
            b.n += 8;
        }
    }
    BIT(1);
    while (b.n % 8)
        BIT(0);
    job->size = b.n / 8;
    return 0;
}
