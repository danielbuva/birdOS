// SPDX-License-Identifier: GPL-2.0-or-later
// A press sets the 2D backdrop and the colour of two 3D quads together.
// The two screens provide separate timing witnesses for the same sample.
#include "ds.h"

static void command(unsigned reg, u32 value) {
    R32(0x04000400u + 4 * reg) = value;
}

static void vertex(s32 x, s32 y) {
    command(0x23, (u16)x | ((u32)(u16)y << 16));
    command(0x23, 0);
}

void arm9_main(void) {
    R16(0x04000304u) = 0x820f;
    R32(0x04000000u) = 0x10108;
    R32(0x04001000u) = 0x10000;
    R16(0x04000008u) = 0;
    R16(0x04000060u) = 0x38;
    R32(0x04000350u) = 0;
    R32(0x04000354u) = 0x7fff;
    command(0x10, 0); command(0x15, 0);
    command(0x10, 1); command(0x15, 0);
    command(0x60, 0xbfff0000);
    for (;;) {
        ds_vblank();
        u16 colour = (R16(0x04000130u) & 1) ? 0x001f : 0x03e0;
        R16(0x05000400u) = colour;
        for (int n = 0; n < 2; ++n) {
            int x = n ? 128 : -3840;
            command(0x29, 0x001f00c0u | ((u32)(n + 1) << 24));
            command(0x40, 1);
            command(0x20, colour);
            vertex(x, 3584); vertex(x + 3584, 3584);
            vertex(x + 3584, -3584); vertex(x, -3584);
            command(0x41, 0);
        }
        command(0x50, 0);
    }
}
