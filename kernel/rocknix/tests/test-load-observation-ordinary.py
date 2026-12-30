#!/usr/bin/env python3
"""Exercise the existing loading observer with original numerical observations."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: load observation fixture requires Linux and a compiler")
    sys.exit(77)

PROGRAM = r"""
#include <assert.h>
#include <stdio.h>
#include "bird-loads.h"

static void quiet(struct bird_loads *l)
{
    for (int i = 1; i <= BIRD_LOADS_CALM; ++i) {
        bird_loads_told(l, true);
        assert(bird_loads_calm(l) == (i == BIRD_LOADS_CALM));
    }
}

int main(void)
{
    struct bird_loads l = {0};
    for (int i = 0; i < BIRD_LOADS_CALM * 2; ++i)
        assert(!bird_loads_calm(&l));
    quiet(&l);
    for (int i = 1; i <= BIRD_LOADS_WAIT; ++i) {
        bird_loads_told(&l, false);
        assert(bird_loads_calm(&l) == (i < BIRD_LOADS_WAIT));
    }

    /* Only visible bytes contribute; compare exact row padding variations. */
    const uint8_t first[2][12] = {{1,2,3,4,5,6,7,8,9,0,0,0},
                                  {9,8,7,6,5,4,3,2,1,0,0,0}};
    uint8_t same[2][12];
    memcpy(same, first, sizeof same);
    same[0][10] = 42;
    same[1][11] = 76;
    assert(bird_loads_sum(first, 10, 2, 12) == bird_loads_sum(same, 10, 2, 12));
    bird_loads_told(&l, true);
    bird_loads_picture(&l, first, true, 10, 2, 12);
    assert(l.seen && !bird_loads_calm(&l));
    quiet(&l);
    bird_loads_picture(&l, same, true, 10, 2, 12);
    assert(!l.seen && bird_loads_calm(&l));
    same[1][9] = 2;
    bird_loads_picture(&l, same, true, 10, 2, 12);
    assert(l.seen && !bird_loads_calm(&l));
    quiet(&l);

    /* Numerical sample ranges, not a recording or musical phrase. */
    const int16_t steady[] = {10, 11, 12, 14};
    const int16_t varied[] = {10, 11, 12, 15};
    bird_loads_sound(&l, steady, 2);
    assert(!l.heard && bird_loads_calm(&l));
    bird_loads_sound(&l, varied, 2);
    assert(l.heard && !bird_loads_calm(&l));
    quiet(&l);

    /* Ordinary press, hold and release each respect the hands interval. */
    bird_loads_button(&l, 4, 1);
    assert(!bird_loads_calm(&l) && l.calm == -BIRD_LOADS_HANDS);
    for (int i = 1; i <= BIRD_LOADS_HANDS + BIRD_LOADS_CALM; ++i) {
        bird_loads_told(&l, true);
        bird_loads_button(&l, 4, 1);
        assert(bird_loads_calm(&l) == (i == BIRD_LOADS_HANDS + BIRD_LOADS_CALM));
    }
    bird_loads_button(&l, 4, 0);
    assert(!bird_loads_calm(&l) && l.calm == -BIRD_LOADS_HANDS);
    for (int i = 1; i <= BIRD_LOADS_HANDS + BIRD_LOADS_CALM; ++i) {
        bird_loads_told(&l, true);
        bird_loads_button(&l, 4, 0);
        assert(bird_loads_calm(&l) == (i == BIRD_LOADS_HANDS + BIRD_LOADS_CALM));
    }
    puts("Loading observer: quiet interval, ordinary wait, visible row bytes, numerical sample range and press/hold/release intervals match");
    return 0;
}
"""

with tempfile.TemporaryDirectory(prefix="bird-load-observation-") as tmp:
    probe = Path(tmp) / "probe.c"
    exe = Path(tmp) / "probe"
    probe.write_text(PROGRAM)
    subprocess.run([CC, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", ROOT / "tools/system", probe, "-o", exe], check=True)
    subprocess.run([exe], check=True, timeout=10)
