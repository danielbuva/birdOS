// SPDX-License-Identifier: GPL-2.0-or-later
// Use the xxhash object from each PPSSPP build. Exercise all data
// alignments, short inputs, long inputs and partial stripe boundaries.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "ext/xxhash.h"
#include "probe.h"

alignas(64) static uint8_t data[(1 << 20) + 16];

static void write_values(const uint64_t *v, size_t count) {
    if (std::fwrite(v, sizeof *v, count, stdout) != count)
        std::exit(1);
}

static void check(XXH3_state_t *state, const uint8_t *p, size_t n, bool fault) {
    constexpr uint64_t seed = 0x1297fffd075b0b14ULL;
    const auto a = XXH3_128bits(p, n);
    const auto b = XXH3_128bits_withSeed(p, n, seed);
    const uint64_t h = XXH3_64bits(p, n);
    const uint64_t s = XXH3_64bits_withSeed(p, n, seed);
    const size_t first = n / 3;
    if (XXH3_64bits_reset(state) || XXH3_64bits_update(state, p, first) ||
            XXH3_64bits_update(state, p + first, n - first) || XXH3_64bits_digest(state) != h ||
            XXH3_128bits_reset_withSeed(state, seed) || XXH3_128bits_update(state, p, first) ||
            XXH3_128bits_update(state, p + first, n - first) || !XXH128_isEqual(XXH3_128bits_digest(state), b))
        std::exit(2);
    uint64_t values[] = {h, s, a.low64, a.high64, b.low64, b.high64};
    if (fault)
        values[0] ^= 1;
    write_values(values, 6);
}

int main(int argc, char **argv) {
    uint32_t seed = 0x13a59ef2;
    for (uint8_t &x : data) {
        seed = seed * 1664525u + 1013904223u;
        x = seed >> 24;
    }
    if (argc == 2 && !std::strcmp(argv[1], "counts")) {
        const size_t lengths[] = {8, 32, 128, 240, 241, 256, 512, 1024, 1025, 2048, 4096, 16384, 65536};
        int i = 0;
        for (size_t n : lengths) {
            uint64_t results[512];
            birdMark(2, ++i);
            for (size_t k = 0; k < 512; ++k)
                results[k] = XXH3_64bits(data + k, n);
            birdMark(2, 0);
            write_values(results, 512);
        }
        return 0;
    }
    auto *state = XXH3_createState();
    if (!state)
        return 1;
    for (size_t offset = 0; offset < 16; ++offset) {
        for (size_t n = 0; n <= 4097; ++n)
            check(state, data + offset, n, argc == 2 && offset == 0 && n == 1024);
        for (size_t n = 8192; n <= (1u << 20); n *= 2) {
            check(state, data + offset, n - 1, false);
            check(state, data + offset, n, false);
        }
    }
    return XXH3_freeState(state) == XXH_ERROR;
}
