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
      const auto& c = r.ctx_[frame.gen & 1];
      require(r.last_nb_ == ((cores || lag) && i < before ? 2u : 3u), "unexpected worker count", i);
      require(frame.nbins && c.dst == frame.out && c.polys == r.list_polys_ &&
              c.npoly == r.list_count_ && c.gx == &gx && c.nbins == frame.nbins &&
              std::equal(c.bin_y.begin(), c.bin_y.begin() + c.nbins + 1, frame.bin_y.begin()),
              "worker selected a stale bin context", i);
      require(frame.gen > generation, "repeated dispatch generation", i);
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
