// SPDX-License-Identifier: GPL-3.0-or-later
#include "mixed.h"
#include <cstdio>
#include <cstdlib>
#include <memory>

using namespace ds;
namespace {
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
    scene::varied(*machine, seed, n, !std::strcmp(argv[2], "long"));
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
