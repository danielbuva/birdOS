// SPDX-License-Identifier: GPL-2.0-or-later
// Large through-mode draws to check write-only rectangle expansion and rollover.
enum { PAIRS = 1024, CORNERS = 2 * PAIRS };
typedef struct { float u, v; unsigned color; float x, y, z; } Corner;
static Corner corners[CORNERS] __attribute__((aligned(64)));
static unsigned short order[CORNERS] __attribute__((aligned(64)));
static unsigned image[64 * 64] __attribute__((aligned(64)));

static void images_init(void) {
    for (unsigned i = 0; i < 64 * 64; ++i)
        image[i] = 0xb0000000 | ((i * 0x170539u) & 0xffffff);
    for (unsigned i = 0; i < PAIRS; ++i) {
        float x = (i % 32) * 15 + 3.5f, y = (i / 32) * 8 + 1.5f;
        float u = (i * 9) % 51, v = (i * 3) % 55;
        unsigned color = 0xc0808080 | (i * 0x38511u & 0x7f7f7f);
        float x1 = x + 8.f, y1 = y + 5.f;
        // All four orientations. The first vertex has a different color.
        corners[2*i] = (Corner){u, v, ~color, i & 1 ? x1 : x, i & 2 ? y1 : y, 1};
        corners[2*i + 1] = (Corner){u + 13, v + 9, color, i & 1 ? x : x1, i & 2 ? y : y1, 4};
        unsigned k = (i * 37) % PAIRS;
        order[2*i] = 2 * k;
        order[2*i + 1] = 2 * k + 1;
    }
    sceKernelDcacheWritebackAll();
}

static void textured_grid(unsigned frame) {
    sceGuEnable(GU_TEXTURE_2D);
    sceGuTexMode(GU_PSM_8888, 0, 0, 0);
    sceGuTexImage(0, 64, 64, 64, image);
    sceGuTexFunc(GU_TFX_MODULATE, GU_TCC_RGBA);
    const int type = GU_TEXTURE_32BITF | GU_COLOR_8888 | GU_VERTEX_32BITF | GU_TRANSFORM_2D;
    for (unsigned i = 0; i < (frame == 11 ? 16 : 8); ++i) {
        int filter = (i ^ frame) & 2 ? GU_LINEAR : GU_NEAREST;
        sceGuTexFilter(filter, filter);
        sceGuScissor((i * 31 + frame) & 63, 0, 480, 272);
        if (i & 1)
            sceGuDrawArray(GU_SPRITES, type | GU_INDEX_16BIT, CORNERS, order, corners);
        else
            sceGuDrawArray(GU_SPRITES, type, CORNERS, 0, corners);
    }
    sceGuDisable(GU_TEXTURE_2D);
}
