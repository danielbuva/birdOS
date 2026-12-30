#!/usr/bin/env python3
"""Performance display choice reader, on a temporary invented catalogue."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
CC = shutil.which("clang") or shutil.which("gcc")
if sys.platform != "linux" or not CC:
    print("SKIP: stats choice fixture requires Linux and a compiler")
    sys.exit(77)

PROGRAM = r"""
#include <assert.h>
#include <stdio.h>
#include "bird-stats-choice.h"

int main(void)
{
    char title[600];
    assert(bird_stats_title("/example/roms/GB/Original One.gb", title, sizeof title));
    assert(!strcmp(title, "GB/Original One.gb"));
    assert(bird_stats_title("/example/roms/GBA/Original One.gba", title, sizeof title));
    assert(!strcmp(title, "GBA/Original One.gba"));

    assert(bird_stats_level("/example/roms/GB/Original One.gb") == BIRD_STATS_LARGE);
    assert(bird_stats_level("/example/roms/GB/Original Two.gb") == BIRD_STATS_MEDIUM);
    assert(bird_stats_level("/example/roms/GBA/Original One.gba") == BIRD_STATS_OFF);
    assert(bird_stats_level("/example/roms/GBA/Original Two.gba") == BIRD_STATS_SMALL);
    assert(bird_stats_level("/example/roms/PCE/Original One.pce") == BIRD_STATS_SMALL);
    puts("Display choices: five ordinary title, folder and global selections match");
    return 0;
}
"""

with tempfile.TemporaryDirectory(prefix="bird-stats-choice-") as tmp:
    tmp = Path(tmp)
    probe = tmp / "probe.c"
    exe = tmp / "probe"
    choices = tmp / "perf-look"
    probe.write_text(PROGRAM)
    subprocess.run([CC, "-std=c11", "-D_GNU_SOURCE", "-O2", "-Wall", "-Wextra", "-Werror",
                    '-DBIRD_STATS_CHOICES="perf-look"', "-I", ROOT / "tools/system",
                    probe, "-o", exe], check=True)
    rows = ("large GB/Original One.gb", "medium GB", "off GBA/Original One.gba", "small *")
    # Both ordering directions exercise the independent scope precedence.
    for order in (rows, tuple(reversed(rows))):
        original = ("\n".join(order) + "\n").encode()
        choices.write_bytes(original)
        subprocess.run([exe], cwd=tmp, check=True, timeout=10)
        assert choices.read_bytes() == original
