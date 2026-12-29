// SPDX-License-Identifier: GPL-2.0-or-later
// Four distinct, contiguous RAM transfers. The recorded sizes alone
// do not identify the source, destination, format or number per frame.
enum { ROW_WORDS = 128, ROWS = 301, IMAGES = 4 };
static const unsigned lines[IMAGES] = {209, 301, 290, 208};
static unsigned source[ROWS * ROW_WORDS] __attribute__((aligned(64)));
static unsigned dest[IMAGES][ROWS * ROW_WORDS] __attribute__((aligned(64)));
static unsigned extra[16 * ROW_WORDS] __attribute__((aligned(64)));

static void transfer_init(void) {
    unsigned x = 0x59e13b27;
    for (unsigned i = 0; i < ROWS * ROW_WORDS; i++) {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        source[i] = x;
    }
    sceKernelDcacheWritebackInvalidateAll();
}

static unsigned step(unsigned frame) {
    // The preceding list was synchronized. Check the first and last
    // word of each copy before preparing the next source.
    unsigned seed = (frame + 1) * 7919;
    if (frame) {
        for (unsigned i = 0; i < IMAGES; i++) {
            unsigned end = ROW_WORDS * lines[i] - 1;
            if (dest[i][0] != source[0] || dest[i][end] != source[end])
                sceKernelExitGame();
            seed = seed * 33 + dest[i][end];
        }
    }
    source[0] = seed;
    for (unsigned i = 0; i < IMAGES; i++)
        source[ROW_WORDS * lines[i] - 1] ^= seed;
    sceKernelDcacheWritebackInvalidateAll();
    return seed;
}

static void transfer_images(void) {
    for (unsigned i = 0; i < IMAGES; i++) {
        unsigned w = (i & 1) ? 256 : 128;
        int format = (i & 1) ? GU_PSM_5650 : GU_PSM_8888;
        sceGuCopyImage(format, 0, 0, w, lines[i], w, source, 0, 0, w, dest[i]);
    }
    // Short, misaligned, pitched and overlapping. Keep all four
    // fallbacks separate from the large destinations in the RAM check.
    sceGuCopyImage(GU_PSM_8888, 0, 0, 128, 1, 128, source, 0, 0, 128, extra);
    sceGuCopyImage(GU_PSM_8888, 1, 0, 128, 9, 128, source, 1, 1, 128, extra);
    sceGuCopyImage(GU_PSM_8888, 0, 0, 120, 4, 128, source, 0, 11, 128, extra);
    sceGuCopyImage(GU_PSM_8888, 0, 12, 128, 3, 128, extra, 0, 11, 128, extra);
    sceGuTexSync();
}
