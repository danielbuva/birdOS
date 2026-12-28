// SPDX-License-Identifier: GPL-3.0-or-later
// Run inline. Inspect the same command lists after normal rendering.
#include "mixed.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>

using namespace ds;
using R = gpu::Renderer3D;
namespace {
template<class E> auto direct(const E& e, int) -> decltype(e.fixed_sides) { return e.fixed_sides; }
template<class E> bool direct(const E&, long) { return false; }
template<class T>
auto stage(T& r, R::Edge& e, s32 a, s32 b, int) -> decltype(r.stage_spans(e, a, b)) {
  return r.stage_spans(e, a, b);
}
template<class T>
auto stage(T& r, R::Edge& e, s32 a, s32 b, long) -> decltype(r.stage_short(e, a, b)) {
  return r.stage_short(e, a, b);
}
s32 stage(R&, R::Edge&, s32 a, s32, ...) { return a; }
}
int main(int argc, char** argv) {
  if (argc != 3) return 2;
  const int count = std::atoi(argv[1]);
  const char* kind = argv[2];
  const bool mixed = !std::strncmp(kind, "mixed-", 6);
  const char* shape = mixed ? kind + 6 : kind;
  if (count < 1 || count > 1000 ||
      (std::strcmp(shape, "short") && std::strcmp(shape, "long") &&
       (mixed || (std::strcmp(shape, "town") && std::strcmp(shape, "race") && std::strcmp(shape, "flat"))))) return 2;
  auto nds = std::make_unique<NDS>();
  u32 seed = mixed ? 1187201 : 12345;
  texture(*nds, seed);
  auto& gx = nds->gpu3d;
  auto& r = gx.renderer();
  u64 polys = 0, fast = 0, lines = 0, fixed = 0, dots = 0;
  u64 jobs = 0, batched = 0, direct_dots = 0, eligible = 0, equal = 0, w = 0;
  for (int f = 1; f <= count; ++f) {
    if (mixed) scene::varied(*nds, seed, f, !std::strcmp(shape, "long"));
    else shapes(*nds, seed, kind);
    gx.vblank();
    gx.render_frame();
    gx.sync_raster();
    if (r.list_count_ != gx.render_polygon_count() || !r.list_count_) return 1;
    // The block decision precedes the depth result. A uniformly nearer
    // surface keeps this diagnostic from accumulating any real jobs.
    r.depth_.fill(0); r.attr_.fill(0);
    for (u32 i = 0; i < r.list_count_; ++i) {
      const auto& p = *r.list_polys_[i];
      if (p.degenerate || p.ytop >= 192) continue;
      R::Edge e{};
      r.setup_poly_ = i;
      r.setup_shade(e.sh, p);
      r.init_edges(e, p);
      ++polys;
      fast += direct(e, 0);
      const s32 end = std::min(192, std::max(p.ytop + 1, p.ybot));
      for (s32 a = std::max(0, p.ytop); a < end;) {
        const s32 b = std::min(end, (a / R::CHUNK + 1) * R::CHUNK);
        ++jobs;
        lines += b - a;
        if (direct(e, 0)) fixed += b - a;
        if (p.wbuffer) w += b - a;
        if (!p.shadow_mask) {
          r.precompute_lines(e, a, b);
          const s32 stop = stage(r, e, a, b, 0);
          if (r.njobs_) return 3;
          batched += stop - a;
          for (s32 y = a; y < b; ++y) {
            auto& ls = r.lines_[y - a];
            const u32 n = std::max(0, ls.xb - ls.xa);
            dots += n;
            if (ls.wl == ls.wr) ++equal;
            if (y < stop) direct_dots += n;
            // Test the same line as the first of a new block to count
            // rows kept off the fast path by an earlier exception.
            if (y != a) std::swap(r.lines_[0], ls);
            eligible += stage(r, e, y, y + 1, 0) - y;
            if (y != a) std::swap(r.lines_[0], ls);
            if (r.njobs_) return 4;
          }
        }
        a = b;
      }
    }
    ++nds->frame_count;
  }
  std::printf("%s %d pictures\n", kind, count);
  auto report = [](const char* name, u64 n, u64 all) {
    std::printf("%-30s %10llu / %10llu %6.2f%%\n", name,
                static_cast<unsigned long long>(n), static_cast<unsigned long long>(all),
                all ? 100. * n / all : 0.);
  };
  std::printf("polygon visits %llu\n", static_cast<unsigned long long>(jobs));
  report("fixed polygons", fast, polys);
  report("fixed lines", fixed, lines);
  report("lines staged in blocks", batched, lines);
  report("eligible as single lines", eligible, lines);
  report("equal W lines", equal, lines);
  report("W-buffered lines", w, lines);
  report("block dots excluding masks", direct_dots, dots);
}
