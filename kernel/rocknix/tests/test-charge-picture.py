#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""The charger picture alone, on ordinary in-memory panels (no device or root)."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = os.environ.get("CC") or shutil.which("cc") or shutil.which("clang")
if not CC or not shutil.which(CC):
    print("SKIP: no C compiler")
    sys.exit(77)

SOURCE = r'''
#include "bird-charge-picture.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define PADDED (PICTURE_WIDTH + 16)
#define SENTINEL 0x12345678U
static uint32_t plain[PICTURE_HEIGHT][PICTURE_WIDTH];
static uint32_t padded[PICTURE_HEIGHT][PADDED];

static void check_digit(int x, int digit)
{
    /* A point strictly inside each conventional seven-segment bar. */
    const int dx[] = {18, 32, 32, 18, 4, 4, 18};
    const int dy[] = {4, 18, 46, 60, 46, 18, 32};
    const char *lit[] = {"abcdef", "bc", "abdeg", "abcdg", "bcfg",
                         "acdfg", "acdefg", "abc", "abcdefg", "abcdfg"};
    for (int i = 0; i < 7; i++)
        assert(plain[300 + dy[i]][x + dx[i]] ==
               (strchr(lit[digit], 'a' + i) ? 0xffffffU : 0U));
}

static void check_picture(int percent)
{
    for (int y = 0; y < PICTURE_HEIGHT; y++)
        for (int x = 0; x < PADDED; x++)
            padded[y][x] = SENTINEL;
    charge_picture(&plain[0][0], PICTURE_WIDTH, percent);
    charge_picture(&padded[0][0], PADDED, percent);
    unsigned green = 0, red = 0;
    for (int y = 0; y < PICTURE_HEIGHT; y++) {
        assert(!memcmp(plain[y], padded[y], sizeof(plain[y])));
        for (int x = PICTURE_WIDTH; x < PADDED; x++)
            assert(padded[y][x] == SENTINEL);
        for (int x = 0; x < PICTURE_WIDTH; x++) {
            const uint32_t p = plain[y][x];
            assert(p == 0 || p == 0xffffffU || p == 0x40c060U || p == 0xe04040U);
            green += p == 0x40c060U;
            red += p == 0xe04040U;
        }
    }
    /* Outline and terminal, and the surrounding black panel. */
    assert(plain[140][220] == 0xffffffU && plain[200][495] == 0xffffffU);
    assert(plain[148][228] == 0 && plain[139][220] == 0 && plain[0][0] == 0);
    int shown = percent > 100 ? 100 : percent;
    unsigned filled = shown < 0 ? 0U : (unsigned)(232 * shown / 100) * 96U;
    assert(green == (shown > 20 ? filled : 0U));
    assert(red == (shown <= 20 ? filled : 0U));
    if (shown < 0) {
        for (int y = 300; y < 364; y++)
            for (int x = 0; x < PICTURE_WIDTH; x++)
                assert(plain[y][x] == 0);
        return;
    }
    char number[4];
    int digits = snprintf(number, sizeof(number), "%d", shown);
    assert(digits >= 1 && digits <= 3);
    int left = (PICTURE_WIDTH - 48 * (digits + 1)) / 2;
    for (int i = 0; i < digits; i++)
        check_digit(left + i * 48, number[i] - '0');
    int sign = left + digits * 48 + 4;
    assert(plain[305][sign + 5] == 0xffffffU);
    assert(plain[355][sign + 30] == 0xffffffU);
}

int main(void)
{
    /* All ordinary percentages plus the documented unread/clamped display. */
    for (int percent = -1; percent <= 100; percent++)
        check_picture(percent);
    check_picture(101);
    puts("ok - 103 charge pictures: exact colors, digit bars, unread/clamp and stride padding");
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="bird-charge-picture-") as name:
    source = Path(name) / "picture.c"
    program = source.with_suffix("")
    source.write_text(SOURCE)
    san = ["-fsanitize=undefined", "-fno-sanitize-recover=undefined"]
    probe = Path(name) / "probe"
    built = subprocess.run([CC, *san, "-x", "c", "-", "-o", probe],
                           input=b"int main(void) { return 0; }\n",
                           capture_output=True, timeout=60)
    if built.returncode or subprocess.run([probe], capture_output=True, timeout=30).returncode:
        print("NOTE: UBSan unavailable; running the ordinary picture checks")
        san = []
    subprocess.run([CC, "-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror", *san,
                    f"-I{ROOT / 'tools/system'}", source, "-o", program], check=True, timeout=60)
    subprocess.run([program], check=True, timeout=30)
