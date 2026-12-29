// SPDX-License-Identifier: GPL-2.0-or-later
// Switch between staged and direct rectangles within a picture. Cross
// the 65,536 output vertex limit in single indexed and sequential draws.
enum { HALF = 32768, COUNT = HALF + 2 };
typedef struct { unsigned color; float x, y, z; } Corner;
static Corner corners[COUNT] __attribute__((aligned(64)));
static unsigned short order[COUNT] __attribute__((aligned(64)));
static Corner projected[] __attribute__((aligned(64))) = {
    {0, -.8f, -.6f, .25f}, {0xffc08044, -.6f, -.4f, .25f},
    {0, 50.f, .1f, .25f}, {0xff7fd032, 51.f, .3f, .25f},
    {0, .7f, -.4f, .25f}, {0xff1396a3, .5f, -.2f, .25f},
};

static void images_init(void) {
    for (unsigned i = 0; i < COUNT / 2; ++i) {
        unsigned x = 160 + i % 128, y = 40 + (i / 128) % 128;
        corners[i * 2] = (Corner){0, x, y, 0};
        corners[i * 2 + 1] = (Corner){0xff000000 | (0xffffff & (i * 32771u)), x + 1, y + 1, 1};
        order[i * 2] = COUNT - i * 2 - 2;
        order[i * 2 + 1] = COUNT - i * 2 - 1;
    }
    sceKernelDcacheWritebackAll();
}

static void textured_grid(unsigned frame) {
    const int type = GU_COLOR_8888 | GU_VERTEX_32BITF;
    const int through = type | GU_TRANSFORM_2D;
    ScePspFMatrix4 m = {{1, 0, 0, 0}, {0, 1, 0, 0}, {0, 0, 1, 0}, {0, 0, 0, 1}};
    sceGuSetMatrix(GU_PROJECTION, &m);
    sceGuSetMatrix(GU_VIEW, &m);
    sceGuSetMatrix(GU_MODEL, &m);
    sceGuDepthRange(60000, 5000);
    sceGuDrawArray(GU_SPRITES, through, 4, 0, corners);
    sceGuScissor(1, 0, 480, 272);
    // Seven corners include an unmatched last vertex.
    sceGuDrawArray(GU_SPRITES, through, 7, 0, corners + 4);
    sceGuScissor(2, 0, 480, 272);
    sceGuDrawArray(GU_SPRITES, type, 6, 0, projected);
    sceGuScissor(3, 0, 480, 272);
    int n = frame == 3 ? HALF : frame == 7 ? HALF + 1 :
            frame == 10 || frame == 11 ? COUNT : 16 + (frame & 1);
    if (frame & 1)
        sceGuDrawArray(GU_SPRITES, through | GU_INDEX_16BIT, n, order, corners);
    else
        sceGuDrawArray(GU_SPRITES, through, n, 0, corners);
    sceGuScissor(4, 0, 480, 272);
    sceGuDrawArray(GU_SPRITES, through, 2, 0, corners + HALF);
}
