/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Opening a game's picture must save as many pixels as closing it restores. */
#define main launcher_fixture_main
#include "launcher-runtime-host.c"
#undef main
#include <assert.h>

int main(void) {
    size_t pairs = 0;
    setup_test_framebuffer(1U, fake_framebuffer);
    for (size_t i = 0; i < sizeof(beside_cover) / sizeof(beside_cover[0]); ++i) {
        assert(!(beside_cover[i].x % 2) && !(beside_cover[i].width % 2));
        assert(beside_cover[i].x + beside_cover[i].width <= TEST_FB_WIDTH);
        assert(beside_cover[i].y + beside_cover[i].height <= TEST_FB_HEIGHT);
        pairs += beside_cover[i].width / 2U * beside_cover[i].height;
    }
    assert(pairs == sizeof(beside_background) / sizeof(beside_background[0]));

    for (size_t i = 0; i < RG34XX_FB_BYTES; ++i)
        fake_framebuffer_reference[i] = fake_framebuffer[i] = (u8)(1 + i % 251);
    capture_beside_background();
    for (size_t i = 0; i < sizeof(beside_cover) / sizeof(beside_cover[0]); ++i) {
        for (unsigned y = 0; y < beside_cover[i].height; ++y)
            memset(fake_framebuffer + (beside_cover[i].y + y) * RG34XX_FB_STRIDE +
                   beside_cover[i].x * 4U, 0, beside_cover[i].width * 4U);
    }
    restore_beside_background();
    assert(!memcmp(fake_framebuffer_reference, fake_framebuffer, RG34XX_FB_BYTES));
    return 0;
}
