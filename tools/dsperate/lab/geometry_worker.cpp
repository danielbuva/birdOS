// SPDX-License-Identifier: GPL-3.0-or-later
// geometry_worker pictures short|long inline|worker
// Exercise the real geometry worker's command loop on this thread. Give
// it a whole command log in one publication, with no scheduler races.
#include "shapes.h"
#include <atomic>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>

using namespace ds;
namespace {
void mark() {
#if defined(__aarch64__)
  asm volatile("hint #42" ::: "memory");
#endif
}
}

int main(int argc, char** argv) {
  if (argc != 4) return 2;
  const int count = std::atoi(argv[1]);
  const bool worker = !std::strcmp(argv[3], "worker");
  if (count < 1 || (std::strcmp(argv[2], "short") && std::strcmp(argv[2], "long")) ||
      (!worker && std::strcmp(argv[3], "inline"))) return 2;
  auto machine = std::make_unique<NDS>();
  auto& gx = machine->gpu3d;
  gx.set_ahead(false);
  u32 seed = 12345;
  texture(*machine, seed);
  for (int i = 1; i <= count; ++i) {
    shapes(*machine, seed, argv[2]);
    const u32 commands = gx.cmd_n_;
    if (!commands || gx.exec_i_ || gx.exec_p_ || gx.ahead_.running()) {
      std::fprintf(stderr, "need a fresh command log, got %u of %u\n", gx.exec_i_, commands);
      return 1;
    }
    if (i == count) mark();
    if (worker) {
      gx.exec_pub_.store(commands, std::memory_order_release);
      gx.run_ahead();
      if (gx.exec_i_ != commands || gx.exec_p_ != gx.par_n_) {
        std::fprintf(stderr, "worker stopped at %u of %u\n", gx.exec_i_, commands);
        return 1;
      }
    }
    // Include the list swap and sort in both windows. The inline path
    // also runs the commands here. The worker has already consumed them.
    gx.vblank();
    if (i == count) mark();
    gx.render_frame();
    const auto frame = gx.frame_ref(false);
    gx.sync_raster();
    u64 hash = 1469598103934665603ull;
    for (u32 y = 0; y < SCREEN_H; ++y)
      for (u32 x = 0; x < SCREEN_W; ++x)
        hash = (hash ^ frame.line(y)[x]) * 1099511628211ull;
    std::printf("%s %d polygons %u %016llx\n", argv[2], i, gx.render_polygon_count(),
                static_cast<unsigned long long>(hash));
    ++machine->frame_count;
  }
}
