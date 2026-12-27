// SPDX-License-Identifier: GPL-2.0-or-later
// Compare the original and prehashed lookups on identical tables.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "Common/Data/Collections/Hashmaps.h"
#include "probe.h"

#ifdef BIRD_INLINE
#define XXH_INLINE_ALL
#include "ext/xxhash.h"
#endif

// No logging or UI in this standalone driver. Fail on any table assertion.
bool HandleAssert(bool, const char *, const char *, int, const char *, const char *, ...) {
    std::abort();
}

struct Key {
    uint32_t lo, hi;
};
static_assert(sizeof(Key) == 8);
static constexpr size_t N = 1u << 16;
static Key keys[N];
static uint32_t shortHash[N], observed[N];
static uint64_t fullHash[N];

static void init() {
    keys[0] = {0, 0};
    keys[1] = {~0u, ~0u};
    uint32_t a = 0xf14321ed;
    for (size_t i = 2; i < N; ++i) {
        uint64_t x;
        if (i < 130) {
            x = uint64_t(1) << ((i - 2) & 63);
            if (i >= 66)
                x = ~x;
        } else {
            a = 1664525u * a + 1013904223u;
            x = uint64_t(a) << 32;
            a = 1664525u * a + 1013904223u;
            x |= a;
        }
        std::memcpy(keys + i, &x, sizeof(x));
    }
}

int main(int argc, char **argv) {
    init();
    birdMark(2, 1);
    for (size_t i = 0; i < N; ++i)
#ifdef BIRD_INLINE
        shortHash[i] = uint32_t(XXH3_64bits(&keys[i], sizeof(Key)));
#else
        shortHash[i] = HashKey(keys[i]);
#endif
    birdMark(2, 0);
    for (size_t i = 0; i < N; ++i) {
        fullHash[i] = XXH3_64bits(&keys[i], sizeof(Key));
        if (shortHash[i] != uint32_t(fullHash[i]))
            return 1;
    }
    DenseHashMap<Key, uint32_t> cache(1 << 16);
    for (size_t i = 1; i < N; i += 2)
        if (!cache.Insert(keys[i], uint32_t(i)))
            return 1;
    for (size_t i = 1; i < N; i += 4)
        if (!cache.Remove(keys[i]))
            return 1;
    birdMark(2, 2);
    for (size_t i = 0; i < N; ++i) {
        uint32_t result = ~0u;
#ifdef BIRD_INLINE
        bool hit = cache.GetHashed(keys[i], &result, uint32_t(XXH3_64bits(&keys[i], sizeof(Key))));
#else
        bool hit = cache.Get(keys[i], &result);
#endif
        observed[i] = hit ? result : ~0u;
    }
    birdMark(2, 0);
    for (size_t i = 0; i < N; ++i)
        if (observed[i] != (i % 4 == 3 ? uint32_t(i) : ~0u))
            return 1;
    if (argc == 2 && !std::strcmp(argv[1], "fault"))
        fullHash[10] ^= uint64_t(1) << 40;
    return std::fwrite(shortHash, sizeof(shortHash[0]), N, stdout) != N ||
        std::fwrite(fullHash, sizeof(fullHash[0]), N, stdout) != N ||
        std::fwrite(observed, sizeof(observed[0]), N, stdout) != N;
}
