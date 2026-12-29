// SPDX-License-Identifier: GPL-2.0-or-later
static unsigned char maps[128][64*64] __attribute__((aligned(64)));
static unsigned clut[64][256] __attribute__((aligned(64)));

static void images_init(void) {
    for (int m = 0; m < 128; m++)
        for (int i = 0; i < 64*64; i++)
            maps[m][i] = (i ^ (i >> 6)) + m * (i >> 4);
    for (unsigned m = 0; m < 64; m++)
        for (unsigned i = 0; i < 256; i++)
            clut[m][i] = 0xff000000 | ((i * 0x53251 + m * 0x7182) & 0xffffff);
    sceKernelDcacheWritebackAll();
}

typedef struct { unsigned short u, v; short x, y, z; } TexVertex;

static void textured_grid(unsigned frame) {
    sceGuEnable(GU_TEXTURE_2D);
    sceGuTexMode(GU_PSM_T8, 0, 0, 0);
    sceGuTexFilter(GU_NEAREST, GU_NEAREST);
    sceGuTexFunc(GU_TFX_REPLACE, GU_TCC_RGBA);
    sceGuClutMode(GU_PSM_8888, 0, 255, 0);
    for (unsigned i = 0; i < 256; i++) {
        unsigned image = (i * 29) & 127;
        unsigned bank = (i * 5 + (i >> 7) * 11 + frame * 3) & 63;
        int x = (i & 15) * 30, y = (i >> 4) * 17;
        TexVertex *p = sceGuGetMemory(2 * sizeof(TexVertex));
        p[0] = (TexVertex){0, 0, x, y, 0};
        p[1] = (TexVertex){64, 64, x+30, y+17, 0};
        sceGuClutLoad(32, clut[bank]);
        sceGuTexImage(0, 64, 64, 64, maps[image]);
        sceGuDrawArray(GU_SPRITES, GU_TEXTURE_16BIT | GU_VERTEX_16BIT |
                       GU_TRANSFORM_2D, 2, 0, p);
    }
    sceGuDisable(GU_TEXTURE_2D);
}
