#!/usr/bin/env python3
"""PPSSPP's speed limiter against made-up games: does a game that could keep up reach full speed?

    check-psp-limiter.py PPSSPP          a source tree with tools/system/ppsspp.patch
    check-psp-limiter.py PPSSPP --table  only show the numbers, for a tree without it too

Compiles the tree's own DoFrameTiming with a clock that only moves when the game works or the limiter waits.
Some games flip twice for one picture, the second time without a vblank in between (God of War). It knows
nothing of the graphics chip, the sound or the short sleeps inside a picture."""
import re, subprocess, sys, tempfile
from pathlib import Path

MODEL = """#include <algorithm>
#include <cstdio>
#include <cstring>
#define PROFILE_THIS_SCOPE(x)
struct Config { int iFrameSkip = 0; bool bLogFrameDrops = false; } g_Config;
static double now = 1, waited, lastFrameTime, nextFrameTime, curFrameTime, lagSyncWindowIdle;
static bool wasPaused, lagSyncScheduled;
static int numSkippedFrames;
static const float timePerVblank = 1.001f / 60;
static bool UseAutoFrameSkip() { return g_Config.iFrameSkip != 0; }
static double time_now_d() { return now; }
static void DoFrameDropLogging(float) {}
static void WaitUntil(double, double until, const char *) { if (until > now) waited += until - now, now = until; }
static struct { void DeferWaitUntil(double until, double *time) { WaitUntil(now, until, ""); *time = now; } } g_frameTiming;
FUNCTION
/* work in ms for each picture, another amount for every tenth */
struct Game { const char *name; int vblanks; bool twice; double work, tenth; } games[] = {
    {"30 a second, two flips, 24 ms", 2, true, 24, 24},
    {"30, two flips, every tenth 45 ms", 2, true, 24, 45},
    {"30, two flips, too slow at 40 ms", 2, true, 40, 40},
    {"30 a second, 24 ms", 2, false, 24, 24},
    {"60 a second, 12 ms", 1, false, 12, 12},
    {"60, every tenth 30 ms", 1, false, 12, 30},
    {"60, too slow at 20 ms", 1, false, 20, 20},
};

int main() {
    for (int skipping = 0; skipping < 2; skipping++)
        for (const Game &game : games) {
            const int pictures = 3000;
            g_Config.iFrameSkip = skipping;
            now = 1, waited = lastFrameTime = nextFrameTime = 0;
            bool skip = false, ignored;
            int skipped = 0;
            for (int i = 0; i < pictures; i++) {
                const double work = (i % 10 ? game.work : game.tenth) * (skip ? .35 : 1) / 1000;
                skipped += skip;
                now += game.twice ? .003 : work;
                DoFrameTiming(true, &skip, game.vblanks * timePerVblank, true);
                if (game.twice) {
                    now += std::max(work - .003, .001);
                    DoFrameTiming(true, &ignored, 0, true);
                }
                if (skip && ++numSkippedFrames > 3)
                    skip = false;
                if (!skip)
                    numSkippedFrames = 0;
            }
            printf("%s\\t%d\\t%.1f\\t%.1f\\n", game.name, skipping, pictures * game.vblanks * timePerVblank / (now - 1) * 100,
                   skipped * 100. / pictures);
        }
}
"""


def main():
    source = (Path(sys.argv[1]) / "Core/HLE/sceDisplay.cpp").read_text()
    function = re.search(r"^static void DoFrameTiming\(.*?^}\n", source, re.S | re.M).group()
    with tempfile.TemporaryDirectory() as tmp:
        model = Path(tmp, "model.cpp")
        model.write_text(MODEL.replace("FUNCTION", function))
        subprocess.run(["c++", "-std=c++17", "-O2", "-o", Path(tmp, "model"), model], check=True)
        text = subprocess.run([Path(tmp, "model")], check=True, capture_output=True, text=True).stdout
    table = "--table" in sys.argv
    failed = False
    print(f"{'Game':36}{'skipping':>9}{'speed %':>9}{'skipped %':>11}")
    for name, skipping, speed, skipped in (line.split("\t") for line in text.splitlines()):
        # Every game that is not called too slow fits into its time, so it needs no skipping either.
        bad = "too slow" not in name and (float(speed) < 99 or float(skipped) > 0)
        failed |= bad
        print(f"{name:36}{'yes' if skipping == '1' else 'no':>9}{speed:>9}{skipped:>11}" + ("  wrong" if bad and not table else ""))
    if not table:
        sys.exit(failed)


main()
