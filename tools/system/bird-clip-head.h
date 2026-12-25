/* SPDX-License-Identifier: GPL-2.0-or-later
 * The two H.264 headers that the encoder doesn't write, as MP4 keeps them. */
#ifndef BIRD_CLIP_HEAD_H
#define BIRD_CLIP_HEAD_H
#include <stdint.h>
#include <string.h>
#include "bird-clip-ve.h"

struct bits { uint8_t at[64]; int n; };

static void put(struct bits *b, uint32_t value, int count)
{
    while (count--) {
        b->at[b->n / 8] |= (value >> count & 1) << (7 - b->n % 8);
        b->n++;
    }
}

static void put_ue(struct bits *b, uint32_t value)
{
    int bits = 31 - __builtin_clz(value + 1);
    put(b, value + 1, 2 * bits + 1);
}

/* Both say what clip_slice_header in bird-clip-regs.h relies on. None of these
 * bytes can look like a start code: no two zero bytes meet. */
static int headers(uint8_t *out, uint32_t width, uint32_t height)
{
    struct bits s = {0}, p = {0};
    put(&s, 0x67, 8);
    put(&s, 66, 8);       /* baseline, and the part of it every phone has */
    put(&s, 0xc0, 8);
    put(&s, 32, 8);       /* level 3.2: 720x480 at 120 pictures a second */
    put_ue(&s, 0);
    put_ue(&s, BIRD_CLIP_FRAME_NUM_BITS - 4);
    put_ue(&s, 0);
    put_ue(&s, BIRD_CLIP_ORDER_BITS - 4);
    put_ue(&s, 1);        /* one reference */
    put(&s, 0, 1);
    put_ue(&s, width / 16 - 1);
    put_ue(&s, height / 16 - 1);
    put(&s, 1, 1);        /* whole pictures */
    put(&s, 0, 1);
    put(&s, 0, 1);        /* no cropping */
    put(&s, 1, 1);        /* and what the colours mean: */
    put(&s, 0, 2);
    put(&s, 1, 1);
    put(&s, 5, 3);
    put(&s, 0, 1);        /* 16 to 235 */
    put(&s, 1, 1);
    put(&s, 1, 8);
    put(&s, 1, 8);
    put(&s, 6, 8);        /* BT.601, as the encoder's input unit computes */
    put(&s, 0, 1);
    put(&s, 0, 4);        /* no timing here, the file has it */
    put(&s, 1, 1);        /* no reordering: show each picture at once */
    put(&s, 1, 1);
    put_ue(&s, 0);
    put_ue(&s, 0);
    put_ue(&s, 10);
    put_ue(&s, 10);
    put_ue(&s, 0);
    put_ue(&s, 1);
    put(&s, 1, 1);
    put(&p, 0x68, 8);
    put_ue(&p, 0);
    put_ue(&p, 0);
    put(&p, 0, 2);
    put_ue(&p, 0);
    put_ue(&p, 0);
    put_ue(&p, 0);
    put(&p, 0, 3);
    put_ue(&p, 0);        /* starts from quality 26: BIRD_CLIP_PPS_QP */
    put_ue(&p, 0);
    put_ue(&p, 0);
    put(&p, 4, 3);        /* each slice says how it is smoothed */
    put(&p, 1, 1);
    int sps = (s.n + 7) / 8, pps = (p.n + 7) / 8, n = 0;
    uint8_t head[] = { 1, s.at[1], s.at[2], s.at[3], 0xff, 0xe1, 0, sps };
    memcpy(out, head, sizeof(head));
    n += sizeof(head);
    memcpy(out + n, s.at, sps);
    n += sps;
    out[n++] = 1;
    out[n++] = 0;
    out[n++] = pps;
    memcpy(out + n, p.at, pps);
    return n + pps;
}
#endif
