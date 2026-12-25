/* SPDX-License-Identifier: GPL-2.0-or-later
 *
 * Original DS geometry diagnostic: two overlapping 40 x 20 quad grids.
 * 1600 submitted quads; 3280 submitted vertices per scene. Each scene
 * has an opaque layer and a closer, partially translucent textured layer.
 * The checker motif, RGB tints and motions are generated from arithmetic.
 *
 * DS MMIO/command definitions checked against devkitPro libnds videoGL.h
 * and dma.h, and DSperate 6e87946d10732cd6d56b6399bdf4d53029086b42
 * src/core/gpu/gpu3d.cpp and src/core/dma/dma.cpp.
 *
 * Intended visual: a checker textile pattern moving across the main screen,
 * with differently tinted rows and a moving translucent layer above it.
 * After 1800 scene submissions/VBlank waits, a solid bright green screen
 * marks completion. The exact cadence needs runtime verification; VBlank
 * waits do not establish that a slow frame fits in a single display period.
 */
#include "ds.h"

#define FIFO 0x04000400u
#define GXSTAT 0x04000600u
#define DMA3_SRC 0x040000d4u
#define DMA3_DST 0x040000d8u
#define DMA3_CNT 0x040000dcu

enum { COLS = 40, ROWS = 20, STRIP_WORDS = 4 + (COLS + 1) * 7 + 1 };
static u32 strip_words[STRIP_WORDS] __attribute__((aligned(32)));

static u32 rgb(unsigned r, unsigned g, unsigned b)
{
    return r | (g << 5) | (b << 10);
}

static u32 xy(s32 x, s32 y)
{
    return (u32)(u16)x | ((u32)(u16)y << 16);
}

/* Small control packets take the CPU's packed FIFO port; the bulk strip
 * packets use DMA3 in geometry-FIFO timing mode and fixed destination. */
static void fifo_space(void)
{
    while (!(R32(GXSTAT) & (1u << 25))) {}
}

static void fifo_cmd1(u32 cmd, u32 arg)
{
    fifo_space();
    R32(FIFO) = cmd;
    R32(FIFO) = arg;
}

static void matrix_move(s32 x, s32 y, s32 z)
{
    fifo_space();
    /* MTX_MODE = position, MTX_IDENTITY, MTX_TRANS (three 20.12 args). */
    R32(FIFO) = 0x001c1510;
    R32(FIFO) = 1;
    R32(FIFO) = (u32)x;
    R32(FIFO) = (u32)y;
    R32(FIFO) = (u32)z;
}

/* ARM946E-S cache line is 32 bytes. DMA must see the actual main RAM.
 * The boot stub need not enable the D-cache; clean only when enabled.
 * This diagnostic must be compiled for ARM state (not Thumb). */
static void sync_strip(void)
{
    u32 control;
    __asm__ volatile("mrc p15, 0, %0, c1, c0, 0" : "=r"(control));
    if (control & 4u) {
        u32 p = (u32)(void *)strip_words;
        u32 end = p + sizeof strip_words;
        for (; p < end; p += 32)
            __asm__ volatile("mcr p15, 0, %0, c7, c10, 1" :: "r"(p) : "memory");
    }
    __asm__ volatile("mcr p15, 0, %0, c7, c10, 4" :: "r"(0u) : "memory");
}

