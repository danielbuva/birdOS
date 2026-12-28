// SPDX-License-Identifier: GPL-3.0-or-later
// raster_cost PICTURES short|long|town|race|flat [PART]
// HINT #42 around the final raster only. Run inline with DS_HOST_CORES=1.
// Separately use DS_PROFILE=2 to count work, never to price it.
#include "driver.h"
#include "shapes.h"
#include "core/profile.h"
#include <cstdio>
#include <cstdlib>
#include <memory>

using namespace ds;

static inline void mark() {
#if defined(__aarch64__)
  asm volatile("hint #42" ::: "memory");
#endif
}

int LAB_ENTRY(raster_cost)(int argc, char** argv) {
  if (argc < 3 || argc > 4) return 2;
  const int pics = std::atoi(argv[1]);
  const int part = argc > 3 ? std::atoi(argv[3]) : -1;
  const char* kind = argv[2];
  if (pics < 1 || part < -1 || part > 6 ||
      (std::strcmp(kind, "short") && std::strcmp(kind, "long") &&
       std::strcmp(kind, "town") && std::strcmp(kind, "race") && std::strcmp(kind, "flat"))) return 2;
  prof::set_level(std::getenv("DS_PROFILE"));
  auto machine = std::make_unique<NDS>();
  NDS& nds = *machine;
  u32 x = scene_seed(12345);
  texture(nds, x);
  auto& gx = nds.gpu3d;
  for (int i = 1; i <= pics; ++i) {
    shapes(nds, x, kind, part);
    gx.vblank();
    if (i == pics) mark();
    gx.render_frame();
    gx.sync_raster();
    if (i == pics) mark();
    const auto r = gx.frame_ref(false);
    u64 hash = 1469598103934665603ull;
    for (u32 y = 0; y < SCREEN_H; ++y) {
      const u32* row = gx.line(r, y);
      if (!row) return 1;
      for (u32 j = 0; j < SCREEN_W; ++j) hash = (hash ^ row[j]) * 1099511628211ull;
    }
    std::printf("%s %d polygons %u %016llx\n", kind, i, gx.render_polygon_count(), (unsigned long long)hash);
    ++nds.frame_count;
  }
  if (prof::heavy) {
    const auto lines = prof::count(prof::C_POLY_LINES), dots = prof::count(prof::C_SPAN_PIXELS);
    const auto hidden = prof::count(prof::C_SPAN_OCCLUDED);
    if (!lines || !dots) return 1;
    std::printf("pictures %d lines %llu dots %llu hidden %llu empty %llu chunks %llu\n", pics,
                (unsigned long long)lines, (unsigned long long)dots, (unsigned long long)hidden,
                (unsigned long long)prof::count(prof::C_SPAN_EMPTY),
                (unsigned long long)prof::count(prof::C_CHUNK_ENTRIES));
  }
  return 0;
}
