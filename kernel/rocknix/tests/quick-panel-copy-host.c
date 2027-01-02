/* SPDX-License-Identifier: GPL-2.0-or-later
 * A tap on Menu, drawn out of sight and then shown. The hidden copy starts as
 * poison: none may be left in the area that is shown, and nothing may be drawn
 * outside it. Where a look draws the same panel twice, the screen must also be
 * the very one that drawing on the screen itself gives (quick_open(0)). */
#define main film_main
#include "../../../tools/look/film.c"
#undef main
#include <assert.h>

#define PIXELS (RG34XX_FB_WIDTH * RG34XX_FB_HEIGHT)
#define POISON 0xa6a6a6a6U
static u32 back[PIXELS], direct[PIXELS], expect[PIXELS];
static u32 *const shown = (u32 *)(void *)film_screen;

static void fresh(void) {
    assert(!saver && !quick_screen);
    fb = film_screen;
    memcpy(shown, back, sizeof(back));
    memset(quick_ready, 0xa6, sizeof(quick_ready));
}

/* The screen that the hidden copy must become. */
static unsigned hidden_area(void) {
    const struct quick_rect a = quick_area;
    assert(a.x0 >= 0 && a.y0 >= 0 && a.x1 <= (int)RG34XX_FB_WIDTH && a.y1 <= (int)RG34XX_FB_HEIGHT);
    assert(a.x0 < a.x1 && a.y0 < a.y1);
    memcpy(expect, back, sizeof(expect));
    for (int y = 0; y < (int)RG34XX_FB_HEIGHT; y++)
        for (int x = 0; x < (int)RG34XX_FB_WIDTH; x++) {
            int at = y * (int)RG34XX_FB_WIDTH + x;
            int in = y >= a.y0 && y < a.y1 && x >= a.x0 && x < a.x1;
            assert(in == (quick_ready[at] != POISON));
            if (in) expect[at] = quick_ready[at];
        }
    return (unsigned)((a.x1 - a.x0) * (a.y1 - a.y0));
}

int main(int argc, char **argv) {
    unsigned taps = 0, same = 0, least = ~0U, most = 0;
    assert(argc == 2);
    film_root = argv[1];
    storage_ready = 1;
    framebuffer_path = FRAMEBUFFER_PATH_RG34XX_XRGB8888;
    quick_light_max = 100;
    menu_dim_light_fd = (int)fixed_open("/original-brightness", O_RDONLY);
    assert(menu_dim_light_fd >= 0);
    for (u32 i = 0; i < PIXELS; i++) back[i] = (i * 2654435761U) >> 8;
    for (u32 lang = 0; lang < menu_setting[SETTING_LANGUAGE].count; lang++) {
        assert(use_language(lang));
        for (int lock = 0; lock < 3; lock++)
            for (int battery = -1; battery < 101; battery += 101) {
                menu_lock = (u8)lock;
                battery_percent = battery;
                fresh();
                if (!quick_open(0)) continue;
                memcpy(direct, shown, sizeof(direct));
                stop_saver();
                assert(!memcmp(shown, back, sizeof(back)));
                fresh();
                assert(quick_open(0));
                int steady = !memcmp(direct, shown, sizeof(direct));
                stop_saver();

                fresh();
                assert(quick_open(1));
                unsigned area = hidden_area();
                assert(!memcmp(shown, back, sizeof(back))); /* out of sight */
                quick_present();
                assert(!memcmp(shown, expect, sizeof(expect)));
                if (steady) assert(!memcmp(shown, direct, sizeof(direct)));
                same += (unsigned)steady;
                if (area < least) least = area;
                if (area > most) most = area;
                stop_saver();
                assert(!memcmp(shown, back, sizeof(back)));

                /* The menu draws while Menu is down: seen once the panel goes,
                 * and at once if it never came. */
                for (int cancel = 0; cancel < 2; cancel++) {
                    fresh();
                    assert(quick_open(1));
                    (void)hidden_area();
                    ((volatile u32 *)fb)[5] ^= 1U;
                    ((volatile u32 *)fb)[PIXELS / 2 + RG34XX_FB_WIDTH / 2] ^= 1U;
                    if (cancel) menu_cancel();
                    else {
                        quick_present();
                        assert(!memcmp(shown, expect, sizeof(expect)));
                        stop_saver();
                    }
                    assert(shown[5] == (back[5] ^ 1U));
                    shown[5] ^= 1U;
                    shown[PIXELS / 2 + RG34XX_FB_WIDTH / 2] ^= 1U;
                    assert(!memcmp(shown, back, sizeof(back)));
                }
                taps++;
            }
    }
    assert(taps);
    printf("%u taps, %u also as drawn directly, %u to %u of %u pixels copied\n", taps, same, least, most, (unsigned)PIXELS);
    return 0;
}