static void submit_strip(unsigned row, unsigned layer, unsigned tick)
{
    u32 *p = strip_words;
    s32 y = -3520 + (s32)row * 352;
    s32 v = (s32)row * 128 + (s32)((tick + layer * 29) & 127);
    u32 alpha = layer ? (12u + ((row + (tick >> 3)) & 7u)) : 31u;

    /* POLYGON_ATTR, COLOR, BEGIN_VTXS (quad strip), padding NOP.
     * Enable both faces and vary polygon IDs by row and layer. */
    *p++ = 0x00402029u;
    *p++ = 0xc0u | (alpha << 16) | ((1u + row + layer * ROWS) << 24);
    *p++ = layer ? rgb(31, 12 + (row & 7), 9 + (row & 7))
                 : rgb(10 + (row & 7), 22, 31);
    *p++ = 3;
    for (unsigned col = 0; col <= COLS; ++col) {
        s32 x = -3520 + (s32)col * 176;
        s32 u = (s32)col * 128 + (s32)((tick * 3 + layer * 19) & 127);
        /* TEXCOORD, VTX_16, TEXCOORD, VTX_16; six parameter words.
         * Texture coords are 12.4 fixed, vertices are signed 4.12 fixed. */
        *p++ = 0x23222322u;
        *p++ = xy(u, v);
        *p++ = xy(x, y);
        *p++ = 0;
        *p++ = xy(u, v + 128);
        *p++ = xy(x, y + 352);
        *p++ = 0;
    }
    *p++ = 0x41;  /* END_VTXS, padding NOPs */

    sync_strip();
    R32(DMA3_SRC) = (u32)(void *)strip_words;
    R32(DMA3_DST) = FIFO;
    /* Enable, source increment, destination fixed, 32-bit, timing 7. */
    R32(DMA3_CNT) = 0xbc400000u | (u32)STRIP_WORDS;
    while (R32(DMA3_CNT) & (1u << 31)) {}
}

static void draw(unsigned tick)
{
    /* Independent, deterministic triangular-wave offsets. Keep the entire
     * mosaic within the identity projection's clip volume. */
    s32 wave_x = (s32)(tick & 63u);
    s32 wave_y = (s32)((tick + 23u) & 63u);
    if (wave_x > 31) wave_x = 63 - wave_x;
    if (wave_y > 31) wave_y = 63 - wave_y;

    matrix_move(0, 0, 768);
    for (unsigned row = 0; row < ROWS; ++row)
        submit_strip(row, 0, tick);
    matrix_move((wave_x - 16) * 20, (wave_y - 16) * 20, -768);
    for (unsigned row = 0; row < ROWS; ++row)
        submit_strip(row, 1, tick);
    fifo_cmd1(0x50, 1);   /* swap, manual translucent sorting, Z buffer */
}

void arm9_main(void)
{
    /* Turn on LCD, engine A, 3D raster, 3D geometry, engine B;
     * display main engine on top, 3D output as main BG0. */
    R16(0x04000304u) = 0x820f;
    R32(0x04000000u) = 0x00010108;
    R16(0x04000008u) = 0;
    R16(0x05000000u) = rgb(1, 1, 3);

    /* Create a tiny original 8x8 opaque direct-colour texture in VRAM A
     * while CPU-visible, then map the bank as texture slot zero. */
    R8(0x04000240u) = 0x80;
    for (unsigned y = 0; y < 8; ++y)
        for (unsigned x = 0; x < 8; ++x) {
            u32 c = ((x ^ y) & 2u) ? rgb(31, 31, 31) : rgb(8, 20, 13);
            if (x == 0 || y == 0) c = rgb(31, 26, 7);
            R16(0x06800000u + 2 * (y * 8 + x)) = (u16)(0x8000u | c);
        }
    R8(0x04000240u) = 0x83;

    R16(0x04000060u) = 0x0009;    /* texture mapping and alpha blending */
    R32(0x04000350u) = rgb(2, 3, 6) | (31u << 16);
    R16(0x04000354u) = 0x7fff;

    fifo_cmd1(0x60, 0xbfff0000u);   /* full 256x192 viewport */
    fifo_space();
    R32(FIFO) = 0x00001510;         /* projection mode, identity */
    R32(FIFO) = 0;
    fifo_cmd1(0x2a, (7u << 26) | (3u << 16)); /* direct RGB555, S/T repeat */

    for (unsigned tick = 0; tick < 1800; ++tick) {
        draw(tick);
        ds_vblank();
    }

    /* Completion indication with no further geometry or DMA load. */
    R32(0x04000350u) = rgb(0, 31, 8) | (31u << 16);
    fifo_cmd1(0x50, 1);
    for (;;) ds_vblank();
}
