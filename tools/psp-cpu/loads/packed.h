// SPDX-License-Identifier: GPL-2.0-or-later
// QUEUED keeps the bone update and the next draw in one command list.
// The GE aligns texture and position shorts even after an odd number of weights.
#include <string.h>

enum { STRIP = 2463, SPLIT = 258, SMALL = 219, LARGE = 2431 };
typedef struct {
    uint16_t u, v, color;
    int8_t nx, ny, nz, pad;
    int16_t x, y, z;
} Body;
_Static_assert(sizeof(Body) == 16, "unexpected GE vertex layout");

static uint8_t strip[8][(STRIP + 1) * 24] __attribute__((aligned(64)));
static uint8_t small[SMALL] __attribute__((aligned(64)));
static uint16_t large[LARGE] __attribute__((aligned(64)));

static int width(int count) {
    return (count + 1) & ~1;
}

static void upload_init(void) {
    for (int n = 1; n <= 8; ++n) {
        uint8_t *p = strip[n - 1];
        for (int i = 0; i < STRIP; ++i) {
            // Positive weights with an exact fixed-point sum of one.
            for (int w = 0; w < n; ++w)
                p[w] = 128 / n;
            p[i % n] += 128 % n;
            int x = (i / 2) * 48000 / (STRIP / 2) - 24000;
            Body b = {x + 24576, (i & 1) * 32768, i * 251u + n, -12, 24, 120, 0,
                      x, (i & 1) * 512, 8192};
            memcpy(p + width(n), &b, sizeof(b));
            p += width(n) + sizeof(b);
        }
    }
    // Neither set starts at vertex zero. Both leave an unused suffix.
    for (int i = 0; i < SMALL; ++i)
        small[i] = i + 5;
    for (int i = 0; i < LARGE; ++i)
        large[i] = i + 13;
    sceKernelDcacheWritebackAll();
}

static void upload(unsigned frame) {
    const int format = GU_WEIGHT_8BIT | GU_TEXTURE_16BIT | GU_COLOR_5650 |
                       GU_NORMAL_8BIT | GU_VERTEX_16BIT;
    ScePspFMatrix4 m = {{1, 0, 0, 0}, {0, 1, 0, 0}, {0, 0, 1, 0}, {0, 0, 0, 1}};
    ScePspFMatrix4 bone = m;
    sceGuSetMatrix(GU_PROJECTION, &m);
    sceGuSetMatrix(GU_VIEW, &m);
    for (int i = 0; i < 8; ++i) {
        bone.w.x = ((int)frame - 8) * (i + 1) / 1024.0f;
        sceGuBoneMatrix(i, &bone);
    }
    sceGuDepthRange(65535, 0);
    sceGuEnable(GU_CLIP_PLANES);
    sceGuShadeModel(GU_SMOOTH);
    for (int group = 0; group < (frame == 11 ? 5 : 3); ++group) {
        for (int n = 1; n <= 8; ++n) {
            const int type = format | GU_WEIGHTS(n);
            uint8_t *p = strip[n - 1];
            m.w.y = (group * 8 + n - 20) / 22.0f;
            sceGuSetMatrix(GU_MODEL, &m);
            if (group % 3 == 0) {
                sceGuDrawArray(GU_TRIANGLE_STRIP, type | GU_INDEX_8BIT, SMALL, small, p);
            } else if (group % 3 == 1) {
                sceGuDrawArray(GU_TRIANGLE_STRIP, type | GU_INDEX_16BIT, LARGE, large, p);
            } else {
                sceGuDrawArray(GU_TRIANGLE_STRIP, type, SPLIT, 0, p);
                bone.w.x += 1.0f / 64.0f;
                sceGuBoneMatrix(n - 1, &bone);
                p += SPLIT * (width(n) + sizeof(Body));
                sceGuDrawArray(GU_TRIANGLE_STRIP, type, STRIP - SPLIT, 0, p);
            }
        }
    }
}
