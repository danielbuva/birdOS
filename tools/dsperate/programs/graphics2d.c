/* SPDX-License-Identifier: GPL-2.0-or-later */
/* Original diagnostic: four Engine A backgrounds, two affine rotators,
 * 128 animated objects, two hardware windows and alpha blending.
 * NDS register layout: GBATEK, NDS Video; cross-checked against DSperate
 * 6e87946d10732cd6d56b6399bdf4d53029086b42 engine2d and vram_map.
 * All artwork is generated here, and all animation is vblank-driven.
 */
#include "ds.h"

#define IO 0x04000000u
#define BG 0x06000000u
#define OBJ 0x06400000u
#define BGP 0x05000000u
#define OBJP 0x05000200u
#define OAM 0x07000000u

static u16 rgb(u32 r, u32 g, u32 b)
{
    return (u16)((r & 31u) | ((g & 31u) << 5) | ((b & 31u) << 10));
}

/* Quarter wave in signed 8.8 units, reflected over 64 phases. */
static s32 wave(u32 phase)
{
    static const s16 quarter[17] = {
        0, 25, 50, 74, 98, 121, 142, 162, 181,
        198, 213, 226, 237, 245, 251, 255, 256
    };
    u32 p = phase & 63u;
    u32 i = p & 15u;
    if (p & 16u) i = 16u - i;
    return (p & 32u) ? -(s32)quarter[i] : (s32)quarter[i];
}

/* Transparent index zero lets the distinct lower-priority planes through.
 * BG0: sparse warm diagonals; BG1: cyan dots; BG2: gold spokes;
 * BG3: deep blue checkerboard (opaque). */
static u8 pixel(u32 layer, u32 t, u32 x, u32 y)
{
    u32 c = 1u + layer * 16u + ((t + x + 2u * y) & 7u);
    if (layer == 0u && ((x + y + t) & 7u) != 0u) return 0;
    if (layer == 1u && ((x + t) & 3u) != 0u) return 0;
    if (layer == 1u && ((y + (t >> 2)) & 3u) != 0u) return 0;
    if (layer == 2u && ((x ^ y ^ t) & 3u) > 1u) return 0;
    return (u8)c;
}

static void tiles_and_maps(void)
{
    u32 b, t, y, x;
    for (b = 0; b < 4; ++b) {
        u32 chars = BG + b * 0x4000u;
        u32 map = BG + (28u + b) * 0x800u;
        for (t = 0; t < 16; ++t) {
            for (y = 0; y < 8; ++y) {
                for (x = 0; x < 8; x += 2) {
                    u16 pair = (u16)pixel(b, t, x, y);
                    pair |= (u16)((u16)pixel(b, t, x + 1u, y) << 8);
                    R16(chars + t * 64u + y * 8u + x) = pair;
                }
            }
        }
        for (y = 0; y < 32; ++y) {
            if (b < 2u) {
                for (x = 0; x < 32; ++x) {
                    t = (x ^ y ^ (y >> 1) ^ (b * 3u)) & 15u;
                    /* Text tiles use 16-bit index and optional H/V flips. */
                    R16(map + 2u * (32u * y + x)) = (u16)(t | ((x & 1u) << 10) | ((y & 1u) << 11));
                }
            } else {
                /* Affine map has one byte per tile. VRAM is written in
                 * halfwords, so pack adjacent map indices. */
                for (x = 0; x < 32; x += 2) {
                    t = (x ^ y ^ (y >> 1) ^ (b * 3u)) & 15u;
                    R16(map + 32u * y + x) = (u16)(t | ((t ^ 1u) << 8));
                }
            }
        }
    }
}

static void palettes_and_objects(void)
{
    u32 t, y, x;
    R16(BGP) = rgb(2, 3, 5);
    R16(0x05000400u) = rgb(3, 6, 10);
    for (t = 0; t < 8; ++t) {
        R16(BGP + 2u * (1u + t)) = rgb(31, 5u + t, 6u + t);
        R16(BGP + 2u * (17u + t)) = rgb(4u + t, 31, 23u + t);
        R16(BGP + 2u * (33u + t)) = rgb(31, 16u + t, 4u);
        R16(BGP + 2u * (49u + t)) = rgb(2u + t, 5u + t, 12u + 2u * t);
    }
    for (t = 0; t < 4; ++t) {
        R16(OBJP + 2u * (16u * t + 1u)) = rgb(31, 31, 31);
        R16(OBJP + 2u * (16u * t + 2u)) = rgb(31u - t * 7u, 6u + t * 7u, 20u + t * 3u);
        for (y = 0; y < 8; ++y) {
            for (x = 0; x < 8; x += 4) {
                u32 k;
                u16 packed = 0;
                for (k = 0; k < 4; ++k) {
                    s32 dx = (s32)(x + k) * 2 - 7;
                    s32 dy = (s32)y * 2 - 7;
                    u32 q = (u32)(dx * dx + dy * dy);
                    u16 p = q > 58u ? 0u : q > 26u ? 1u : 2u;
                    packed |= (u16)(p << (4u * k));
                }
                R16(OBJ + t * 32u + y * 4u + (x >> 1)) = packed;
            }
        }
    }
}

