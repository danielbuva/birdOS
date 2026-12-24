#!/usr/bin/env python3
"""A Game Boy game with a clock when the handheld's own clock went back.

    python3 tools/cloud/check-gambatte-clock.py TREE

TREE is gambatte's source with our patches. Upstream counts the seconds since the clock's start without
a sign. If that start lies ahead, the first look at the clock takes hours and the game stands still.
"""

import argparse, subprocess, sys, tempfile
from pathlib import Path

PROGRAM = r"""
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <unistd.h>
static std::time_t wall = 1800000000;
namespace std { static time_t walltime(time_t *) { return wall; } }
#define time(x) walltime(x)
#include "mem/rtc.cpp"

static unsigned faults;
static gambatte::Rtc *rtc;

static unsigned look(unsigned which)
{
   rtc->set(true, 8 + which);
   return *rtc->getActive();
}

static void latch() { rtc->latch(0); rtc->latch(1); }

static void set(unsigned which, unsigned value) { rtc->set(true, 8 + which); rtc->write(value); }

static void want(const char *what, unsigned days, unsigned hours, unsigned minutes, unsigned seconds, unsigned high = 0)
{
   latch();
   const unsigned is[] = {look(0), look(1), look(2), look(3), look(4)};
   const bool right = is[0] == seconds && is[1] == minutes && is[2] == hours && is[3] == days && is[4] == high;
   std::printf("%s  %s: day %u, %02u:%02u:%02u, %02x\n", right ? "ok   " : "WRONG", what, is[3], is[2], is[1], is[0], is[4]);
   faults += !right;
}

int main()
{
   const std::time_t start = 1800000000, day = 86400;
   alarm(10);                                            /* a freeze ends the check */
   { gambatte::Rtc clock; rtc = &clock;
     clock.setBaseTime(start); wall = start + 3 * day + 3723;
     want("three days on", 3, 1, 2, 3);
     wall = start + 600 * day;
     want("more days than fit", 600 - 511, 0, 0, 0, 0x80); }
   { gambatte::Rtc clock; rtc = &clock;
     clock.setBaseTime(start); wall = start - 3600;
     want("the handheld an hour back", 0, 0, 0, 0);
     set(4, look(4));                                    /* what Pokemon Gold does at each start */
     wall = start + 7200;
     want("the handheld right again", 0, 2, 0, 0); }
   { gambatte::Rtc clock; rtc = &clock;
     clock.setBaseTime(start); wall = start - 1000 * day;
     want("the handheld years back", 0, 0, 0, 0);
     set(4, 0x40); set(0, 30); set(1, 20); set(2, 10); set(3, 5); set(4, 0);
     want("then set by the game", 5, 10, 20, 30);
     wall += 60;
     want("a minute later", 5, 10, 21, 30); }
   { gambatte::Rtc clock; rtc = &clock;
     clock.setBaseTime(~(uint64_t)0);
     want("a damaged file", 0, 0, 0, 0); }
   { gambatte::Rtc clock; rtc = &clock;
     clock.setBaseTime(start); wall = start + 5 * day;
     set(4, 0x40); wall = start + 2 * day;
     want("stopped, then the handheld went back", 5, 0, 0, 0, 0x40);
     set(4, 0); wall += 60;
     want("going on", 5, 0, 1, 0); }
   return faults != 0;
}
"""


def main():
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument("tree", type=Path)
    source = options.parse_args().tree.resolve() / "libgambatte/src"
    with tempfile.TemporaryDirectory() as folder:
        program = Path(folder, "clock")
        Path(folder, "clock.cpp").write_text(PROGRAM)
        subprocess.run(["c++", "-O1", "-fsanitize=undefined", "-I", source, "-I", source / "../include",
                        program.with_suffix(".cpp"), "-o", program], check=True)
        result = subprocess.run([program]).returncode
    if result < 0:
        print("WRONG  the game stands still")
    return result != 0


if __name__ == "__main__":
    sys.exit(main())
