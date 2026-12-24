#!/usr/bin/env python3
"""PPSSPP's sound buffer against made-up games: does it run dry, and how much sound does it hold?

    check-psp-sound.py PPSSPP          a source tree with tools/system/ppsspp.patch
    check-psp-sound.py PPSSPP --table  only show the numbers, for a tree without it too

Compiles the tree's own StereoResampler.cpp. A model of the emulation thread fills it: each picture takes
its time, now and then one takes much longer, and the thread catches up as DoFrameTiming lets it. The
panel's sound period is 128 frames, as on the handheld. This is a model of the buffer, not of the A53."""
import re, subprocess, sys, tempfile
from pathlib import Path

STUB = """#pragma once
#include <algorithm>
#include <atomic>
#include <climits>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
typedef int16_t s16; typedef uint16_t u16; typedef int32_t s32; typedef uint32_t u32; typedef int64_t s64; typedef uint64_t u64;
#define PPSSPP_ARCH(x) 0
#define INFO_LOG(...)
enum { SYSPROP_DISPLAY_REFRESH_RATE, SYSPROP_AUDIO_FRAMES_PER_BUFFER };
enum class LagSyncMode { OFF, PACING, BURSTING };
struct Config { bool bExtraAudioBuffering = false; };
struct CoreParameter { bool fastForward = false; };
inline Config g_Config;
inline CoreParameter &PSP_CoreParameter() { static CoreParameter p; return p; }
inline float System_GetPropertyFloat(int) { return 60.0f; }
inline int System_GetPropertyInt(int) { return 128; }
inline LagSyncMode __DisplayGetLagSyncMode() { return LagSyncMode::OFF; }
inline double __DisplayGetLagSyncBehindPeak() { return 0.0; }
inline double time_now_d() { return 0.0; }
inline s16 clamp_s16(s32 v) { return (s16)std::clamp(v, -32768, 32767); }
"""

MODEL = """#include "stub.h"
#include "Core/HW/StereoResampler.h"
#include <random>
#include <vector>

struct Game { const char *name; int vblanks; double work, jitter, hitch, every; } games[] = {
    {"60 a second, light", 1, 6, .10, 0, 0},
    {"60 a second, nearly full", 1, 15, .12, 0, 0},
    {"30 a second, light", 2, 12, .10, 0, 0},
    {"30 a second, nearly full", 2, 28, .08, 0, 0},
    {"60, a picture of 25 ms every 2 s", 1, 8, .10, 25, 2},
    {"60, a picture of 45 ms every 2 s", 1, 12, .10, 45, 2},
    {"60, a picture of 45 ms every 8 s", 1, 12, .10, 45, 8},
    {"30, a picture of 45 ms every 3 s", 2, 20, .10, 45, 3},
};

int main() {
    const int period = 128, runs = 6;
    const double minutes = 2, vblank = 1 / 59.9400599;
    s32 block[128];
    std::fill(block, block + 128, 1000);
    for (const Game &game : games) {
        double gaps = 0, lost = 0, held = 0;
        for (int run = 1; run <= runs; run++) {
            StereoResampler buffer;
            std::mt19937 random(run);
            std::normal_distribution<double> normal(0, 1);
            std::uniform_real_distribution<double> about(0.7, 1.3);
            std::vector<s16> out(period * 2);
            const double step = period / (44100 * (1 + (run % 2 ? 60e-6 : -60e-6)));
            const double picture = game.vblanks * vblank;
            double now = 0, next = 0, emulated = 0, sound = 0, output = 0.005;
            double hitch = game.every ? game.every * about(random) : 1e9, level = 0;
            long reads = 0;
            auto play = [&](double until) {
                for (; output <= until; output += step) {
                    const int before = buffer.BufferedSamples();
                    const int got = buffer.Mix(out.data(), period, true, 44100);
                    if (output < 3)
                        continue;
                    level += before, reads++;
                    if (got < period)
                        gaps++, lost += (period - got) / 44.1;
                }
            };
            while (now < minutes * 60 + 3) {
                double work = std::max(1.0, game.work * (1 + game.jitter * normal(random))) / 1000;
                if (now > hitch) {
                    work += game.hitch * about(random) / 1000;
                    hitch = now + game.every * about(random);
                }
                for (; sound < emulated + picture; sound += 64 / 44100.0) {
                    play(now + (sound - emulated) / picture * work);
                    buffer.PushSamples(block, 64, 1.0f);
                }
                now += work;
                emulated += picture;
                next = std::max(next + picture, now - 5.5 * picture);
                now = std::max(now, next);
                play(now);
            }
            held += level / reads / 44.1;
        }
        printf("%s\\t%.1f\\t%.1f\\t%.1f\\n", game.name, gaps / runs / minutes, lost / runs / minutes, held / runs);
    }
}
"""


def main():
    tree = Path(sys.argv[1])
    source = tree / "Core/HW/StereoResampler.cpp"
    header = tree / "Core/HW/StereoResampler.h"
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "stub.h").write_text(STUB)
        for name in re.findall(r'#include "(.*?)"', source.read_text() + header.read_text()):
            path = tmp / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('#pragma once\n#include "stub.h"\n')
        for real in source, header:
            (tmp / "Core/HW" / real.name).write_text(real.read_text())
        (tmp / "model.cpp").write_text(MODEL)
        subprocess.run(["c++", "-std=c++20", "-O2", "-I", tmp, "-o", tmp / "model", tmp / "model.cpp",
                        tmp / "Core/HW/StereoResampler.cpp"], check=True)
        text = subprocess.run([tmp / "model"], check=True, capture_output=True, text=True).stdout
    print(f"{'Game':36}{'gaps/min':>9}{'ms lost/min':>13}{'ms held':>9}")
    failed = False
    for name, *values in (line.split("\t") for line in text.splitlines()):
        gaps, lost, held = map(float, values)
        steady = " ms every" not in name
        bad = gaps > 0 or held > 26 if steady else gaps > 8
        failed |= bad
        print(f"{name:36}{gaps:9.1f}{lost:13.1f}{held:9.1f}" + ("  too much" if bad and "--table" not in sys.argv else ""))
    if "--table" not in sys.argv:
        sys.exit(failed)


main()
