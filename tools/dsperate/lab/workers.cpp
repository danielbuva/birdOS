// SPDX-License-Identifier: GPL-3.0-or-later
// workers PICTURES short|long WORKER
// Train the core on real submissions. Replay one deterministic distribution
// of their bins on the caller, where the A53 reader can count instructions.
#include "shapes.h"
#ifdef DS_LAB_MIXED_WORKERS
#include "mixed.h"
#endif
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <vector>

using namespace ds;
using R = gpu::Renderer3D;
static void mark() {
#if defined(__aarch64__)
  asm volatile("hint #42" ::: "memory");
#endif
}

// The coordinator resets its own shared schedule before submission.
// On older builds the first worker builds its buckets in the job.
template<class T>
auto reset_owner(T& r, int) -> decltype(r.use_schedule(r), void()) { r.use_schedule(r); }
template<class T> void reset_owner(T&, long) {}
template<class T>
auto begin_owner(T& r, int) -> decltype(r.build_edges(), void()) { r.build_edges(); }
template<class T> void begin_owner(T&, long) {}

template<class T>
auto prepare(T& r, T& owner, int) -> decltype(r.prepare_worker(owner, *owner.gx_, owner.list_polys_,
    owner.list_count_, owner.texels_in_, &owner.rs_frame_), void()) {
  r.prepare_worker(owner, *owner.gx_, owner.list_polys_, owner.list_count_, owner.texels_in_, &owner.rs_frame_);
}
template<class T> void prepare(T& r, T& owner, long) {
  r.prepare_worker(*owner.gx_, owner.list_polys_, owner.list_count_, owner.texels_in_, &owner.rs_frame_);
}

static bool replay(R& owner, const R::FrameRef& frame, unsigned selected) {
  if (owner.last_nb_ != 3 || frame.nbins != 8 || owner.bands_.size() < 2 || !frame.out) {
    std::fprintf(stderr, "need three workers and eight bins\n");
    return false;
  }
  std::vector<u32> output(SCREEN_W * SCREEN_H);
  std::transform(frame.out, frame.out + output.size(), output.begin(), [](u32 v) { return ~v; });
  reset_owner(owner, 0);
  const bool fault = std::getenv("DS_LAB_WORKER_FAULT") != nullptr;
  for (unsigned worker = 0; worker < 3; ++worker) {
    R& r = worker ? *owner.bands_[worker - 1] : owner;
    auto* old = r.out_dst_;
    const unsigned first = fault && worker == 0 ? 3 : worker;
    if (worker == selected) mark();
    if (worker) prepare(r, owner, 0);
    else begin_owner(r, 0);
    for (unsigned b = first; b < frame.nbins; b += 3) {
      const s32 lo = frame.bin_y[b], hi = frame.bin_y[b + 1];
      if (hi > lo) r.render_band(lo, hi, output.data());
    }
    if (worker == selected) mark();
    r.out_dst_ = old;
  }
  for (u32 i = 0; i < output.size(); ++i) {
    if (output[i] == frame.out[i]) continue;
    std::fprintf(stderr, "bin replay differs at (%u,%u) %08x vs %08x\n",
                 i % SCREEN_W, i / SCREEN_W, output[i], frame.out[i]);
    return false;
  }
  return true;
}

int main(int argc, char** argv) {
  if (argc != 4) return 2;
  const int count = std::atoi(argv[1]);
  const char* shape = argv[2];
  if (count < 1 || (std::strcmp(shape, "short") && std::strcmp(shape, "long")) ||
      std::strlen(argv[3]) != 1 || argv[3][0] < '0' || argv[3][0] > '2') return 2;
  auto machine = std::make_unique<NDS>();
  auto& gx = machine->gpu3d;
  gx.set_ahead(false);
#ifdef DS_LAB_MIXED_WORKERS
  u32 seed = 1187201;
#else
  u32 seed = 12345;
#endif
  texture(*machine, seed);
  for (int i = 1; i <= count; ++i) {
#ifdef DS_LAB_MIXED_WORKERS
    scene::varied(*machine, seed, i, !std::strcmp(shape, "long"));
#else
    shapes(*machine, seed, shape);
#endif
    gx.vblank();
    gx.render_frame();
    const auto frame = gx.frame_ref(false);
    gx.sync_raster();
    if (i == count && !replay(gx.renderer(), frame, static_cast<unsigned>(argv[3][0] - '0'))) return 1;
#ifdef DS_LAB_MIXED_WORKERS
    u64 hash = 0xcbf29ce484222325ULL;
#else
    u64 hash = 1469598103934665603ull;
#endif
    for (u32 y = 0; y < SCREEN_H; ++y)
      for (u32 j = 0; j < SCREEN_W; ++j) hash = (hash ^ frame.line(y)[j]) * 1099511628211ull;
    std::printf("%s %d polygons %u %016llx", shape, i, gx.render_polygon_count(),
                static_cast<unsigned long long>(hash));
    for (unsigned k = 0; k <= frame.nbins; ++k) std::printf(" %d", frame.bin_y[k]);
    std::putchar('\n');
    ++machine->frame_count;
  }
}
