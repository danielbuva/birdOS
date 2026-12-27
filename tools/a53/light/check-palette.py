#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Print an AArch64 check for every possible Game Boy tile row.

python3 -B check-palette.py NEW/src-gambatte | g++ -O2 -x c++ - -o check-palette
./check-palette
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    sys.exit("Pass the prepared Gambatte source directory")
code = (Path(sys.argv[1]) / "libgambatte/src/video/ppu.cpp").read_text()
start = code.index("static inline void drawEight(")
print("""
#include <arm_neon.h>
#include <cstdio>
#include <cstring>
#define VIDEO_RGB565 1
using video_pixel_t = uint16_t;
""")
print(code[start:code.index("static void doFullTilesUnrolledDmg(", start)])
print(r"""
int main() {
    for (unsigned word = 0; word < 65536; ++word) {
        uint16_t colors[4], output[15] = {}, expected[15] = {};
        for (unsigned i = 0; i < 4; ++i)
            colors[i] = word ^ (i * 21845);
        unsigned offset = word & 7;
        for (unsigned i = 0; i < 8; ++i)
            expected[offset + i] = colors[(word >> (2 * i)) & 3];
        drawEight(output + offset, colors, word);
        if (std::memcmp(output, expected, sizeof output)) {
            std::fprintf(stderr, "palette mismatch at %04x\n", word);
            return 1;
        }
        output[offset + 7] ^= 1;
        if (!std::memcmp(output, expected, sizeof output))
            return 2;
    }
    std::puts("ok - all 65536 Game Boy tile rows and a changed color detected");
}
""")
