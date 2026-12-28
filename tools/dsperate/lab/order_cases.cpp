// SPDX-License-Identifier: GPL-3.0-or-later
// Compare the exact pointer sequence with a stable split and comparison
// sort. In particular, a manual translucent group stays in input order.
#include "core/nds.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <random>
#include <vector>

using namespace ds;

int main() {
  auto nds = std::make_unique<NDS>();
  auto& gx = nds->gpu3d;
  gx.set_ahead(false);
  std::mt19937 rnd(90223);
  std::vector<const gpu::Polygon*> expected;
  const bool fault = std::getenv("DS_LAB_ORDER_FAULT") != nullptr;
  u32 lists = 0, total = 0;
  for (u32 n : {0u, 1u, 63u, 64u, 65u, 127u, 128u, 129u, 255u, 256u, 257u, 1024u, 2047u, 2048u}) {
    for (u32 trial = 0; trial < 64; ++trial) {
      const u32 bank = trial % gpu::Gpu3D::BANKS;
      auto* ram = &gx.pram_[bank * gpu::Gpu3D::PRAM_BANK];
      for (u32 i = 0; i < n; ++i) {
        auto& p = ram[i];
        switch (trial % 4) {
          case 0: p.translucent = false; break;
          case 1: p.translucent = true; break;
          case 2: p.translucent = i & 1; break;
          default: p.translucent = rnd() & 1; break;
        }
        u32 key = rnd() & 0xffff;
        if (trial < 4) key = 0x1212;               // all tied within each group
        else if (trial < 16) key &= 0x0101;        // four buckets
        else if (trial < 24) key |= 0x00ff;        // one low byte
        else if (trial < 32) key &= 0x00ff;        // one high byte per group
        p.sort_key = key | (u32(p.translucent) << 16);
      }
      if (n && trial >= 56) {
        // A restored key can disagree with its flag or exceed 17 bits.
        ram[rnd() % n].sort_key ^= trial & 4 ? 0x10000 : 0x80000000;
      }
      for (bool manual : {false, true}) {
        expected.clear();
        for (u32 i = 0; i < n; ++i) expected.push_back(&ram[i]);
        auto middle = std::stable_partition(expected.begin(), expected.end(),
            [](const auto* p) { return !p->translucent; });
        const auto opaque = static_cast<u32>(middle - expected.begin());
        std::stable_sort(expected.begin(), manual ? middle : expected.end(),
            [](const auto* a, const auto* b) { return a->sort_key < b->sort_key; });
        gx.sort_list(bank, n, opaque, manual);
        if (gx.render_count_[bank] != n) return 1;
        auto& actual = gx.render_polys_[bank];
        if (fault && trial == 0 && n == 64) std::swap(actual[0], actual[1]);
        for (u32 i = 0; i < n; ++i) {
          if (expected[i] == actual[i]) continue;
          std::fprintf(stderr, "different order at %u of %u, trial %u, manual %d\n",
                       i, n, trial, int(manual));
          return 2;
        }
        ++lists;
        total += n;
      }
    }
  }
  std::printf("order matched on %u lists, %u polygon pointers\n", lists, total);
  return fault ? 3 : 0;
}