static void affine(u32 base, u32 phase, s32 cx, s32 cy)
{
    s32 c = wave(phase + 16u), s = wave(phase);
    /* Transform screen coordinates to image coordinates around (128,96). */
    R16(base + 0u) = (u16)c;
    R16(base + 2u) = (u16)-s;
    R16(base + 4u) = (u16)s;
    R16(base + 6u) = (u16)c;
    R32(base + 8u) = (u32)(cx * 256 - c * 128 + s * 96);
    R32(base + 12u) = (u32)(cy * 256 - s * 128 - c * 96);
}

static void draw_frame(u32 f)
{
    u32 i;
    s32 offset = wave(f >> 2) >> 4;
    u32 alpha = 8u + (u32)((wave(f >> 3) + 256) >> 7);
    R16(IO + 0x10u) = (u16)((f >> 1) & 255u);
    R16(IO + 0x12u) = (u16)((f >> 2) & 255u);
    R16(IO + 0x14u) = (u16)(-(s32)(f >> 2) & 255);
    R16(IO + 0x16u) = (u16)((f >> 1) & 255u);
    affine(IO + 0x20u, f >> 1, 128, 128);
    affine(IO + 0x30u, 0u - (f >> 2), 128 + offset, 128 - offset);

    /* WIN0: hide BG1, leave alpha on. WIN1: hide BG2, disable effects.
     * Outside: all layers with effects. Rectangles cross moving objects. */
    R16(IO + 0x40u) = (u16)(((32 + offset) << 8) | (144 + offset));
    R16(IO + 0x44u) = (u16)((24u << 8) | 120u);
    R16(IO + 0x42u) = (u16)((144u << 8) | 232u);
    R16(IO + 0x46u) = (u16)(((80 - offset) << 8) | (176 - offset / 2));
    R16(IO + 0x52u) = (u16)(alpha | ((16u - alpha) << 8));

    /* 16 by 8 grid of 8x8 sprites. The rows stay spaced so that the
     * per-line hardware object budget can show all sprites. Every fourth
     * object is a semi-transparent hardware object. */
    for (i = 0; i < 128u; ++i) {
        u32 col = i & 15u, row = i >> 4;
        s32 wiggle = wave((f >> 2) + row * 7u) >> 6;
        u32 sx = (u32)((s32)(16u * col + 4u) + wiggle) & 511u;
        u32 sy = (u32)((s32)(24u * row + 8u) + (wave((f >> 3) + col * 5u) >> 7)) & 255u;
        u32 pal = (i + (f >> 5)) & 3u;
        R16(OAM + 8u * i) = (u16)(sy | ((i & 3u) == 0u ? 0x0400u : 0u));
        R16(OAM + 8u * i + 2u) = (u16)sx;
        R16(OAM + 8u * i + 4u) = (u16)(pal | (pal << 12));
        R16(OAM + 8u * i + 6u) = 0;
    }
}

void arm9_main(void)
{
    u32 f;
    /* Power both 2D engines and LCD, Engine A on top display. Forced blank
     * during setup. VRAM A = Engine A BG, VRAM B = Engine A OBJ. */
    R16(IO + 0x304u) = 0x8203u;
    R32(IO) = 0x00010080u;
    R32(IO + 0x1000u) = 0x00010080u;
    R8(IO + 0x240u) = 0x81u;
    R8(IO + 0x241u) = 0x82u;
    tiles_and_maps();
    palettes_and_objects();

    /* Mode 2: BG0/1 text, BG2/3 affine, 256x256 maps. Priority = layer. */
    for (f = 0; f < 4u; ++f) {
        u32 cnt = f | (f << 2) | ((28u + f) << 8);
        if (f < 2u) cnt |= 0x0080u; /* 256-colour text */
        else cnt |= 0x6080u;       /* 256x256, wrap affine */
        R16(IO + 8u + f * 2u) = (u16)cnt;
    }
    R16(IO + 0x48u) = 0x1B3Du;
    R16(IO + 0x4Au) = 0x003Fu;
    /* All planes and objects can participate as either alpha target. */
    R16(IO + 0x50u) = 0x3F5Fu;
    R16(IO + 0x6Cu) = 0;
    R16(IO + 0x106Cu) = 0;
    draw_frame(0);
    R32(IO + 0x1000u) = 0x00010000u; /* sub-screen: solid backdrop */
    R32(IO) = 0x00017F12u; /* graphics display, BG0-3, OBJ, WIN0/1, 1D OBJ, mode 2 */

    for (f = 0; f < 1800u; ++f) {
        ds_vblank();
        draw_frame(f);
    }
    for (;;) ds_vblank();
}
