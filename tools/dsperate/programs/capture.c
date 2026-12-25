// SPDX-License-Identifier: GPL-2.0-or-later
/* Original Nintendo DS display-capture diagnostic, no imported assets.
 *
 * Hardware references: GBATEK, "DS Video Capture and Main Memory Display
 * Mode", "DS VRAM Banks", "DS Display Control"; devkitPro/libnds video.h.
 * The display capture unit captures engine A's composition, NOT engine B.
 * A draws a generated RGB555 bitmap; hardware captures that picture into
 * LCDC bank B. ARM9 checks samples in B, copies the actual captured pixels
 * through DMA3 into engine B's bitmap, and checks that destination.
 * POWCNT1 changes which physical LCD displays engine A every 120 waits.
 * Thus both physical LCDs show a captured picture in turn (not two capture
 * engines). This exercises a 2D source, never 3D or source-B blending.
 */
#include "ds.h"

#define A_BG ((volatile u16 *)0x06000000)
#define CAPTURE_VRAM ((volatile u16 *)0x06820000)
#define B_BG ((volatile u16 *)0x06200000)
#define CAPCNT R32(0x04000064)
#define DMA3CNT R32(0x040000dc)
#define CAP_ENABLE (1u << 31)
#define PIXELS (256u * 192u)

static u16 rgb(u32 r, u32 g, u32 b)
{
    return (u16)(0x8000u | r | (g << 5) | (b << 10));
}

static u16 pattern(u32 x, u32 y, u32 serial)
{
    /* Unique per-capture barcode; also makes stale successful captures fail. */
    if (y >= 24u && y < 26u) {
        return (serial & (1u << (x >> 4))) ? rgb(31, 26, 1) : rgb(2, 5, 21);
    }
    /* Asymmetric original colour grid: orientation, stride and row errors
       are immediately visible. */
    return rgb(4u + ((x >> 5) * 3u), 3u + ((y >> 5) * 5u),
               3u + (((x >> 5) ^ (y >> 5)) * 3u));
}

static void bitmap_setup(u32 base)
{
    R16(base + 0x0c) = 0x4084; /* BG2, direct RGB555, 256x256, base 0 */
    R16(base + 0x20) = 0x0100; /* BG2PA: identity */
    R16(base + 0x22) = 0;
    R16(base + 0x24) = 0;
    R16(base + 0x26) = 0x0100; /* BG2PD */
    R32(base + 0x28) = 0;
    R32(base + 0x2c) = 0;
    R16(base + 0x50) = 0;      /* no colour effect */
    R16(base + 0x6c) = 0;      /* no master brightness adjustment */
    R32(base) = 0x00010405;   /* graphics mode 1, BG mode 5, BG2 on */
}

static void barcode(u32 serial)
{
    for (u32 y = 24; y < 26; ++y)
        for (u32 x = 0; x < 256; x += 2) {
            u32 color = pattern(x, y, serial);
            R32(0x06000000u + 2u * (y * 256u + x)) = color | (color << 16);
        }
}

static u32 check_samples(volatile u16 *image, u32 serial)
{
    u32 mismatches = 0;
    /* 192 cells plus opposite image corners, including all 16 serial bits.
       Read actual hardware-capture VRAM; no expected image is copied to B. */
    for (u32 y = 8; y < 192; y += 16)
        for (u32 x = 8; x < 256; x += 16)
            mismatches += (image[y * 256u + x] != pattern(x, y, serial));
    mismatches += (image[0] != pattern(0, 0, serial));
    mismatches += (image[255] != pattern(255, 0, serial));
    mismatches += (image[191u * 256u] != pattern(0, 191, serial));
    mismatches += (image[PIXELS - 1] != pattern(255, 191, serial));
    return mismatches;
}

