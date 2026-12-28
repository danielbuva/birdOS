// SPDX-License-Identifier: GPL-3.0-or-later
// The supplied kart.cpp scene, split at SWAP so geometry and raster can be
// measured independently. All texture data, geometry and colours are synthetic.
#pragma once
#include "core/nds.h"
#include <cstring>

namespace scene {
using namespace ds;
struct Random {
  u32& x;
  u32 operator()(u32 n) {
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    return (x >> 3) % n;
  }
};
} // namespace scene

inline void texture(ds::NDS& nds, ds::u32& x) {
  using namespace ds;
  scene::Random rnd{x};
  auto word = [&] { const u32 lo = rnd(65536); return lo | (rnd(65536) << 16); };
  auto w32 = [&](u32 a, u32 v) { nds.bus.dma_write32(Cpu::ARM9, a, v); };
  auto w8 = [&](u32 a, u32 v) { nds.bus.write8(Cpu::ARM9, a, static_cast<u8>(v)); };
  nds.bus.dma_write16(Cpu::ARM9, 0x04000304, 0x820F);
  for (u32 b = 0; b < 5; ++b) w8(0x04000240 + b, 0x80);
  for (u32 a = 0; a < 0x80000; a += 4) w32(0x06800000 + a, word());
  for (u32 a = 0; a < 0x10000; a += 4) w32(0x06880000 + a, word());
  for (u32 b = 0; b < 4; ++b) w8(0x04000240 + b, 0x83 | (b << 3));
  w8(0x04000244, 0x83);
}

inline void shapes(ds::NDS& nds, ds::u32& x, const char* kind, int only = -1) {
  using namespace ds;
  scene::Random rnd{x};
  auto w32 = [&](u32 a, u32 v) { nds.bus.dma_write32(Cpu::ARM9, a, v); };
  auto w16 = [&](u32 a, u32 v) { nds.bus.dma_write16(Cpu::ARM9, a, static_cast<u16>(v)); };
  auto cmd = [&](u32 c, u32 v) { w32(0x04000400 + c * 4, v); };
  struct Part { u32 n; double w, h; };
  static const Part parts[7] = {{10, 198, 25}, {10, 92, 21}, {14, 47, 15}, {20, 23, 10},
                                {40, 12, 6}, {90, 6, 4}, {520, 2.2, 3}};
  static const Part town[7] = {{4, 250, 180}, {}, {16, 62, 44}, {}, {900, 9, 6.5},
                               {300, 16, 8}, {120, 3, 3}};
  const bool flat = !std::strcmp(kind, "flat");
  const bool black = flat || !std::strcmp(kind, "short") || !std::strcmp(kind, "town");
  // Calibrated by counting lines after clipping and dots before depth.
  // Concentrate the small quads in the middle to model hidden lines.
  static const Part street[7] = {{}, {}, {12, 38, 14}, {}, {900, 6.25, 6.3},
                                 {300, 10.3, 8}, {120, 2.5, 3.2}};
  static const Part track[7] = {{8, 191, 25}, {8, 92, 21}, {10, 47, 15}, {14, 23, 10},
                                {30, 12, 6}, {65, 6, 4}, {300, 2.2, 3}};
  const bool small = !std::strcmp(kind, "short");
  const Part* use = small ? street : !std::strcmp(kind, "long") ? track : black ? town : parts;
  const double spread = small ? 0.65 : 1.;
  static const u32 m[16] = {0x1000, 0, 0, 0, 0, 0x1555, 0, 0, 0, 0, 0xFFFFF000u, 0xFFFFF000u, 0, 0, 0xFFFFFF00u, 0x800};
  w16(0x04000060, 1 | 8 | (1 << 4));
  w16(0x04000340, 0);
  w32(0x04000350, 0x001F2108);
  w32(0x04000354, 0x7FFF);
  cmd(0x10, 0); cmd(0x15, 0);
  for (u32 v : m) cmd(0x16, v);
  cmd(0x10, 1); cmd(0x15, 0); cmd(0x60, 0xBFFF0000);
  for (int k = 0; k < 7; ++k) {
    if (only >= 0 && k != only) continue;
    for (u32 p = 0; p < use[k].n; ++p) {
      const bool clear = !rnd(12);
      cmd(0x29, 0xC0 | ((clear ? 16 : 31) << 16) | (rnd(64) << 24));
      const u32 t = rnd(24), size = 2 + t % 3;
      cmd(0x2A, (t * 0x5000 >> 3) | (3 << 16) | (size << 20) | (size << 23) | ((t % 4 ? 3 : 4) << 26));
      cmd(0x2B, (t * 0x200 >> 4) & 0xFFF);
      cmd(0x40, 1); cmd(0x20, 0x7FFF);
      const double w = use[k].w * (0.7 + rnd(600) / 1000.);
      const double h = use[k].h * (0.7 + rnd(600) / 1000.);
      const double x0 = (0.5 + (rnd(256) / 256. - 0.5) * spread) * (256 - w);
      const double y0 = (0.5 + (rnd(192) / 192. - 0.5) * spread) * (192 - h);
      const bool hidden = k > 0 && rnd(10) < 4;
      const double d = black ? (k == 0 ? 6. : k == 2 ? 0.9 : 2 + (1300 - p) / 1000.)
                             : hidden ? 4.0 : k ? 0.8 + rnd(1000) / 1200. : 2 + rnd(1000) / 1000.;
      const double sk = w * (rnd(100) - 50.) / 200;
      const double xs[4] = {x0, x0 + w, x0 + w + sk, x0 + sk};
      const double ys[4] = {y0, y0 + (h > 4 ? 1 : 0), y0 + h, y0 + h};
      const double depth[4] = {d * (flat ? 1. : 1.3), d * (flat ? 1. : 1.2), d, d};
      static const u32 st[4][2] = {{0, 0}, {1, 0}, {1, 1}, {0, 1}};
      for (int v = 0; v < 4; ++v) {
        const u32 tex = 16 * (w > 64 ? 128 : 32);
        cmd(0x20, 0x4210 + rnd(0x3000)); cmd(0x22, (st[v][0] * tex) | ((st[v][1] * tex) << 16));
        const double W = depth[v];
        const s32 vx = static_cast<s32>((xs[v] / 128 - 1) * W * 4096);
        const s32 vy = static_cast<s32>((1 - ys[v] / 96) * W / 1.3333 * 4096);
        const s32 vz = static_cast<s32>((0.5 - W) * 4096);
        cmd(0x23, (vx & 0xFFFF) | (static_cast<u32>(vy & 0xFFFF) << 16)); cmd(0x23, vz & 0xFFFF);
      }
      cmd(0x41, 0);
    }
  }
  cmd(0x50, 0);
}
