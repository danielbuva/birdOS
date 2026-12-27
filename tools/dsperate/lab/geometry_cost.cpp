// SPDX-License-Identifier: GPL-3.0-or-later
// geometry_cost PICTURES short|long|town|race|flat|strip|wide
// With DS_HOST_CORES=1 the two hint markers bracket only the last geometry
// replay, including its polygon sort. Earlier pictures exercise reuse.
#include "driver.h"
#include "shapes.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>

using namespace ds;

// 1,600 quads, shared vertices and many ties. Put half in the manual
// translucent group. "wide" also wraps the viewport's 32-bit products.
static void strips(gpu::Gpu3D& gx, u32 frame, bool wide) {
  auto cmd = [&](u32 op, u32 v) { gx.gx_port_write(0x04000400 + 4 * op, v); };
  const u32 scale = wide ? 0xffffff : 0x1000;
  cmd(0x10, 0);
  for (int i = 0; i < 16; ++i) cmd(0x16, i % 5 ? 0 : scale);
  cmd(0x60, wide ? 0xbf000002 : 0xbfff0000);
  for (u32 r = 0; r < 40; ++r) {
    const u32 y = 352 * ((r * 13 + frame) % 20) - 3520;
    cmd(0x29, (r << 24) | ((r & 1 ? 13 : 31) << 16) | 0xc0);
    cmd(0x20, 0x310 + r * 27);
    cmd(0x40, 3);
    for (u32 i = 0; i <= 40; ++i) {
      const u32 x = i * 176 - 3520;
      for (u32 j = 0; j < 2; ++j) {
        cmd(0x22, (i << 7) | (j << 23));
        cmd(0x23, (x & 0xffff) | ((y + 352 * j) << 16));
        cmd(0x23, r * 16);
      }
    }
    cmd(0x41, 0);
  }
  cmd(0x50, 1 | (frame & 2));
}

static inline void mark() {
#if defined(__aarch64__)
  asm volatile("hint #42" ::: "memory");
#endif
}

int LAB_ENTRY(geometry_cost)(int argc, char** argv) {
  if (argc != 3) return 2;
  const int pics = std::atoi(argv[1]);
  const char* kind = argv[2];
  const bool wide = !std::strcmp(kind, "wide"), strip = wide || !std::strcmp(kind, "strip");
  if (pics < 1 || (!strip && std::strcmp(kind, "short") && std::strcmp(kind, "long") &&
      std::strcmp(kind, "town") && std::strcmp(kind, "race") && std::strcmp(kind, "flat"))) return 2;
  auto machine = std::make_unique<NDS>();
  NDS& nds = *machine;
  auto& gx = nds.gpu3d;
  gx.set_ahead(false);
  u32 x = scene_seed(12345);
  texture(nds, x);
  for (int f = 0; f < pics; ++f) {
    if (strip) strips(gx, f, wide);
    else shapes(nds, x, kind);
    if (f + 1 == pics) mark();
    gx.vblank();
    if (f + 1 == pics) mark();

    gx.render_frame();
    gx.sync_raster();
    const u32 n = gx.render_polygon_count();
    if (!n || (strip && n != 1600)) return 1;
    // Pointers in the same RAM bank are in submission order. Equal keys
    // must retain it, including the whole manual translucent group.
    u64 hash = 1469598103934665603ull;
    auto mix = [&](u32 v) { hash = (hash ^ v) * 1099511628211ull; };
    u32 last = 0;
    for (u32 i = 0; i < n; ++i) {
      const gpu::Polygon& p = *gx.render_polygons()[i];
      const u32 key = strip && p.translucent ? 0x10000 : p.sort_key;
      if (i && (key < last || (key == last && &p <= gx.render_polygons()[i - 1]))) {
        std::fprintf(stderr, "polygon %u out of order in picture %d\n", i, f);
        return 1;
      }
      last = key;
      mix(p.nverts); mix(p.sort_key); mix(p.attr); mix(p.texparam); mix(p.texpal);
      mix(p.vtop); mix(p.vbot); mix(p.xtop); mix(p.ytop); mix(p.xbot); mix(p.ybot);
      mix(p.facing); mix(p.degenerate); mix(p.translucent); mix(p.wbuffer);
      mix(p.shadow_mask); mix(p.shadow);
      for (u32 k = 0; k < p.nverts; ++k) {
        const gpu::Vertex& v = gx.vertex(p.vtx[k]);
        mix(p.vtx[k]); mix(p.z[k]); mix(p.w[k]);
        for (auto a : v.pos) mix(a);
        for (auto a : v.col) mix(a);
        for (auto a : v.tex) mix(a);
        for (auto a : v.fcol) mix(a);
        mix(v.sx); mix(v.sy); mix(v.fx); mix(v.fy); mix(v.clipped);
      }
    }
    std::printf("%s %d polygons %u %016llx\n", kind, f + 1, n, static_cast<unsigned long long>(hash));
    ++nds.frame_count;
  }
  return 0;
}
