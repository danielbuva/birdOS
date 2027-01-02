// SPDX-License-Identifier: GPL-3.0-or-later
/* The centre of each visible pixel picks one source pixel. A change in
 * resolution, aspect or zoom pays for that division once for the whole
 * picture, including clipped edges. Keep the row in cached memory. */
#ifndef PLAY_ROW_H
#define PLAY_ROW_H
#include <stdint.h>
#include <string.h>
#if defined(__aarch64__) && !defined(__AARCH64EB__)
#include <arm_neon.h>
#endif

enum { ROW_SHRINK = 0, ROW_GATHER = 5 };  /* 1 to 4 repeat whole pixels */
struct play_row {
    uint16_t column[SCREEN_MOST];
#if defined(__aarch64__) && !defined(__AARCH64EB__)
    unsigned repeat;
    uint8_t pick[4 * SCREEN_MOST];
#endif
};

static void play_row_plan(struct play_row *r, unsigned w, unsigned span, unsigned cut, unsigned visible)
{
    for (unsigned x = 0; x < visible; x++)
        r->column[x] = (uint16_t)((2 * (x + cut) + 1) * (uint64_t)w / (2 * span));
#if defined(__aarch64__) && !defined(__AARCH64EB__)
    if (span < w || !w) {
        r->repeat = ROW_SHRINK;
        return;
    }
    unsigned n = span / w;
    if (n <= 4 && span == n * w && cut % n == 0) {
        r->repeat = n;
        return;
    }
    /* When enlarging, any four neighbours come from at most four
     * consecutive source pixels. TBL can pick all their bytes at once. */
    r->repeat = ROW_GATHER;
    for (unsigned x = 0; x + 4 <= visible; x += 4)
        for (unsigned b = 0; b < 16; b++)
            r->pick[4 * x + b] = (uint8_t)(4 * (r->column[x + b / 4] - r->column[x]) + b % 4);
#endif
}

/* The expansion buffer has three extra words. A final four-pixel load
 * may see these words but its indices never select a byte from them. */
static void play_row_copy(const struct play_row *r, uint32_t *restrict out,
                          const uint32_t *restrict line, unsigned visible)
{
    unsigned x = 0;
#if defined(__aarch64__) && !defined(__AARCH64EB__)
    if (!visible)
        return;
    const uint32_t *start = line + r->column[0];
    switch (r->repeat) {
    case 1:
        memcpy(out, start, visible * 4);
        return;
    case 2:
        for (; x + 8 <= visible; x += 8) {
            uint32x4_t a = vld1q_u32(start + x / 2);
            vst1q_u32(out + x, vzip1q_u32(a, a));
            vst1q_u32(out + x + 4, vzip2q_u32(a, a));
        }
        break;
    case 3:
        for (; x + 12 <= visible; x += 12) {
            uint32x4_t a = vld1q_u32(start + x / 3);
            uint32x4x3_t v = {{a, a, a}};
            vst3q_u32(out + x, v);
        }
        break;
    case 4:
        for (; x + 16 <= visible; x += 16) {
            uint32x4_t a = vld1q_u32(start + x / 4);
            uint32x4x4_t v = {{a, a, a, a}};
            vst4q_u32(out + x, v);
        }
        break;
    case ROW_GATHER:
        for (; x + 8 <= visible; x += 8) {
            uint8x16_t a = vreinterpretq_u8_u32(vld1q_u32(line + r->column[x]));
            uint8x16_t b = vreinterpretq_u8_u32(vld1q_u32(line + r->column[x + 4]));
            vst1q_u8((uint8_t *)(out + x), vqtbl1q_u8(a, vld1q_u8(r->pick + 4 * x)));
            vst1q_u8((uint8_t *)(out + x + 4), vqtbl1q_u8(b, vld1q_u8(r->pick + 4 * x + 16)));
        }
        break;
    }
#endif
    for (; x < visible; x++)
        out[x] = line[r->column[x]];
}
#endif
