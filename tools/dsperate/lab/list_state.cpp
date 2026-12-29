// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise the saved geometry lists as well as the composited 3D plane.
// Write the chunks as binary data for comparison across independent builds.
#include "core/state/state.h"
#include "shapes.h"
#include <cstdio>
#include <cstring>
#include <memory>

using namespace ds;

int main(int argc, char** argv) {
  const bool fault = argc == 2 && !std::strcmp(argv[1], "--fault");
  if (argc != 1 && !fault) return 2;
  auto machine = std::make_unique<NDS>();
  auto restored = std::make_unique<NDS>();
  auto& gx = machine->gpu3d;
  auto& copy = restored->gpu3d;
  gx.set_ahead(false);
  copy.set_ahead(false);
  u32 seed = 128233;
  texture(*machine, seed);
  for (const char* shape : {"short", "long", "town", "race", "flat", "long", "short", "town"}) {
    shapes(*machine, seed, shape);
    gx.vblank();
    gx.render_frame();
    gx.sync_raster();
    if (!gx.render_polygon_count()) return 1;

    state::Writer saved;
    gx.sync_state(saved);
    const auto& bytes = saved.data();
    state::Reader input(bytes.data(), bytes.size());
    copy.sync_state(input);
    if (!input.ok() || copy.render_polygon_count() != gx.render_polygon_count()) {
      std::fprintf(stderr, "failed to restore %s list\n", shape);
      return 1;
    }
    if (fault) const_cast<gpu::Polygon*>(copy.render_polygons()[0])->w[0] ^= 1;
    state::Writer second;
    copy.sync_state(second);
    if (bytes != second.data()) {
      std::fprintf(stderr, "saved list or raster changed on %s round trip\n", shape);
      return 1;
    }
    if (std::fwrite(bytes.data(), 1, bytes.size(), stdout) != bytes.size()) return 1;
    std::fprintf(stderr, "%s %u polygons %zu bytes\n", shape, gx.render_polygon_count(), bytes.size());
    ++machine->frame_count;
  }
  return std::fflush(stdout) ? 1 : 0;
}
