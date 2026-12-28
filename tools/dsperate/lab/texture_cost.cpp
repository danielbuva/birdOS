// SPDX-License-Identifier: GPL-3.0-or-later
// Identical triangles and quads with four palette depths. The DS's 4x4
// compressed textures exercise the decoded cache on every polygon.
#include "shapes.h"
#include "core/profile.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>

using namespace ds;
namespace {
void scene_textures(NDS& nds, u32& seed, bool wide, u32 fmt) {
  scene::Random rnd{seed};
  auto reg = [&](u32 a, u32 v) { nds.bus.dma_write32(Cpu::ARM9, a, v); };
  auto cmd = [&](u32 c, u32 v) { reg(0x04000400 + 4 * c, v); };
  nds.bus.dma_write16(Cpu::ARM9, 0x04000060, 1 | 8 | 16);
  nds.bus.dma_write16(Cpu::ARM9, 0x04000340, 0);
  reg(0x04000350, 0x001f2108);
  reg(0x04000354, 0x7fff);
  const u32 matrix[16] = {4096, 0, 0, 0, 0, 5461, 0, 0, 0, 0, 0xfffff000u, 0xfffff000u, 0, 0, 0xffffff00u, 2048};
  cmd(0x10, 0); cmd(0x15, 0);
  for (u32 m : matrix) cmd(0x16, m);
  cmd(0x10, 1); cmd(0x15, 0); cmd(0x60, 0xbfff0000);
  for (u32 k = 0; k < (wide ? 440u : 1360u); ++k) {
    const s32 w = wide ? 8 + rnd(61) : 3 + rnd(13);
    const s32 h = wide ? 3 + rnd(6) : 4 + rnd(7);
    const s32 left = 2 + rnd(252 - w), top = rnd(191 - h);
    const s32 dx = static_cast<s32>(rnd(5)) - 2;
    const s32 x[] = {left, left + w, left + w + dx, left + dx};
    const s32 y[] = {top, top + static_cast<s32>(rnd(3)), top + h, top + h - static_cast<s32>(rnd(2))};
    const u32 n = k % 5 ? 4 : 3;
    const u32 index = rnd(16), wrap = rnd(16);
    cmd(0x29, 0xc0 | ((k % 12 ? 31u : 15u) << 16) | (rnd(64) << 24));
    // Sixteen 128 x 128 maps, with the same addresses and wrap modes
    // per format. Keep compressed bases in slots zero and two.
    const u32 addr = (index / 8) * 0x40000 + (index % 8) * 0x4000;
    cmd(0x2a, (addr >> 3) | (wrap << 16) | (4 << 20) | (4 << 23) | (fmt << 26) | ((k & 1) << 29));
    cmd(0x2b, index * 32);
    cmd(0x40, n == 4 ? 1 : 0);
    const s32 z = 4608 + rnd(8192);
    const s32 s0 = static_cast<s32>(rnd(3072)) - 768, t0 = static_cast<s32>(rnd(3072)) - 768;
    const s32 du = k % 4 ? 16 * w : 2048;
    for (u32 j = 0; j < n; ++j) {
      // Rotate one map in four, keeping the same geometry and texture.
      s32 s = (j == 1 || j == 2) ? du : 0, t = j >= 2 ? 24 * h : 0;
      if (!(k % 4)) std::swap(s, t);
      cmd(0x20, rnd(32768));
      cmd(0x22, static_cast<u16>(s0 + s) | (static_cast<u32>(t0 + t) << 16));
      const s32 d = z + static_cast<s32>(rnd(2048));
      const s32 vx = (x[j] - 128) * d / 128, vy = (96 - y[j]) * d / 128;
      cmd(0x23, static_cast<u16>(vx) | (static_cast<u32>(vy) << 16));
      cmd(0x23, static_cast<u16>(2048 - d));
    }
    cmd(0x41, 0);
  }
  cmd(0x50, 0);
}
void mark() {
#ifdef __aarch64__
  asm volatile("hint #42" ::: "memory");
#endif
}
}

int main(int argc, char** argv) {
  if (argc != 4 && argc != 5) return 2;
  const int count = std::atoi(argv[1]), fmt = std::atoi(argv[3]);
  const bool wide = !std::strcmp(argv[2], "long");
  u32 seed = argc == 5 ? std::strtoul(argv[4], nullptr, 0) : 755921;
  if (count < 1 || fmt < 2 || fmt > 5 || (!wide && std::strcmp(argv[2], "short")) || !seed) return 2;
  prof::set_level(std::getenv("DS_PROFILE"));
  auto machine = std::make_unique<NDS>();
  texture(*machine, seed);
  auto& gx = machine->gpu3d;
  for (int picture = 1; picture <= count; ++picture) {
    scene_textures(*machine, seed, wide, fmt);
    gx.vblank();
    const u64 decodes = prof::count(prof::C_TEXCACHE_DECODE), hits = prof::count(prof::C_TEXCACHE_HIT);
    if (picture == count) mark();
    gx.render_frame();
    gx.sync_raster();
    if (picture == count) mark();
    const auto frame = gx.frame_ref(false);
    u64 hash = 1469598103934665603ull;
    for (u32 y = 0; y < SCREEN_H; ++y) {
      const auto* row = gx.line(frame, y);
      if (!row) return 1;
      for (u32 x = 0; x < SCREEN_W; ++x) hash = (hash ^ row[x]) * 1099511628211ull;
    }
    std::printf("%s fmt %d frame %d polygons %u %016llx\n", argv[2], fmt, picture,
                gx.render_polygon_count(), static_cast<unsigned long long>(hash));
    if (prof::heavy) {
      std::printf("cache hits %llu decodes %llu\n",
                  static_cast<unsigned long long>(prof::count(prof::C_TEXCACHE_HIT) - hits),
                  static_cast<unsigned long long>(prof::count(prof::C_TEXCACHE_DECODE) - decodes));
    }
    ++machine->frame_count;
  }
}
