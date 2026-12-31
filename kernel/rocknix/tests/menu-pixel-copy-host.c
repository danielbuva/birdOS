/* SPDX-License-Identifier: GPL-2.0-or-later */
/* The real menu's overlay copy primitive, with ordinary in-memory pixels. */
#define FILM_PLAIN 1
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

enum { PIXELS = RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT, PAD = 16 };
static u32 source[PIXELS + PAD], result[PIXELS + PAD];

int main(void)
{
    for (u32 i = 0; i < PIXELS + PAD; ++i)
        source[i] = 0x00340000U ^ (i * 1973U);
    const u32 lengths[] = {0,1,2,3,4,5,6,7,8,9,15,16,17,30,31,32,
                           RG34XX_FB_WIDTH - 1, RG34XX_FB_WIDTH, RG34XX_FB_WIDTH + 1};
    unsigned cases = 0;
    for (unsigned n = 0; n < sizeof(lengths)/sizeof(*lengths); ++n) {
        for (u32 x = 0; x < 8; ++x) {
            for (u32 y = 0; y < 8; ++y) {
                for (u32 i = 0; i < RG34XX_FB_WIDTH + PAD; ++i) result[i] = 0x12345678U;
                copy_pixels(result + y, source + x, lengths[n]);
                for (u32 i = 0; i < RG34XX_FB_WIDTH + PAD; ++i) {
                    u32 expected = i >= y && i-y < lengths[n] ? source[x+i-y] : 0x12345678U;
                    assert(result[i] == expected);
                }
                ++cases;
            }
        }
    }
    copy_screen(result,source);
    assert(!memcmp(result,source,(size_t)PIXELS * sizeof(u32)));
    printf("menu pixel copy: %u ordinary row spans and one full image\n",cases);
    return 0;
}
