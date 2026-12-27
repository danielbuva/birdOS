#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare Mega Drive plane selection with the core's own tables on AArch64."""
from pathlib import Path
import subprocess
import sys


def program(source):
    text = (source / "core/vdp_render.c").read_text()

    def through_function(begin, end):
        start = text.index(begin)
        return text[start:text.index("\n}", text.index(end, start)) + 2] + "\n"

    tables = through_function("static uint32 make_lut_bg(", "static uint32 make_lut_bg_ste(")
    merge = through_function("typedef uint8_t pixels8", "INLINE void merge(")
    if "table == lut[2]" not in merge:
        raise ValueError("Use a prepared source tree with the new plane code")
    return """
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#define INLINE __attribute__((noinline))
typedef uint8_t uint8;
typedef uint32_t uint32;
static uint8 lut[6][65536];
""" + tables + merge + r"""
int main(int argc, char **argv)
{
    for (int pair = 0; pair < 65536; ++pair) {
        lut[0][pair] = make_lut_bg(pair >> 8, pair & 255);
        lut[2][pair] = make_lut_bg_ste(pair >> 8, pair & 255);
        lut[4][pair] = (pair >> 5) ^ pair;
    }
    for (int t = 0; t <= 4; t += 2) {
        // The first width puts every pair through the vector path.
        // Then try every tail, with unaligned reads and writes in place.
        for (int width = 0; width <= 400; ++width) {
            int n = width ? width : 65536;
            int left = width & 15, right = (width + 3) & 15;
            uint8 *aa = malloc(n + left), *bb = malloc(n + right), *expected = malloc(n);
            if (!aa || !bb || !expected)
                return 2;
            uint8 *a = aa + left, *b = bb + right;
            memset(aa, 0xa5, left);
            memset(bb, 0x5a, right);
            for (int i = 0; i < n; ++i) {
                // Odd multiplier permutes all 65,536 inputs.
                unsigned pair = (i * 40503u + width * 31u) & 65535u;
                a[i] = pair;
                b[i] = pair >> 8;
                expected[i] = lut[t][pair];
            }
            merge(a, b, b, lut[t], n);
            if (argc == 2 && !strcmp(argv[1], "fault") && t == 2 && n == 17)
                b[15] ^= 1;
            for (int i = 0; i < right; ++i)
                if (bb[i] != 0x5a)
                    return 4;
            int different = memcmp(b, expected, n);
            free(aa);
            free(bb);
            free(expected);
            if (different) {
                fprintf(stderr, "plane mismatch at table %d width %d\n", t, n);
                return 3;
            }
        }
    }
    puts("ok - all 65536 pairs for both planes, the sprite fallback and widths 1 to 400");
}
"""


def main(source, out):
    out.mkdir()
    exe = (out / "check").resolve()
    subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", "-O3", "-mcpu=cortex-a53",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                    "-x", "c", "-", "-o", exe], input=program(source), text=True, check=True)
    subprocess.run([exe], check=True)
    fault = subprocess.run([exe, "fault"], stderr=subprocess.PIPE, text=True)
    if fault.returncode != 3 or fault.stderr.strip() != "plane mismatch at table 2 width 17":
        raise RuntimeError(f"Unexpected fault result {fault}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: check-planes.py NEW/src-genesis_plus_gx NEW_TEST_DIRECTORY")
    main(*map(Path, sys.argv[1:]))
