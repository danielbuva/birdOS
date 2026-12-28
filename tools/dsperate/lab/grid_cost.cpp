// SPDX-License-Identifier: GPL-3.0-or-later
// grid_cost PICTURES WIDTH HEIGHT [LAYERS [PITCH]]
// Vary the number of polygons, rows, visible dots or hidden layers
// independently. A regular grid of perspective quads, never used for PGO.
#include "shapes.h"
#include "core/profile.h"
#include <cstdio>
#include <cstdlib>
#include <memory>

using namespace ds;

namespace {
void mark() {
#if defined(__aarch64__)
  asm volatile("hint #42" ::: "memory");
#endif
}

void grid(NDS& nds, int picture, int width, int height, int layers, int pitch) {
  const auto cmd = [&](u32 k, u32 v) { nds.bus.dma_write32(Cpu::ARM9, 0x04000400 + 4*k, v); };
  const u32 projection[16] = {0x1000,0,0,0, 0,0x1555,0,0, 0,0,0xfffff000,0xfffff000, 0,0,0xffffff00,0x800};
  nds.bus.dma_write16(Cpu::ARM9, 0x04000060, 1 | 8); // no AA, test one depth layer
  nds.bus.dma_write32(Cpu::ARM9, 0x04000350, 0x001f2108);
  nds.bus.dma_write32(Cpu::ARM9, 0x04000354, 0x7fff);
  cmd(0x10, 0); cmd(0x15, 0);
  for (u32 v : projection) cmd(0x16, v);
  cmd(0x10, 1); cmd(0x15, 0);
  cmd(0x60, 0xbfff0000);
  // Restart the sequence each picture, so extra layers cannot change the front one.
  u32 seed = 12345u + 739u * static_cast<u32>(picture);
  scene::Random random{seed};
  for (int plane = 0; plane < layers; ++plane) {
    for (int y = 32; y < 160; y += height) {
      for (int x = 32; x < 224; x += pitch) {
        cmd(0x29, 0xc0 | (31 << 16) | (random(64) << 24));
        const u32 tex = random(24);
        cmd(0x2a, (tex * 0x5000 >> 3) | (3 << 16) | (2 << 20) | (2 << 23) | (3 << 26));
        cmd(0x2b, tex * 0x20);
        cmd(0x40, 1);
        for (int v = 0; v < 4; ++v) {
          const int right = (v == 1 || v == 2), bottom = v >= 2;
          // Project half a dot inside each coordinate's truncation interval.
          // W/256 is integral. Each new layer is behind the entire previous one.
          const int w = 24 + 12 * plane + 3 * right + 4 * (1 - bottom);
          const int vx = (2 * (x + width * right) - 255) * w;
          const int vy = (191 - 2 * (y + height * bottom)) * w;
          cmd(0x20, random(32768));
          cmd(0x22, (right << 9) | (bottom << 25));
          cmd(0x23, (static_cast<u32>(vy) << 16) | (vx & 0xffff));
          cmd(0x23, (2048 - 256 * w) & 0xffff);
        }
        cmd(0x41, 0);
      }
    }
  }
  cmd(0x50, 0);
}
}

int main(int argc, char** argv) {
  if (argc < 4 || argc > 6) return 2;
  const int count = std::atoi(argv[1]), w = std::atoi(argv[2]), h = std::atoi(argv[3]);
  const int layers = argc >= 5 ? std::atoi(argv[4]) : 1;
  const int pitch = argc == 6 ? std::atoi(argv[5]) : w;
  if (count < 1 || count > 3600 || w < 1 || pitch < w || 192 % pitch ||
      h < 1 || 128 % h || layers < 1 || layers > 3) return 2;
  const u32 polys = (192 / pitch) * (128 / h) * layers;
  if (polys > 1536) return 2;
  prof::set_level(std::getenv("DS_PROFILE"));
  auto nds = std::make_unique<NDS>();
  u32 seed = 81467;
  texture(*nds, seed);
  auto& gx = nds->gpu3d;
  gx.set_ahead(false);
  for (int i = 1; i <= count; ++i) {
    grid(*nds, i, w, h, layers, pitch);
    gx.vblank();
    if (i == count) mark();
    gx.render_frame();
    gx.sync_raster();
    if (i == count) mark();
    if (gx.render_polygon_count() != polys) return 1;
    const auto frame = gx.frame_ref(false);
    u64 hash = 1469598103934665603ull;
    for (u32 y = 0; y < SCREEN_H; ++y)
      for (u32 x = 0; x < SCREEN_W; ++x) hash = (hash ^ frame.line(y)[x]) * 1099511628211ull;
    std::printf("%d %016llx\n", i, static_cast<unsigned long long>(hash));
    ++nds->frame_count;
  }
  if (prof::heavy) {
    const u64 p = static_cast<u64>(count) * polys, rows = p * h;
    const auto lines = prof::count(prof::C_POLY_LINES), dots = prof::count(prof::C_SPAN_PIXELS);
    const auto hidden = prof::count(prof::C_SPAN_OCCLUDED);
    std::printf("polygons %llu lines %llu dots %llu hidden %llu\n",
                (unsigned long long)p, (unsigned long long)lines, (unsigned long long)dots, (unsigned long long)hidden);
    if (lines != rows || dots != rows*w || hidden != rows - rows/layers) return 1;
  }
}
