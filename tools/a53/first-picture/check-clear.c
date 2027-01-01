/* SPDX-License-Identifier: GPL-2.0-or-later */
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#define GL3_FLAG_HW_RENDER_ENABLE 1
#define MIN(a,b) ((a)<(b)?(a):(b))
#define string_is_equal(a,b) (strcmp((a),(b)) == 0)
typedef struct { int dummy; } gl3_filter_chain_t;
typedef struct { const char *ident; } context_t;
typedef struct {
    bool bird_past_black;
    bool bird_warmed;
    struct { bool rgb32; } video_info;
    unsigned flags;
    context_t *ctx_driver;
    gl3_filter_chain_t *filter_chain_default;
} gl3_t;
#define RETRO_HW_FRAME_BUFFER_VALID ((void*)(uintptr_t)-1)
bool bird_launch_session = true;
#include "clear.inc"

int main(void)
{
    gl3_filter_chain_t stock = {0}, other = {1};
    static uint16_t valid[320 * 240];
    context_t kms = {"kms"};
    gl3_t g = { .ctx_driver=&kms, .filter_chain_default=&stock };
    for (unsigned w = 1; w <= 512; w++) {
        g.bird_warmed = false;
        unsigned line = w * 2;
        unsigned pitch = line + 4;
        unsigned h = w % 39 + 3;
        size_t size = (h - 1) * pitch + line;
        uint8_t *data = malloc(size);
        assert(data);
        memset(data, 0xff, size);
        for (unsigned row = 0; row < h; row++)
            memset(data + pitch * row, 0, line);
        assert(!bird_use_clear(&g, data, w, h, pitch, 1, &stock) && !g.bird_past_black);
        assert(bird_use_clear(&g, data, w, h, pitch, 2, &stock));
        for (unsigned i = 0; i < line; ++i) {
            size_t at = (i % h) * pitch + i;
            data[at] = 1u << (i % 8);
            assert(!bird_use_clear(&g, data, w, h, pitch, 2, &stock) && g.bird_past_black);
            g.bird_past_black = false;
            data[at] = 0;
        }
        data[size-1] |= 1;
        assert(!bird_use_clear(&g, data, w, h, pitch, 2, &stock));
        data[size-1] = 0;
        g.bird_past_black = false;
        assert(!bird_use_clear(&g, data, w, h, pitch, 2, &other));
        g.bird_past_black = false;
        assert(!bird_use_clear(&g, data, w, h, pitch, 121, &stock));
        g.bird_past_black = false;
        assert(!bird_use_clear(&g, data, w, h, pitch-1, 2, &stock));
        g.bird_past_black = false;
        free(data);
    }
    g.bird_past_black = false;
    assert(!bird_use_clear(&g, RETRO_HW_FRAME_BUFFER_VALID, 320, 240, 640, 2, &stock));
    g.bird_past_black = false;
    assert(!bird_use_clear(&g, NULL, 320, 240, 640, 2, &stock));
    g.bird_past_black = false;
    bird_launch_session = false;
    assert(!bird_use_clear(&g, valid, 320, 240, 640, 2, &stock));
    g.bird_past_black = false;
    bird_launch_session = true;
    assert(!bird_use_clear(&g, valid, 513, 240, 1026, 2, &stock));
    assert(!bird_use_clear(&g, valid, 320, 513, 640, 2, &stock));
    assert(!bird_use_clear(&g, valid, 320, 240, 638, 2, &stock));
    g.flags=GL3_FLAG_HW_RENDER_ENABLE;
    assert(!bird_use_clear(&g, valid, 320, 240, 640, 2, &stock));
    g.flags=0;
    g.video_info.rgb32 = true;
    assert(!bird_use_clear(&g, valid, 320, 240, 1280, 2, &stock));
    g.video_info.rgb32 = false;
    kms.ident="wayland";
    assert(!bird_use_clear(&g, valid, 320, 240, 640, 2, &stock));
    puts("padding, channel, bounds, shader, driver and non-black checks passed");
    return 0;
}
