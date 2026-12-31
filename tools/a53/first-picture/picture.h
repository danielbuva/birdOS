/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Sample an XRGB8888 or ARGB8888 scanout. The caller checks the layout. */
#ifndef BIRD_TEST_PICTURE_H
#define BIRD_TEST_PICTURE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct picture {
    uint32_t digest, samples[3];
    unsigned spread, inner, rows, lit, wrong;
};

static struct picture measure(const uint8_t *p, unsigned width, unsigned height, unsigned pitch)
{
    struct picture x = { .digest = 2166136261U };
    int low[3] = {255,255,255}, high[3] = {0};
    int a[3] = {255,255,255}, z[3] = {0};
    /* Stay inside the picture. Ignore black borders, the top and bottom
     * notices, alpha and the padding at the end of every row. */
    for (unsigned y = height/6; y < height*5/6; y += 5)
        for (unsigned i = width/4; i < width*3/4; i += 7)
            for (unsigned c = 0; c < 3; c++) {
                int v = p[(size_t)y*pitch + i*4 + c];
                /* Compare every band sample. A half-written buffer can
                 * have all three center pixels but be missing whole tiles. */
                if (c == 2 - (y*3/height) ? v < 160 : v > 80)
                    x.wrong++;
                if (v > 16)
                    x.rows |= 1U << (y*24/height);
                if (y >= height/3 && y < 2*height/3) {
                    if (v < a[c])
                        a[c] = v;
                    if (v > z[c])
                        z[c] = v;
                    if (v > 16)
                        x.lit++;
                }
                x.digest = (x.digest ^ v) * 16777619U;
                if (v < low[c])
                    low[c] = v;
                if (v > high[c])
                    high[c] = v;
            }
    for (int k = 0; k < 3; k++) {
        x.inner += z[k] - a[k];
        x.spread += high[k] - low[k];
        const uint8_t *q = p + (size_t)((2*k + 2)*height/8)*pitch + width/2*4;
        x.samples[k] = q[0] | q[1] << 8 | q[2] << 16;
    }
    return x;
}

#ifdef BIRD_FLIP_ROWS
/* For separate checks of mismatches. Keep the exact sampling grid and
 * the same RGB order as measure(), resetting the digest on each row. */
static bool measure_rows(const uint8_t *p, unsigned width, unsigned height,
                         unsigned pitch, uint32_t result[64])
{
    if (height != 480)
        return false;
    for (unsigned k = 0; k < 64; k++) {
        const uint8_t *row = p + (size_t)(80 + 5 * k) * pitch;
        uint32_t h = 2166136261U;
        for (unsigned i = width/4; i < width*3/4; i += 7)
            for (unsigned c = 0; c < 3; c++)
                h = (h ^ row[i*4+c]) * 16777619U;
        result[k] = h;
    }
    return true;
}
#endif

static bool bands(const struct picture *p)
{
    if (p->wrong)
        return false;
    for (int i = 0; i < 3; i++)
        for (int j = 0; j < 3; j++) {
            int value = (p->samples[i] >> (8 * (2-j))) & 255;
            if (i == j ? value < 160 : value > 80)
                return false;
        }
    return true;
}

static bool game_picture(const struct picture *p, bool stripes)
{
    /* A notice near the edge or a uniform flash can precede the first
     * picture. Require the changing pattern in the center, or all three
     * test colors where the program draws them. */
    return stripes ? bands(p) : p->inner >= 36 && p->lit >= 4;
}
#endif
