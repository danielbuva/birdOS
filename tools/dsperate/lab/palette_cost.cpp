// SPDX-License-Identifier: GPL-3.0-or-later
// Hold the command stream constant while changing how much of each
// palette snapshot crosses an unmapped 16 KiB range.
#include "mixed.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <unordered_map>

using namespace ds;
namespace {
void mark() {
#if defined(__aarch64__)
  __asm__ volatile("hint #42" ::: "memory");
#endif
}

bool prepare(NDS& nds, const char* type) {
  if (!std::strcmp(type, "partial")) return true;
  auto set_bank = [&](u32 b, u8 v) { nds.bus.write8(Cpu::ARM9, 0x04000240 + b, v); };
  // For the overlap control, distribute F's bits across F and G.
  // The OR read of the two banks must return exactly the same words
  // as the single-bank control through the last byte used.
  const bool together = !std::strcmp(type, "overlap");
  set_bank(5, 0x80);
  set_bank(6, 0x80);
  for (u32 i = 0; i < 0x4000; i += 4) {
    const u32 word = (i + 1) * 0x13071193u;
    nds.bus.dma_write32(Cpu::ARM9, 0x06890000 + i, together ? word & 0x55555555u : word);
    nds.bus.dma_write32(Cpu::ARM9, 0x06894000 + i,
                        together ? word & 0xaaaaaaaau : (i + 0x4001) * 0x13071193u);
  }
  set_bank(5, 0x93);
  set_bank(6, together ? 0x93 : 0x9b);
  if (!std::strcmp(type, "extra")) return true;
  if (!together && std::strcmp(type, "covered")) return false;
  // Slot 1 holds format 5 descriptors as well as other texture data.
  // In both controls, restrict the offset to the first 16 KiB. Even
  // 0xfff0 + 0x3ffc + 8 fits in 80 KiB. Preserve the mode bits.
  set_bank(1, 0x80);
  for (u32 a = 0x06820000; a != 0x06840000; a += 4)
    nds.bus.dma_write32(Cpu::ARM9, a, nds.bus.dma_read32(Cpu::ARM9, a) & 0xcfffcfffu);
  set_bank(1, 0x8b);
  return true;
}

// Only run this in the separate census. At the end of a picture
// each new (entry, version) accounts for one decoder snapshot.
struct Census {
  std::unordered_map<u32, u32> seen;
  bool check(NDS& nds, int pic, bool covered, bool together) {
    auto& cache = nds.gpu3d.renderer().texcache_;
    const auto& vm = nds.bus.vram_map();
    struct Totals { u32 single = 0, empty = 0, overlap = 0; };
    Totals tex, pal;
    u32 count = 0;
    for (auto& kv : cache.entries_) {
      auto& e = kv.second;
      if (seen[e.id] == e.version) continue;
      seen[e.id] = e.version;
      ++count;
      size_t total = 0;
      for (u32 j = 0; j < e.nsrc; ++j) {
        const auto& src = e.src[j];
        const auto& v = src.palette ? vm.texpal : vm.texture;
        auto& bytes = src.palette ? pal : tex;
        for (u32 i = 0; i < src.len; ) {
          const u32 a = (src.addr + i) & v.addr_mask();
          const u32 part = a / gpu::VramView::BLOCK;
          const u32 n = std::min(src.len - i, gpu::VramView::BLOCK - a % gpu::VramView::BLOCK);
          if (v.ptr[part]) bytes.single += n;
          else if (v.mask[part]) bytes.overlap += n;
          else bytes.empty += n;
          i += n;
          total += n;
        }
      }
      if (total != e.copy.size()) return false;
    }
    if (count != cache.decodes_this_frame() || tex.empty || tex.overlap || (!together && pal.overlap) ||
        (covered && pal.empty)) return false;
    std::fprintf(stderr, "picture %d snapshots %u texture %u palette %u empty %u overlap %u\n",
                 pic, count, tex.single, pal.single, pal.empty, pal.overlap);
    return true;
  }
};
} // namespace

int main(int argc, char** argv) {
  const bool census = argc == 5 && !std::strcmp(argv[4], "--census");
  if (argc != 4 && !census) return 2;
  const int count = std::atoi(argv[1]);
  const bool wide = !std::strcmp(argv[2], "long");
  if (count < 1 || count > 24 || (!wide && std::strcmp(argv[2], "short"))) return 2;
  auto machine = std::make_unique<NDS>();
  u32 seed = 1187201;
  texture(*machine, seed);
  if (!prepare(*machine, argv[3])) return 2;
  const bool together = !std::strcmp(argv[3], "overlap");
  const bool covered = together || !std::strcmp(argv[3], "covered");
  auto& gx = machine->gpu3d;
  Census stats;
  for (int i = 1; i <= count; ++i) {
    scene::varied(*machine, seed, i, wide);
    gx.vblank();
    if (i == count) mark();
    gx.render_frame();
    gx.sync_raster();
    if (i == count) mark();
    if (census && !stats.check(*machine, i, covered, together)) return 1;
    const auto frame = gx.frame_ref(false);
    u64 hash = 0xcbf29ce484222325ULL;
    for (u32 y = 0; y < SCREEN_H; ++y) {
      const u32* row = gx.line(frame, y);
      if (!row) return 1;
      for (u32 x = 0; x < SCREEN_W; ++x) hash = (hash ^ row[x]) * 1099511628211ULL;
    }
    std::printf("%s %d polygons %u %016llx\n", argv[2], i, gx.render_polygon_count(),
                static_cast<unsigned long long>(hash));
    ++machine->frame_count;
  }
}
