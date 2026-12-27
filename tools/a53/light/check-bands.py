#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Print a standalone check of the PC Engine sprite search bounds.

python3 -B check-bands.py NEW/src-beetle_pce_fast | gcc -O2 -x c - -o check-bands
./check-bands
"""
from pathlib import Path
import sys


def between(text, start, end):
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


def main(source):
    base = source / "mednafen/pce_fast"
    header, code = ((base / ("vdc." + ext)).read_text() for ext in ("h", "c"))
    print("""
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
typedef uint8_t uint8;
typedef uint16_t uint16;
typedef int16_t int16;
typedef int32_t int32;
typedef uint32_t uint32;
typedef uint64_t uint64;
#define INLINE inline
""")
    print(between(header, "typedef struct\n{\n   int16 y;", "extern vdc_t *vdc;"))
    print(between(code, "#define SPRF_PRIORITY", "static INLINE void DoSATDMA"))
    print("""
static int verify(vdc_t *vdc, uint32 y) {
    vdc->RCRCount = y;
""")
    print(between(code, "int first = 0, limit = vdc->SAT_Cache_Valid;", "for(i = first;"))
    print(r"""
    if (first < 0 || limit > vdc->SAT_Cache_Valid)
        return 0;
    // Check the whole old search. No visible half of a sprite may be skipped.
    for (int i = 0; i < vdc->SAT_Cache_Valid; ++i) {
        const SAT_Cache_t *s = &vdc->SAT_Cache[i];
        if (y - s->y < s->height && (i < first || i >= limit))
            return 0;
    }
    return 1;
}

int main(void) {
    static vdc_t v;
    for (unsigned table = 0; table < 8192; ++table) {
        for (unsigned i = 0; i < 64; ++i) {
            // Every height, width and top position, together and scattered.
            v.SAT[4 * i] = (table + i * ((table & 1) ? 0 : 37)) & 1023;
            v.SAT[4 * i + 3] = ((table >> 10) & 3) << 12 | (table >> 12) << 8;
        }
        RebuildSATCache(&v);
        for (unsigned i = 0; i < 64; ++i) {
            unsigned y = i * 16;
            if (!verify(&v, y) || !verify(&v, y + 15))
                return 1;
        }
        if (!verify(&v, 1024) || !verify(&v, UINT32_MAX))
            return 1;
    }
    memset(v.SAT, 0, sizeof v.SAT);
    v.SAT[0] = 64;
    v.SAT[3] = 0x100;
    RebuildSATCache(&v);
    if (!verify(&v, 0))
        return 1;
    v.sat_end[0] = 1; // Drop the right half.
    if (verify(&v, 0))
        return 2;
    puts("ok - 8192 sprite tables and a missing half detected");
}
""")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Pass the prepared PC Engine source directory")
    main(Path(sys.argv[1]))
