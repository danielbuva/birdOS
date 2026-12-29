// SPDX-License-Identifier: GPL-2.0-or-later
// Compare projection followed by a copy with projection to final storage.
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>
#include "Common/Math/CrossSIMD.h"
#include "GPU/GPUState.h"
#include "GPU/GPUDefinitions.h"
#include "GPU/GPUStateSIMDUtil.h"
#include "probe.h"

GEState gstate;
#include "project.inc"

using Vertex = TransformedVertex;
static_assert(sizeof(Vertex) == 40);

static uint32_t next() {
    static uint32_t state = 0x341268ad;
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    return state;
}

static uint32_t field(bool special) {
    // Include zero, signed zero, infinities, subnormals and distinct NaNs.
    static const uint32_t bits[] = {
        0, 0x80000000, 0x7fc01100, 0x7fc02200, 0x7f800100, 0xff800600, 0x7f800000, 0xff800000,
        0x7f7fff00, 0x00800000, 1, 0x00000100, 0x807fff00, 0x3f800000, 0xbf800000, 0x08888800,
    };
    if (special)
        return bits[next() % 16];
    uint32_t value = next() & 0x807fffffu;
    return value | ((98 + next() % 59) << 23);
}

struct Guard {
    size_t page = sysconf(_SC_PAGESIZE);
    size_t length;
    uint8_t *start;
    Vertex *data;

    Guard(int count, bool end, size_t offset) {
        size_t size = count * sizeof(Vertex);
        length = (size + offset + page - 1) / page * page;
        auto *area = (uint8_t *)mmap(nullptr, length + 2 * page, PROT_NONE, MAP_ANONYMOUS | MAP_PRIVATE, -1, 0);
        if (area == MAP_FAILED)
            std::abort();
        start = area + page;
        protect(true);
        data = (Vertex *)(start + (end ? length - size - offset : offset));
    }
    void protect(bool writing) {
        if (mprotect(start, length, writing ? PROT_READ | PROT_WRITE : PROT_READ))
            std::abort();
    }
    ~Guard() {
        if (munmap(start - page, length + 2 * page))
            std::abort();
    }
};

int main(int argc, char **) {
    size_t trials = 0, vertices = 0, failures = 0;
    for (int n : {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15, 16, 17, 32, 33, 42, 64, 144, 999, 1638, 4096, 65535, 65536}) {
        const size_t bytes = n * sizeof(Vertex);
        for (bool end : {false, true}) {
            for (int offset = 0; offset < 16; offset += 4) {
                Guard src(n, end, offset), tmp(n, end, offset), old(n, end, offset), out(n, end, offset);
                for (int mode = 0; mode < 3; ++mode) {
                    for (int r = 0; r < (n < 256 ? 12 : 1); ++r) {
                        src.protect(true);
                        for (int i = 0; i < n; ++i) {
                            uint32_t words[10];
                            for (int k = 0; k < 10; ++k)
                                words[k] = k < 4 ? field(mode > 0) : next();
                            std::memcpy(src.data + i, words, sizeof(Vertex));
                        }
                        src.protect(false);
                        std::memcpy(tmp.data, src.data, bytes);
                        std::memset(old.start, 0xd7, old.length);
                        std::memset(out.start, 0xd7, out.length);
                        gstate.viewportxscale = field(mode == 2) >> 8;
                        gstate.viewportyscale = field(mode == 2) >> 8;
                        gstate.viewportzscale = field(mode == 2) >> 8;
                        gstate.viewportxcenter = field(mode == 2) >> 8;
                        gstate.viewportycenter = field(mode == 2) >> 8;
                        gstate.viewportzcenter = field(mode == 2) >> 8;

                        // Count ordinary values at the two page edges.
                        bool count = !mode && !offset;
                        if (count)
                            birdMark(2, n < 16 ? 1 : n < 100 ? 2 : 3);
                        {
                            BirdScope<BirdProject> measure;
                            ProjectVertices(gstate, tmp.data, n);
                            std::memcpy(old.data, tmp.data, bytes);
                        }
                        {
                            BirdScope<BirdVertex> measure;
                            ProjectToOutput(src.data, out.data, n);
                        }
                        if (count)
                            birdMark(2, 0);
                        if (argc > 1 && n == 144 && !mode && !r && !end && !offset)
                            ((uint8_t *)out.data)[bytes - 1] ^= 1;
                        // Check unused space on both sides too.
                        if (std::memcmp(old.start, out.start, out.length)) {
                            std::fprintf(stderr, "different bytes for %d vertices, mode %d\n", n, mode);
                            ++failures;
                        }
                        ++trials;
                        vertices += n;
                    }
                }
            }
        }
    }
    std::printf("%zu trials, %zu vertices, %zu bytes, failures %zu\n",
                trials, vertices, vertices * sizeof(Vertex), failures);
    return failures != 0;
}
