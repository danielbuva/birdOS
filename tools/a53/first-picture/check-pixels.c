/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <string.h>
#define BIRD_FLIP_ROWS 1
#include "picture.h"

int main(void)
{
    /* Pitch includes padding. The upper byte and padding are not visible. */
    enum { W = 360, H = 240, P = W * 4 + 128 };
    static uint8_t data[2 * H][P];
    struct picture black = measure(data[0], W, H, P);
    assert(!game_picture(&black, false) && !game_picture(&black, true));
    memset(data, 255, sizeof(data));
    struct picture white = measure(data[0], W, H, P);
    assert(!game_picture(&white, false) && !game_picture(&white, true));
    for (unsigned y = 0; y < H; ++y)
        for (unsigned x = 0; x < W; ++x)
            memset(&data[y][x * 4], 0, 3);
    assert(black.digest == measure(data[0], W, H, P).digest);

    memset(&data[194], 255, 40 * P);
    struct picture notice = measure(data[0], W, H, P);
    assert(notice.spread && !game_picture(&notice, false));
    memset(&data[99], 180, 6 * P);
    struct picture pattern = measure(data[0], W, H, P);
    assert(game_picture(&pattern, false) && !game_picture(&pattern, true));

    memset(data, 0, sizeof(data));
    for (unsigned y = 0; y < H; ++y)
        for (unsigned x = 0; x < W; ++x)
            data[y][x * 4 + 2 - 3 * y / H] = 248;
    struct picture bars = measure(data[0], W, H, P);
    assert(game_picture(&bars, true));
    /* An incomplete tile away from all three center probes. */
    memset(&data[H / 6][W], 0, 4);
    struct picture tile = measure(data[0], W, H, P);
    assert(!memcmp(tile.samples, bars.samples, sizeof(bars.samples)));
    assert(tile.wrong && !game_picture(&tile, true));
    data[H / 6][W + 2] = 248;
    memset(data[H / 2], 0, P);
    struct picture wrong = measure(data[0], W, H, P);
    assert(!game_picture(&wrong, true));
    uint32_t left[64], right[64];
    assert(!measure_rows(data[0], W, H, P, left));
    assert(measure_rows(data[0], W, 2 * H, P, left));
    data[385][W] ^= 1;
    data[390][W + 3] ^= 1; /* alpha */
    data[391][W] ^= 1;     /* unsampled */
    data[395][W + 2] ^= 1;
    assert(measure_rows(data[0], W, 2 * H, P, right));
    for (unsigned i = 0; i < 64; i++)
        assert((left[i] != right[i]) == (i == 61 || i == 63));
    return 0;
}
