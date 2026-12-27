// SPDX-License-Identifier: GPL-3.0-or-later
// Time the same interval as raster_cost, including the wait for all
// workers. Only the native handheld's clocks are meaningful here.
#include "mixed.h"
#include <algorithm>
#include <charconv>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <time.h>
#include <vector>

using namespace ds;

namespace {
int number(const char* text) {
  int n = -1;
  const char* end = text + std::strlen(text);
  const auto r = std::from_chars(text, end, n);
  return r.ec == std::errc{} && r.ptr == end ? n : -1;
}

u64 stamp(clockid_t clock) {
  timespec t{};
  if (clock_gettime(clock, &t)) {
    std::perror("clock_gettime");
    std::exit(1);
  }
  return u64(t.tv_sec) * 1000000000 + t.tv_nsec;
}

void report(const char* name, std::vector<u64>& ns) {
  std::sort(ns.begin(), ns.end());
  double total = 0;
  for (u64 t : ns) total += double(t);
  auto percentile = [&](unsigned p) { return double(ns[(ns.size() * p - 1) / 100]) / 1000; };
  std::fprintf(stderr, "%s us  mean %.2f  p50 %.2f  p95 %.2f  p99 %.2f  max %.2f\n",
               name, total / double(ns.size()) / 1000, percentile(50), percentile(95),
               percentile(99), percentile(100));
}
}

int main(int argc, char** argv) {
  if (argc < 4 || argc > 5) {
    std::fprintf(stderr, "handheld PICTURES [mixed-]short|long WORKERS [WARMUP]\n");
    return 2;
  }
  const int frames = number(argv[1]), workers = number(argv[3]);
  const int warmup = argc == 5 ? number(argv[4]) : 0;
  const bool mixed = !std::strncmp(argv[2], "mixed-", 6);
  const char* kind = argv[2] + (mixed ? 6 : 0);
  if (frames <= 0 || frames > 1000000 || warmup < 0 || warmup >= frames || workers < 0 ||
      workers > 3 || (std::strcmp(kind, "short") && std::strcmp(kind, "long"))) return 2;
  if (std::getenv("DS_PROFILE") || std::getenv("DS_DEBUG_R3D_BINS")) {
    std::fprintf(stderr, "Unset DS_PROFILE and DS_DEBUG_R3D_BINS for timing\n");
    return 2;
  }
  // Geometry runs at vblank, outside the timed region. Zero workers
  // means a single inline band, one means the pool with a single worker.
  if (setenv("DS_GX_THREAD", "0", 1) || setenv("DS_R3D_BANDS", argv[3], 1) ||
      setenv("DS_HOST_CORES", workers > 1 ? argv[3] : "1", 1)) return 1;
  const auto count = size_t(frames - warmup);
  std::vector<u64> process(count), caller(count), elapsed(count);
  auto nds = std::make_unique<NDS>();
  u32 seed = mixed ? 1187201 : 12345;
  texture(*nds, seed);
  auto& gx = nds->gpu3d;
  for (int i = 1; i <= frames; ++i) {
    if (mixed) scene::varied(*nds, seed, i, !std::strcmp(kind, "long"));
    else shapes(*nds, seed, kind, -1);
    gx.vblank();
    const u64 start = stamp(CLOCK_MONOTONIC);
    const u64 cpu = stamp(CLOCK_PROCESS_CPUTIME_ID);
    const u64 self = stamp(CLOCK_THREAD_CPUTIME_ID);
    gx.render_frame();
    gx.sync_raster();
    const u64 thread_ns = stamp(CLOCK_THREAD_CPUTIME_ID) - self;
    const u64 process_ns = stamp(CLOCK_PROCESS_CPUTIME_ID) - cpu;
    const u64 wall_ns = stamp(CLOCK_MONOTONIC) - start;
    if (i > warmup) {
      const auto index = size_t(i - warmup - 1);
      process[index] = process_ns;
      caller[index] = thread_ns;
      elapsed[index] = wall_ns;
    }
    // Match raster_cost and varied_cost, including the warmup witnesses.
    const auto ref = gx.frame_ref(false);
    u64 hash = mixed ? 0xcbf29ce484222325ULL : 1469598103934665603ULL;
    for (u32 y = 0; y < SCREEN_H; ++y) {
      const u32* row = gx.line(ref, y);
      if (!row) return 1;
      for (u32 x = 0; x < SCREEN_W; ++x) hash = (hash ^ row[x]) * 1099511628211ULL;
    }
    std::printf("%s %d polygons %u %016llx\n", kind, i, gx.render_polygon_count(),
                static_cast<unsigned long long>(hash));
    ++nds->frame_count;
  }
  std::fprintf(stderr, "%s  workers %d  pictures %d  warmup %d\n", argv[2], workers, frames - warmup, warmup);
  report("process", process);
  report("caller ", caller);
  report("elapsed", elapsed);
}
