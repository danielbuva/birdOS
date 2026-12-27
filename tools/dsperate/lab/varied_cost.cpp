// SPDX-License-Identifier: GPL-3.0-or-later
// Holdout pictures. Deliberately absent from training. Project narrow and
// wide triangles and quads with independently slanted top and bottom edges.
// Exercise exceptional routes mixed into the same bins as the fast cases.
#include "shapes.h"
#include <cstdio>
#include <cstdlib>
#include <memory>

using namespace ds;
namespace {
void varied(NDS& nds, u32& x, int picture, bool wide) {
  scene::Random rnd{x};
  auto w32 = [&](u32 addr, u32 v) { nds.bus.dma_write32(Cpu::ARM9, addr, v); };
  auto w16 = [&](u32 addr, u32 v) { nds.bus.dma_write16(Cpu::ARM9, addr, static_cast<u16>(v)); };
  auto cmd = [&](u32 c, u32 v) { w32(0x04000400 + c * 4, v); };
  // Vary marking and AA separately. Some pictures also have fog and
  // alpha testing. Cross every bin boundary with a full-height polygon.
  const u32 flags = 9 | ((picture & 3) << 4) | (picture % 3 == 0 ? 0x84 : 0);
  w16(0x04000060, flags);
  w16(0x04000340, rnd(32));
  w32(0x04000350, 0x001f2108);
  w32(0x04000354, 0x7fff);
  for (u32 i = 0; i < 8; ++i) w16(0x04000330 + i * 2, rnd(32768));
  const u32 m[16] = {4096, 0, 0, 0, 0, 5461, 0, 0, 0, 0, 0xfffff000u, 0xfffff000u, 0, 0, 0xffffff00u, 2048};
  cmd(0x10, 0); cmd(0x15, 0);
  for (u32 v : m) cmd(0x16, v);
  cmd(0x10, 1); cmd(0x15, 0); cmd(0x60, 0xbfff0000);
  for (int i = 0; i < (wide ? 290 : 1150); ++i) {
    const int w = 1 + rnd(wide ? 82 : 17), h = i ? 1 + rnd(12) : 192;
    const int left = i ? static_cast<int>(rnd(273 - w)) - 8 : 80;
    const int top = i ? static_cast<int>(rnd(201 - h)) - 4 : 0;
    const int dx = static_cast<int>(rnd(h + 3)) - h / 2;
    const int cap = i % 3 == 0 ? 0 : i % 3 == 1 ? 1 : static_cast<int>(rnd(6)) - 2;
    const int foot = i % 2 == 0 ? 0 : static_cast<int>(rnd(5)) - 2;
    const int sx[] = {left, left + w, left + w + dx, left + dx};
    const int sy[] = {top, top + cap, top + h + foot, top + h};
    const int n = i % 4 ? 4 : 3;
    const int first = rnd(n), step = rnd(2) ? 1 : n - 1;
    const u32 alpha = i % 8 == 0 ? rnd(32) : i % 47 == 0 ? 0 : 31;
    const u32 blend = i % 7 == 0 ? rnd(4) : 0;
    const u32 id = i % 29 ? rnd(64) : 0;
    const u32 depth_write = rnd(2);
    cmd(0x29, 0xc0 | (blend << 4) | (depth_write << 11) | ((i % 31 == 0) << 14) |
              (rnd(2) << 15) | (alpha << 16) | (id << 24));
    const u32 fmt = i % 6 == 0 ? rnd(8) : 2 + rnd(3);
    const u32 address = rnd(0x8000), wrap = rnd(16);
    cmd(0x2a, address | (wrap << 16) | (2 << 20) | (1 << 23) | (fmt << 26) | (rnd(2) << 29));
    cmd(0x2b, rnd(0x1000));
    cmd(0x40, n == 4 ? 1 : 0);
    cmd(0x20, rnd(0x8000));
    const s32 z = 4096 + rnd(6144);
    for (int j = 0; j < n; ++j) {
      const int v = (first + step * j) % n;
      if (i % 5) cmd(0x20, rnd(0x8000));
      const u32 s = rnd(0x10000);
      cmd(0x22, s | (rnd(0x10000) << 16));
      const s32 d = i % 9 ? z + static_cast<s32>(rnd(2048)) : (z & ~127);
      const s32 vx = (sx[v] - 128) * d / 128;
      const s32 vy = (96 - sy[v]) * d / 128;
      cmd(0x23, (vx & 0xffff) | (static_cast<u32>(vy) << 16));
      cmd(0x23, (2048 - d) & 0xffff);
    }
    cmd(0x41, 0);
  }
  cmd(0x50, (picture & 1) | (picture % 11 == 0 ? 2 : 0));
}
void mark() {
#ifdef __aarch64__
  __asm__ volatile("hint #42" ::: "memory");
#endif
}
}

int main(int argc, char** argv) {
  const bool pixels = argc == 4 && !std::strcmp(argv[3], "--pixels");
  if ((argc != 3 && !pixels) || (std::strcmp(argv[2], "short") && std::strcmp(argv[2], "long"))) return 2;
  const int pictures = std::atoi(argv[1]);
  if (pictures < 1) return 2;
  auto machine = std::make_unique<NDS>();
  u32 seed = 1187201;
  texture(*machine, seed);
  auto& gx = machine->gpu3d;
  for (int n = 1; n <= pictures; ++n) {
    varied(*machine, seed, n, !std::strcmp(argv[2], "long"));
    gx.vblank();
    if (n == pictures) mark();
    gx.render_frame();
    gx.sync_raster();
    if (n == pictures) mark();
    const auto ref = gx.frame_ref(false);
    u64 hash = 0xcbf29ce484222325ULL;
    for (u32 y = 0; y < SCREEN_H; ++y) {
      const u32* row = gx.line(ref, y);
      if (!row) return 1;
      if (pixels) {
        if (std::fwrite(row, sizeof(u32), SCREEN_W, stdout) != SCREEN_W) return 1;
        continue;
      }
      for (u32 x = 0; x < SCREEN_W; ++x) hash = (hash ^ row[x]) * 1099511628211ULL;
    }
    if (!pixels) std::printf("%s %d polygons %u %016llx\n", argv[2], n, gx.render_polygon_count(), (unsigned long long)hash);
    ++machine->frame_count;
  }
}
