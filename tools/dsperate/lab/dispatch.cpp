// SPDX-License-Identifier: GPL-3.0-or-later
// Compare the complete saved raster with an inline draw across worker changes.
// Inspect the selected bin context before sync_raster can claim from it.
#include "shapes.h"
#include "core/host_cores.h"
#include "core/state/state.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <vector>

using namespace ds;
using Pictures = std::vector<std::vector<u8>>;

static void require(bool ok, const char* why, unsigned frame) {
  if (ok) return;
  std::fprintf(stderr, "frame %u: %s\n", frame + 1, why);
  // A broken dispatch may also prevent draining the queue at destruction.
  std::_Exit(1);
}

// Both the old per-generation copy and the shared frame use the same
// public frame reference. Check its bounds against the actual inputs.
template<class Renderer, class Frame>
static auto current(const Renderer& r, const Frame& frame, int) -> decltype(r.ctx_[0].nbins, bool()) {
  const auto& c = r.ctx_[frame.gen & 1];
  return c.dst == frame.out && c.polys == r.list_polys_ && c.npoly == r.list_count_ &&
         c.gx == r.gx_ && c.nbins == frame.nbins &&
         std::equal(c.bin_y.begin(), c.bin_y.begin() + c.nbins + 1, frame.bin_y.begin());
}

template<class Renderer, class Frame>
static bool current(const Renderer& r, const Frame& frame, long) {
  return r.bin_dst_ == frame.out && r.nbins_ == frame.nbins &&
         std::equal(r.bin_y_.begin(), r.bin_y_.begin() + frame.nbins + 1, frame.bin_y.begin());
}

static void mark() {
#if defined(__aarch64__)
  asm volatile("hint #42" ::: "memory");
#endif
}

// The cycle reader follows CPU 0. Stop counting before the caller can
// claim bins in sync_raster. Hash every picture after all workers finish.
static int measure(int pictures, const char* shape) {
  if (pictures < 2 || (std::strcmp(shape, "short") && std::strcmp(shape, "long"))) return 2;
  auto machine = std::make_unique<NDS>();
  NDS& nds = *machine;
  auto& gx = nds.gpu3d;
  gx.set_ahead(false);
  const char* seed = std::getenv("DS_LAB_SEED");
  u32 x = seed ? static_cast<u32>(std::strtoul(seed, nullptr, 0)) : 12345;
  texture(nds, x);
  for (int i = 1; i <= pictures; ++i) {
    shapes(nds, x, shape);
    gx.vblank();
    if (i == pictures) mark();
    gx.render_frame();
    if (i == pictures) mark();
    const auto frame = gx.frame_ref(false);
    require(frame.nbins != 0 && gx.renderer().last_nb_ == 3, "expected three workers", i - 1);
    gx.sync_raster();
    u64 hash = 1469598103934665603ull;
    for (u32 y = 0; y < SCREEN_H; ++y)
      for (u32 j = 0; j < SCREEN_W; ++j) hash = (hash ^ frame.line(y)[j]) * 1099511628211ull;
    std::printf("%s %d polygons %u %016llx\n", shape, i, gx.render_polygon_count(),
                static_cast<unsigned long long>(hash));
    ++nds.frame_count;
  }
  return 0;
}

static Pictures draw(const char* change, unsigned before, bool threaded) {
  const bool cores = !std::strcmp(change, "cores"), lag = !std::strcmp(change, "lag");
  set_host_cores(threaded ? (cores ? 2 : 3) : 1);
  auto machine = std::make_unique<NDS>();
  NDS& nds = *machine;
  u32 seed = 12345;
  texture(nds, seed);
  auto& gx = nds.gpu3d;
  auto& r = gx.renderer();
  Pictures pictures;
  u64 generation = 0;
  gpu::Renderer3D::FrameRef previous{};
  const void* pool = nullptr;
  for (unsigned i = 0; i < before + 2; ++i) {
    if (i == before) {
      if (cores && threaded) set_host_cores(3);
      if (!cores && !lag) {
        const auto& saved = pictures.back();
        state::Reader rd(saved.data(), saved.size());
        r.sync_output(rd);
        require(rd.ok(), "R3DO load failed", i);
        state::Writer again;
        r.sync_output(again);
        require(again.data() == saved, "R3DO round trip changed", i);
      }
    }
    shapes(nds, seed, i < before ? "short" : "long");
    gx.vblank();
    // Reproduce a light first picture followed by a request for three
    // workers. The compositor itself is not involved in this test.
    nds.gpu.lazy_frame_ = false;
    nds.gpu.lag_frame_ = lag && i < before;
    gx.render_frame();
    const auto frame = gx.frame_ref(false);
    if (threaded) {
      require(r.last_nb_ == ((cores || lag) && i < before ? 2u : 3u), "unexpected worker count", i);
      require(frame.nbins && current(r, frame, 0), "worker selected a stale bin context", i);
      require(frame.gen > generation, "repeated dispatch generation", i);
      if (cores || lag) {
        if (i == before) {
          // A compositor retaining the previous picture can still ask
          // for its first and last lines after the pool grew.
          require(pool == r.pool_.get(), "worker pool was replaced", i);
          r.sync_line(previous, 0);
          r.sync_line(previous, 191);
        }
        previous = frame;
        pool = r.pool_.get();
      }
      generation = frame.gen;
    } else require(!frame.nbins, "expected inline drawing", i);
    gx.sync_raster();
    state::Writer w;
    r.sync_output(w);
    pictures.push_back(std::move(w.data()));
    ++nds.frame_count;
  }
  return pictures;
}

int main(int argc, char** argv) {
  if (argc == 3) return measure(std::atoi(argv[1]), argv[2]);
  if (argc > 3) return 2;
  if (std::getenv("DS_HOST_CORES") || std::getenv("DS_R3D_BANDS")) {
    std::fprintf(stderr, "Unset DS_HOST_CORES and DS_R3D_BANDS for dispatch\n");
    return 2;
  }
  set_thread_layout(true);
  unsigned checks = 0;
  for (const char* change : {"load", "lag", "cores"}) {
    if (argc > 1 && std::strcmp(argv[1], change)) continue;
    for (unsigned before = 1; before <= (!std::strcmp(change, "load") ? 3u : 1u); ++before) {
      const auto reference = draw(change, before, false);
      const auto binned = draw(change, before, true);
      for (unsigned i = 0; i < reference.size(); ++i)
        require(reference[i] == binned[i], "R3DO differs from inline draw", i);
      std::printf("dispatch %s after %u: %zu pictures OK\n", change, before, binned.size());
      ++checks;
    }
  }
  return checks ? 0 : 2;
}
