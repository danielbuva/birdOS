// SPDX-License-Identifier: GPL-2.0-or-later
// Compile software-obj.c from both mGBA trees with -ffunction-sections.
// Compile the old object with -DGBAVideoSoftwareRendererPreprocessSprite=unusedPreprocess
// and -DGBAVideoSoftwareRendererPostprocessSprite=original.
// Link this test and both objects with -Wl,--gc-sections.
#include "gba/renderers/software-private.h"
#include <stdio.h>

typedef struct GBAVideoSoftwareRenderer Renderer;
void original(Renderer *, unsigned);

static uint32_t bits(void)
{
    static uint32_t seed = 1;
    seed = seed * 1664525u + 1013904223u;
    return seed;
}

static int same(const Renderer *a, const Renderer *b)
{
    return !memcmp(a->row, b->row, sizeof a->row) &&
           !memcmp(a->spriteLayer, b->spriteLayer, sizeof a->spriteLayer);
}

int main(void)
{
    static Renderer a, b;
    unsigned rows = 0, changed = 0;
    for (int start = 0; start < 240; ++start) {
        for (int x = 0; x < 240; ++x) {
            uint32_t sprite = bits();
            if (!(x % 5)) sprite = FLAG_UNWRITTEN;
            if (!(x % 7)) sprite |= FLAG_OBJWIN;
            a.spriteLayer[x] = b.spriteLayer[x] = sprite;
        }
        for (int end = start; end <= 240; ++end) {
            for (unsigned mode = 0; mode < 4; ++mode) {
                a.dispcnt = b.dispcnt = (mode >> 1) << 15;
                a.target2Obj = b.target2Obj = mode & 1;
                a.currentWindow.packed = b.currentWindow.packed = 16;
                a.objwin.packed = b.objwin.packed = bits() >> 24;
                a.blda = b.blda = 11;
                a.bldb = b.bldb = 9;
                a.start = b.start = start;
                a.end = b.end = end;
                for (int x = 0; x < 240; ++x)
                    a.row[x] = b.row[x] = bits();
                for (unsigned priority = 0; priority < 4; ++priority) {
                    original(&a, priority);
                    if (!mode && !same(&a, &b)) ++changed;
                    GBAVideoSoftwareRendererPostprocessSprite(&b, priority);
                    if (!same(&a, &b)) {
                        fprintf(stderr, "sprite mismatch at %d..%d mode %u priority %u\n",
                                start, end, mode, priority);
                        return 1;
                    }
                    ++rows;
                }
            }
        }
    }
    if (!changed) return 1;
    b.row[239] ^= FLAG_TARGET_1;
    if (same(&a, &b)) return 2;
    printf("ok - %u GBA sprite passes, %u changed without blending, flag fault detected\n",
           rows, changed);
    return 0;
}
