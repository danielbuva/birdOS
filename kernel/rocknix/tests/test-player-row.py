#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the small player's scan lines with the unscaled source at each pixel centre."""
import os
from pathlib import Path
import subprocess
import tempfile

PLAYER = Path(__file__).resolve().parents[3] / "apps/player"
SOURCE = r"""
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
enum { SCREEN_MOST = 1024 };
#include "play-row.h"

static unsigned cases;
static void check(unsigned w, unsigned span, unsigned left, unsigned count) {
    static struct play_row r;
    uint32_t *line = malloc((w + 3) * sizeof *line);
    uint32_t *out = malloc((count + 1) * sizeof *out);
    assert(line && out && count <= SCREEN_MOST && left + count <= span);
    for (unsigned i = 0; i < w + 3; i++)
        line[i] = 0x57a16ce9u * (i + 723);
    out[0] = 0xabcdef01;
    play_row_plan(&r, w, span, left, count);
    play_row_copy(&r, out + 1, line, count);
    assert(out[0] == 0xabcdef01);
    for (unsigned x = 0; x < count; x++) {
        unsigned i = (unsigned)((left + x + .5) * w / span);
        assert(i < w && out[x + 1] == line[i]);
    }
    free(out);
    free(line);
    cases++;
}
int main(void) {
    static const unsigned widths[] = {1,2,3,7,8,16,31,128,160,240,256,320,352,512,640,720,1024,4096};
    for (unsigned k = 0; k < sizeof widths / sizeof *widths; k++) {
        unsigned w = widths[k];
        for (unsigned v = 1; v <= SCREEN_MOST; v++)
            check(w, v, 0, v);
        for (unsigned n = 1; n <= 6; n++)
            for (unsigned cut = 0; cut < 35 && cut < w * n; cut++) {
                unsigned remain = w * n - cut;
                for (unsigned cap = 625; cap <= 720; cap++)
                    check(w, w * n, cut, remain < cap ? remain : cap);
            }
        for (unsigned cut = 0; cut < 300; cut++) {
            check(w, 1301, cut, 640);
            check(w, 1293, cut, 720);
            check(w, 720, cut, 0);
        }
    }
    printf("ok - %u native, zoomed and clipped rows", cases);
#if defined(__aarch64__) && !defined(__AARCH64EB__)
    puts(" (NEON and scalar)");
#else
    puts(" (scalar)");
#endif
    return 0;
}
"""

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        program = Path(directory) / "check-row"
        subprocess.run([os.environ.get("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                        "-I", PLAYER, "-x", "c", "-", "-o", program], input=SOURCE, text=True, check=True)
        subprocess.run([program], check=True)
