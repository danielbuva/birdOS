// SPDX-License-Identifier: GPL-2.0-or-later
// Link to the same release objects as the emulator. Test the public API.
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include "GPU/Common/TextureCacheCommon.h"
#include "probe.h"

static u32 seed = 0x13278590;

static u32 next() {
    seed = seed * 1664525 + 1013904223;
    return seed;
}

static TexCacheEntry *makeEntry(u32 addr, u16 width, u8 heightLog2, GETextureFormat format) {
    auto *e = new TexCacheEntry{};
    e->addr = addr;
    e->bufw = width;
    e->dim = (heightLog2 << 8) | 6;
    e->format = format;
    return e;
}

static void check(bool ok) {
    if (!ok) {
        std::fprintf(stderr, "Range check failed\n");
        std::exit(1);
    }
}

// Keep an independent list in insertion order. Filter it linearly and sort
// only the overlapping small ranges. Large ranges follow in insertion order.
static void exercise(bool inject) {
    TexCacheMap map;
    std::vector<TexCacheEntry *> list;
    u32 queries = 0, matches = 0;
    auto query = [&](u32 search, u32 start, u32 end) {
        std::vector<TexCacheEntry *> small, big, actual;
        for (auto *e : list) {
            const u32 size = e->SizeInRAM() / 2;
            if (e->addr >= search && start < e->addr + size && end > e->addr)
                (size > 65536 ? big : small).push_back(e);
        }
        std::stable_sort(small.begin(), small.end(), [](auto *a, auto *b) { return a->addr < b->addr; });
        small.insert(small.end(), big.begin(), big.end());
        map.ForEachOverlapping(search, start, end, [&](auto *e) { actual.push_back(e); });
        if (inject && actual.size() > 1) {
            std::swap(actual[0], actual[1]);
            inject = false;
        }
        check(small == actual && map.size() == list.size());
        ++queries;
        matches += actual.size();
    };
    // Page edges, ties, the threshold on both sides and the bottom of RAM.
    for (u32 addr : {0U, 65535U, 65536U, 65537U, 0x08fffff0U}) {
        for (u16 width : {255, 256, 257, 256}) {
            auto *e = makeEntry(addr, width, 7, GE_TFMT_8888);
            list.push_back(e);
            map.Insert(list.size(), e);
        }
        query(0, addr, addr + 1);
        query(addr, addr + 65535, addr + 65536);
        query(0, addr + 65536, addr + 65537);
        query(0, 0, addr);
    }
    map.Clear();
    list.clear();
    constexpr u32 base = 0x08000000;
    // Long upload bursts with ties and partial batches, then changes before
    // the first invalidation. Check exactly which entry comes first at a tie.
    for (u32 n : {1, 2, 127, 128, 129, 257, 1025}) {
        for (u32 i = 0; i <= n; ++i) {
            const u32 addr = base + (i == 0 ? 0x200000 : ((i * 37) % 16) * 4096);
            auto *e = makeEntry(addr, 64, 6, GE_TFMT_CLUT8);
            map.Insert(i, e);
            list.push_back(e);
        }
        if (n % 2 != 0) {
            map.SetBufw(list.front(), 128);
            std::rotate(list.begin(), list.begin() + 1, list.end());
        }
        query(0, 0, 0x10000000);
        for (u32 slot = 0; slot < 16; ++slot) {
            const u32 start = base + slot * 4096;
            query(0, start, start + 1);
            query(start, start + 2048, start + 4096);
        }
        map.Insert(n + 1, makeEntry(0, 32, 5, GE_TFMT_CLUT4));
        map.Clear();
        list.clear();
        query(0, 0, 0x10000000);
    }
    for (u32 k = 1; k <= 4096; ++k) {
        const u32 address = base + ((next() >> 9) % 1024) * 4096;
        const u16 width = 16 + (next() >> 23);
        auto *e = makeEntry(address, width, 4 + (next() >> 29),
                            (k & 1) ? GE_TFMT_CLUT8 : GE_TFMT_8888);
        e->fullhash = k;
        map.Insert(k, e);
        list.push_back(e);
        if (k > 32 && k % 4 != 0) {
            size_t pos = (next() >> 9) % list.size();
            auto *old = list[pos];
            list.erase(list.begin() + pos);
            auto it = map.Map().find(old->fullhash);
            check(it != map.Map().end() && it->second.get() == old);
            switch (k % 4) {
            case 1:
                map.SetBufw(old, old->bufw == 512 ? 8 : 512);
                list.push_back(old);
                break;
            case 2:
                check(map.Release(it) == old);
                old->addr = e->addr;
                map.Insert(old->fullhash, old);
                list.push_back(old);
                break;
            case 3:
                map.Erase(it);
                break;
            }
        }
        const u32 start = base + ((next() >> 8) & 0x3fffff);
        const u32 search = start - (next() >> 12);
        query(search, start, start + (next() >> 15));
        if (k % 64 == 0)
            query(0, 0, 0x10000000);
    }
    map.Clear();
    list.clear();
    query(0, 0, 0x10000000);
    std::printf("%u queries, %u ordered matches\n", queries, matches);
}

// A separate pass counts insert, lookup and erase costs, without the oracle.
static void measure() {
    constexpr u32 base = 0x08000000;
    for (u32 run = 0; run < 3; ++run) {
        TexCacheMap map;
        u32 hits = 0;
        // Scattered palette variants, dense sequential uploads, sparse uploads.
        const u32 stride = run == 2 ? 65536 : 4096;
        const u32 count = run == 2 ? 512 : 4096;
        const u32 distinct = run == 0 ? 128 : count;
        birdMark(2, 1 + run * 3);
        for (u32 i = 0; i < count; ++i) {
            const u32 slot = run == 0 ? ((next() >> 12) % distinct) : i;
            map.Insert(i, makeEntry(base + slot * stride, 64, 6, GE_TFMT_CLUT8));
        }
        birdMark(2, 2 + run * 3);
        for (u32 i = 0; i < 8192; ++i) {
            const u32 start = base + (next() >> 8) % (distinct * stride);
            map.ForEachOverlapping(start - 0x100000, start, start + 4096,
                                   [&](auto *e) { hits += e->bufw; });
        }
        birdMark(2, 3 + run * 3);
        while (map.size())
            map.Erase(map.Map().begin());
        birdMark(2, 0);
        std::printf("case %u checksum %u\n", run, hits);
    }
}

int main(int argc, char **argv) {
    if (argc == 1)
        exercise(false);
    else if (argc == 2 && !std::strcmp(argv[1], "counts"))
        measure();
    else if (argc == 2 && !std::strcmp(argv[1], "fault"))
        exercise(true);
    else
        return 2;
    return 0;
}