static void result_strip(u32 serial, u32 failed)
{
    /* Only the re-displayed capture gets a bottom strip. A green left
       block is a successful sampled read/copy; red is a sticky failure.
       The ten light/dark blocks to the right encode the capture count. */
    for (u32 y = 184; y < 192; ++y) {
        for (u32 x = 0; x < 256; ++x) {
            u16 p = rgb(1, 1, 1);
            if (x < 40)
                p = failed ? rgb(31, 0, 0) : rgb(0, 31, 0);
            else if (x >= 48 && x < 248 && ((x - 48u) % 20u) < 16u)
                p = (serial & (1u << ((x - 48u) / 20u))) ?
                    rgb(31, 31, 31) : rgb(6, 6, 6);
            B_BG[y * 256u + x] = p;
        }
    }
}

void arm9_main(void)
{
    u32 serial = 0;
    u32 failed = 0;

    R16(0x04000304) = 0x8203; /* LCD + both 2D engines, A on upper LCD */
    R32(0x04000000) = 0x80;
    R32(0x04001000) = 0x80;
    CAPCNT = 0;
    DMA3CNT = 0;
    R8(0x04000240) = 0x81; /* Bank A -> main BG */
    R8(0x04000241) = 0x80; /* Bank B -> LCDC (capture destination) */
    R8(0x04000242) = 0x84; /* Bank C -> sub BG */
    R8(0x04000243) = 0;
    R8(0x04000244) = 0;
    R8(0x04000245) = 0;
    R8(0x04000246) = 0;
    R8(0x04000248) = 0;
    R8(0x04000249) = 0;

    for (u32 y = 0; y < 192; ++y) {
        for (u32 x = 0; x < 256; ++x) {
            const u32 i = y * 256u + x;
            A_BG[i] = pattern(x, y, 0);
            CAPTURE_VRAM[i] = rgb(31, 0, 31); /* initial poison, not source */
            B_BG[i] = rgb(0, 0, 8);
        }
    }
    ds_vblank();
    bitmap_setup(0x04000000);
    bitmap_setup(0x04001000);

    /* 448 capture/read/re-display cycles (about 30 seconds in the
       headless guest; a DMA/readback step can cross a VBlank). Arm during
       VBlank, capture next visible frame, check at following VBlank. A spare
       visible frame leaves the result stable between captures. No input. */
    for (u32 frame = 0; frame < 1344; ++frame) {
        ds_vblank();
        if ((frame % 120u) == 0u) {
            R16(0x04000304) = (u16)(0x0203u |
                                    (((frame / 120u) & 1u) ? 0u : 0x8000u));
        }
        if ((frame % 3u) == 0u) {
            ++serial;
            barcode(serial);
            /* 31=enable, 20:21=3 (256x192), 16:17=1 (bank B);
               source A=engine A BG/3D/OBJ composition, mode=A only. */
            CAPCNT = CAP_ENABLE | 0x00310000u;
        } else if ((frame % 3u) == 1u) {
            if ((CAPCNT & CAP_ENABLE) ||
                check_samples(CAPTURE_VRAM, serial) != 0)
                failed = 1;
            if ((DMA3CNT & CAP_ENABLE) == 0u) {
                R32(0x040000d4) = 0x06820000; /* captured B LCDC */
                R32(0x040000d8) = 0x06200000; /* sub BG bank C */
                DMA3CNT = CAP_ENABLE | (1u << 26) | (PIXELS / 2u);
                /* Immediate DMA normally stalls ARM9 until done. Never
                   hang the diagnostic if a candidate leaves it enabled. */
                for (u32 tries = 0; tries < 1024; ++tries)
                    if (!(DMA3CNT & CAP_ENABLE)) break;
                if ((DMA3CNT & CAP_ENABLE) ||
                    check_samples(B_BG, serial) != 0)
                    failed = 1;
            } else {
                failed = 1;
            }
            result_strip(serial, failed);
        }
    }
    /* Last capture (serial 448) already read and displayed, final physical
       routing fixed. Stop writes/captures, keep both framebuffers visible. */
    CAPCNT = 0;
    for (;;) ds_vblank();
}
