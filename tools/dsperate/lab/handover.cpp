// SPDX-License-Identifier: GPL-3.0-or-later
// Hold the geometry worker while the scheduler publishes VBlank and
// line 215. Only the separate handover test has this pause in its core.
#include "shapes.h"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <cstring>
#include <thread>

namespace {
std::atomic<unsigned> phase{0};
void wait_while(unsigned current) {
  const auto limit = std::chrono::steady_clock::now() + std::chrono::seconds(30);
  while (phase.load() == current) {
    if (std::chrono::steady_clock::now() > limit) {
      std::fprintf(stderr, "geometry checkpoint timed out in phase %u\n", current);
      std::_Exit(2);
    }
    std::this_thread::yield();
  }
}

enum class Trial { Normal, Repeat, Power, Disabled };

struct Picture { ds::u32 polygons; ds::u64 hash; bool pending; };
Picture render(bool delayed, Trial trial) {
  using namespace ds;
  auto nds = std::make_unique<NDS>();
  auto& gx = nds->gpu3d;
  gx.set_ahead(false);
  u32 seed = 12345;
  texture(*nds, seed);
  const bool disabled = trial == Trial::Disabled;
  if (disabled) gx.set_powcnt(8);
  shapes(*nds, seed, "long");
  if (delayed) {
    // Publish the SWAP already in the log, without settling it first.
    if (!gx.cmd_n_ || gx.vb_wait_ || gx.raster_due_) std::exit(2);
    gx.ahead_on_ = true;
    phase.store(1);
    gx.hand_over();
    wait_while(1);
  }
  gx.vblank();
  bool pending = false;
  if (trial == Trial::Repeat) {
    // VCOUNT writes during lines 202..212 can revisit 192 before 215.
    // Let a synchronous takeover run. If it never happens, keep the
    // worker stopped until we have observed the overwritten request.
    std::thread release;
    if (delayed) release = std::thread([&] {
      while (phase.load() == 2 && !gx.exec_want_.load()) std::this_thread::yield();
      phase.store(3);
    });
    gx.vblank();
    pending = gx.vb_wait_ || gx.cmd_n_ != 0;
    if (delayed) { phase.store(3); release.join(); gx.ahead_.wait(); }
  }
  gx.render_frame();
  if (delayed && trial != Trial::Repeat) {
    if (!gx.vb_wait_ || !gx.raster_due_) std::exit(2);
    phase.store(3);
    // Toggle only the screen swap bit between two equal power settings.
    // TSan can see any redundant write racing with the worker's SWAP.
    if (trial == Trial::Power || disabled) {
      for (int i = 0; i < 256; ++i) gx.set_powcnt((disabled ? 8 : 12) | ((i & 1) << 15));
    }
    gx.ahead_.wait();
  }
  gx.sync_raster();
  const auto frame = gx.frame_ref(false);
  u64 hash = 1469598103934665603ull;
  for (u32 y = 0; y < SCREEN_H; ++y)
    for (u32 x = 0; x < SCREEN_W; ++x)
      hash = (hash ^ frame.line(y)[x]) * 1099511628211ull;
  return {gx.render_polygon_count(), hash, pending};
}
}

extern "C" void ds_lab_geometry_gap() {
  if (phase.load() == 1) {
    phase.store(2);
    wait_while(2);
  }
}

int main(int argc, char** argv) {
  Trial trial = Trial::Normal;
  if (argc == 2 && !std::strcmp(argv[1], "repeat")) trial = Trial::Repeat;
  else if (argc == 2 && !std::strcmp(argv[1], "power")) trial = Trial::Power;
  else if (argc == 2 && !std::strcmp(argv[1], "disabled")) trial = Trial::Disabled;
  else if (argc != 1) return 2;
  const Picture a = render(false, trial), b = render(true, trial);
  std::printf("inline %u %016llx, delayed %u %016llx, pending %u/%u\n",
              a.polygons, static_cast<unsigned long long>(a.hash),
              b.polygons, static_cast<unsigned long long>(b.hash),
              static_cast<unsigned>(a.pending), static_cast<unsigned>(b.pending));
  const bool original = trial == Trial::Normal || trial == Trial::Power;
  return (original && (a.polygons != 435 || a.hash != 0x081a56bb54853aacull)) ||
         a.polygons != b.polygons || a.hash != b.hash || a.pending || b.pending;
}
