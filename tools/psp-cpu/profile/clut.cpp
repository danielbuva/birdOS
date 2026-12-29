// SPDX-License-Identifier: GPL-2.0-or-later
// Exercise the release's AArch64 complete-block path only. The generated
// include comes from LoadClut in the corresponding PPSSPP source tree.
#include <arm_neon.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>
#include <unistd.h>
#include "probe.h"

#define PPSSPP_ARCH(x) 1
__attribute__((noinline, noclone))
static void transfer(uint32_t *dest, const uint32_t *source, uint32_t bytes) {
#include "transfer.inc"
}

// Place the end exactly at an unreadable page for each length, including
// zero. An extra load or store beyond the end must fail the test.
static uint32_t *guarded_end() {
    const long page = sysconf(_SC_PAGESIZE);
    if (page < 4096)
        std::exit(2);
    auto *p = static_cast<char *>(mmap(nullptr, 2 * page, PROT_READ | PROT_WRITE,
                                        MAP_PRIVATE | MAP_ANONYMOUS, -1, 0));
    if (p == MAP_FAILED || mprotect(p + page, page, PROT_NONE))
        std::exit(2);
    return reinterpret_cast<uint32_t *>(p + page);
}

int main(int argc, char **argv) {
    auto *s = guarded_end();
    auto *d = guarded_end();
    uint32_t state = 0xfeed45ce;
    for (int i = -1024; i < 0; ++i) {
        state = state * 1664525 + 1013904223;
        s[i] = state;
    }
    if (argc == 2 && !std::strcmp(argv[1], "counts")) {
        int picture = 0;
        for (unsigned size : {32, 64, 96, 128, 160, 256, 480, 512, 992, 1024, 1056, 2016, 2048}) {
            birdMark(2, ++picture);
            for (int k = 0; k < 1024; ++k)
                transfer(d - 512, s - 512 - (k & 15), size);
            birdMark(2, 0);
            if (std::memcmp(d - 512, s - 527, size))
                return 2;
        }
        return 0;
    }
    int cases = 0;
    for (int n = 0; n <= 512; n += 8) {
        for (int a = 0; a < 16; ++a) {
            uint32_t expected[1024];
            std::fill_n(d - 1024, 1024, 0xabcde123u);
            std::memcpy(expected, d - 1024, sizeof expected);
            std::memcpy(expected + 1024 - n, s - n - a, n * 4);
            transfer(d - n, s - n - a, n * 4);
            if (argc == 2 && n == 256 && a == 0)
                d[-1] ^= 1;
            if (std::memcmp(expected, d - 1024, sizeof expected)) {
                std::fprintf(stderr, "mismatch at %d bytes, offset %d\n", n * 4, a * 4);
                return 1;
            }
            ++cases;
        }
    }
    std::printf("%d guarded copies matched\n", cases);
}
