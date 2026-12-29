// SPDX-License-Identifier: GPL-2.0-or-later
// Compile both the actual copy and a second version that records prefetch
// addresses. A prefetch into a guard page need not fault on AArch64.
#include <arm_neon.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sys/mman.h>
#include <unistd.h>
#include <vector>

using u8 = uint8_t;
using u32 = uint32_t;
#define PPSSPP_ARCH(feature) 1
#include <transfer.inc>

namespace observed {
static const u8 *next, *end;
static void hint(const u8 *p, int readWrite, int locality) {
    if (p != next || p >= end || readWrite || locality != 3)
        std::abort();
    next += 64;
}
#define __builtin_prefetch hint
#include <transfer.inc>
#undef __builtin_prefetch
}

struct Guard {
    size_t page = sysconf(_SC_PAGESIZE);
    size_t span;
    u8 *p;
    explicit Guard(size_t n) : span((n + page - 1) / page * page) {
        auto map = mmap(nullptr, span + 2 * page, PROT_NONE, MAP_ANONYMOUS | MAP_PRIVATE, -1, 0);
        if (map == MAP_FAILED)
            std::abort();
        p = static_cast<u8 *>(map) + page;
        if (mprotect(p, span, PROT_READ | PROT_WRITE))
            std::abort();
    }
    ~Guard() {
        munmap(p - page, span + 2 * page);
    }
};

static unsigned copies, fallback, hints;

static void check(u32 n, u32 dst, u32 src, bool wanted, bool fault = false) {
    Guard source(n + (src & 63)), dest(n + (dst & 63));
    // Use the bottom and top boundaries in opposite directions.
    size_t s = src & 63, d = dst & 63;
    if (src > dst && !(n & 63) && !d)
        d = dest.span - n;
    if (src < dst && !(n & 63) && !s)
        s = source.span - n;
    u32 x = 0x356b1d29;
    for (size_t i = 0; i < source.span; ++i) {
        x = x * 1664525 + 1013904223;
        source.p[i] = x >> 24;
    }
    if (mprotect(source.p, source.span, PROT_READ))
        std::abort();
    std::vector<u8> ref(dest.span, 0x5a);
    std::memcpy(ref.data() + d, source.p + s, n);
    for (int trace = 0; trace < 2; ++trace) {
        std::memset(dest.p, 0x5a, dest.span);
        observed::next = source.p + s;
        observed::end = observed::next + n;
        bool copied = trace ? observed::TryLinearTransfer(dest.p + d, source.p + s, dst, src, n) :
                              TryLinearTransfer(dest.p + d, source.p + s, dst, src, n);
        if (copied != wanted) {
            std::fprintf(stderr, "unexpected path for %u bytes %08x to %08x\n", n, src, dst);
            std::exit(2);
        }
        if (trace) {
            auto issued = observed::next - (source.p + s);
            if (issued != (wanted ? n : 0))
                std::abort();
            hints += issued / 64;
        }
        if (!copied)
            std::memcpy(dest.p + d, source.p + s, n);
        if (fault)
            dest.p[d + n - 1] ^= 1;
        if (std::memcmp(ref.data(), dest.p, dest.span)) {
            std::fprintf(stderr, "mismatch at %u bytes\n", n);
            std::exit(1);
        }
    }
    ++(wanted ? copies : fallback);
}

int main(int argc, char **) {
    // The GE caller has already excluded overlapping ranges. Offsets
    // into separate allocations model the low bits of both addresses.
    constexpr u32 a = 0x08800000, b = 0x09c00000, v = 0x04000000;
    if (argc > 1)
        check(107008, a, b, true, true);
    for (u32 size : {4096, 4352, 8192, 107008, 154112, 148480, 106496}) {
        for (u32 x = 0; x < 64; x += 16)
            for (u32 y = 0; y < 64; y += 16)
                check(size, a + x, b + y, true);
        check(size, b, a, true);
        check(size, v, a, true);
        check(size, a, v, true);
        check(size, a, v + 0x200000 - size, true);
        check(size, v + 0x200000 - size + 16, b, false);
        check(size, v + 0x200000, v, false);
        check(size, a, v + 0x600000, false);
        check(size, b, a | 0x40000000, false);
        check(size, a, 0x0c000010 - size, false);
        check(size, 0xfffffff0, b, false);
    }
    for (u32 n : {1, 128, 512, 3840, 4095, 4097, 4160, 4224, 4351})
        check(n, a, b, false);
    for (u32 i = 1; i < 16; ++i) {
        check(4096, b + i, a, false);
        check(4096, a, b + i, false);
    }
    check(0x100000, v + 0x100000, v, true);
    check(0x200000, v, a, true);
    check(0x400000, b, a, true);
    std::printf("%u copies, %u fallbacks, %u in-range hints matched\n", copies, fallback, hints);
}
