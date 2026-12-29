// SPDX-License-Identifier: GPL-2.0-or-later
// Invoke the six instantiations from the real AArch64 DepthRaster object.
// Store every buffer, including its padding and the integer triangle stats.
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include "GPU/Common/DepthRaster.h"
#include "probe.h"

template<ZCompareMode mode, bool half>
void DepthRaster4Triangles(int *, uint16_t *, int, DepthScissor, const int *, const int *, const float *);

static uint32_t state = 0x95371;
static int range(int lo, int hi) {
    state = state * 1664525 + 1013904223;
    return lo + (int)((state >> 6) % (hi - lo + 1));
}

template<ZCompareMode mode, bool half>
static void test(int kind, std::FILE *file) {
    constexpr int stride = 512;
    std::array<uint16_t, stride * 274> initial, depth;
    for (auto &d : initial)
        d = range(0, 65535);
    for (int trial = 0; trial < 32; ++trial) {
        depth = initial;
        int stats[3]{};
        const DepthScissor clip{(u16)range(0, 32), (u16)range(0, 32),
                                (u16)range(430, 479), (u16)range(210, 271)};
        alignas(16) int x[12], y[12];
        alignas(16) float z[12];
        for (int t = 0; t < 4; ++t) {
            int a = range(-10, 470), b = range(-10, 270);
            switch (kind) {
            case 0: // Small and sometimes degenerate.
                x[t] = a; y[t] = b;
                x[t+4] = a + range(0, 21); y[t+4] = b;
                x[t+8] = a; y[t+8] = b + range(0, 21);
                break;
            case 1: // Start on the left edge, cover much of each row.
                x[t] = x[t+8] = -5; x[t+4] = range(424, 760);
                y[t] = y[t+4] = 0; y[t+8] = range(210, 370);
                break;
            case 2: // Long empty prefixes on diagonal strips.
                x[t] = range(-64, 0); y[t] = 0;
                x[t+4] = x[t] + range(1, 64); y[t+4] = 0;
                x[t+8] = range(380, 590); y[t+8] = range(218, 289);
                break;
            case 3: // Random clipping, winding, slopes and offscreen triangles.
                for (int i = t; i < 12; i += 4) {
                    x[i] = range(-300, 750);
                    y[i] = range(-180, 440);
                }
                break;
            case 4: // Around a group boundary with all possible x alignments.
                x[t] = x[t+4] = 60 + t;
                y[t+4] = range(0, 34);
                y[t] = y[t+4] + range(1, 23);
                x[t+8] = x[t] + 16 * (1 + trial % 6) + range(-5, 5);
                y[t+8] = range(200, 296);
                break;
            default: // Signed 16-bit coordinates, including differences beyond 16 bits.
                x[t] = range(-64, 32); y[t] = range(-16400, -16360);
                x[t+4] = range(192, 640); y[t+4] = range(-80, 100);
                x[t+8] = range(96, 480); y[t+8] = range(16360, 16400);
                break;
            }
            for (int i = t; i < 12; i += 4)
                z[i] = trial % 3 ? range(0, 1048560) * (1.0f / 16) : 32767.5f + i * (1.0f / 128);
        }
        birdMark(2, kind + 1);
        DepthRaster4Triangles<mode, half>(stats, depth.data(), stride, clip, x, y, z);
        birdMark(2, 0);
        if (stats[0] + stats[1] + stats[2] != 4 ||
            std::fwrite(stats, sizeof stats, 1, file) != 1 ||
            std::fwrite(depth.data(), sizeof depth, 1, file) != 1)
            std::abort();
    }
}

int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    auto *file = std::fopen(argv[1], "wbx");
    if (!file)
        return 2;
    for (int i = 0; i < 6; ++i) {
        test<ZCompareMode::Greater, false>(i, file);
        test<ZCompareMode::Less, false>(i, file);
        test<ZCompareMode::Always, false>(i, file);
        test<ZCompareMode::Greater, true>(i, file);
        test<ZCompareMode::Less, true>(i, file);
        test<ZCompareMode::Always, true>(i, file);
    }
    return std::fclose(file) ? 1 : 0;
}
