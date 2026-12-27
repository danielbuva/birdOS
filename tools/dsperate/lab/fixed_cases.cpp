// SPDX-License-Identifier: GPL-3.0-or-later
// Test translation unit only: compile with -fno-access-control. Link the
// normal core. Compare all line fields to its original mutable walker.
#include "core/nds.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <tuple>

using namespace ds;
using R = gpu::Renderer3D;
namespace {
struct Point { s32 x, y; };
struct Shape { u32 n, top, bottom; Point p[4]; };
// Start at the top, walking along the left. Rotate and reverse below.
constexpr Shape shapes[] = {
    {4, 0, 2, {{20, 10}, {18, 19}, {45, 19}, {44, 10}}},
    {4, 0, 2, {{20, 10}, {18, 19}, {45, 19}, {44, 11}}},
    {4, 0, 2, {{20, 59}, {18, 78}, {45, 78}, {44, 66}}},
    {4, 3, 2, {{20, 10}, {18, 19}, {45, 19}, {44, 10}}},
    {3, 0, 2, {{53, 31}, {50, 39}, {53, 39}}},
    {3, 0, 1, {{0, 0}, {6, 9}, {12, 0}}},
    {3, 2, 1, {{0, 0}, {6, 9}, {12, 0}}},
    {3, 0, 1, {{0, 0}, {6, 9}, {12, 1}}},
    {3, 0, 1, {{0, 0}, {6, 13}, {12, 5}}},
    {4, 0, 2, {{0, 0}, {191, 192}, {255, 192}, {255, 0}}},
    {4, 0, 2, {{0, 191}, {0, 192}, {1, 192}, {1, 191}}},
    {4, 0, 2, {{20, 10}, {18, 19}, {45, 19}, {44, 11}}},
    {4, 0, 1, {{20, 10}, {44, 10}, {37, 10}, {18, 10}}}, // reuse as flat
    {4, 0, 2, {{20, 10}, {18, 19}, {45, 19}, {44, 11}}},
    {4, 0, 1, {{15, 10}, {34, 18}, {12, 18}, {39, 10}}}, // crossed
    {4, 0, 1, {{20, 10}, {44, 10}, {37, 10}, {18, 10}}},
    {4, 0, 2, {{20, 10}, {11, 19}, {45, 19}, {44, 11}}}, // 45 degrees
    {4, 0, 2, {{20, 10}, {18, 19}, {45, 19}, {44, 13}}},
};
constexpr s32 weights[][4] = {
    {3, 257, 1025, 2}, {0, 2, 3, 1}, {128, 4095, 1026, 128},
    {2097151, 2097150, 2097149, 2097148}, {4096, 4096, 4096, 4096},
};

// A control built through an earlier patch has no fixed_sides member.
template<class E> auto active(const E& e, int) -> decltype(e.fixed_sides) { return e.fixed_sides; }
template<class E> bool active(const E&, long) { return false; }
bool fixed(const R::Edge& e) { return active(e, 0); }

bool same(const R::LineSpan& a, const R::LineSpan& b) {
  const auto fields = [](const R::LineSpan& v) {
    return std::tie(v.xstart, v.xend, v.wl, v.wr, v.zl, v.zr, v.l_len, v.r_len,
                    v.l_cov, v.r_cov, v.xa, v.xb, v.yedge, v.l_fill, v.r_fill, v.wf_skip);
  };
  return fields(a) == fields(b) && std::equal(a.al, a.al + 5, b.al) && std::equal(a.ar, a.ar + 5, b.ar);
}
} // namespace

int main() {
  auto nds = std::make_unique<NDS>();
  auto& gx = nds->gpu3d;
  gx.set_ahead(false);
  auto& r = gx.renderer();
  r.gx_ = &gx;
  R::Edge old{}, candidate{};
  const bool fault = std::getenv("DS_LAB_EDGE_FAULT") != nullptr;
  unsigned cases = 0, lines = 0, triangles = 0, caps = 0, slants = 0;
  for (const auto& ws : weights) for (u32 flags = 0; flags < 4; ++flags) {
    for (u32 reverse = 0; reverse < 2; ++reverse) for (u32 turn = 0; turn < 4; ++turn) {
      for (const Shape& s : shapes) for (int change = 0; change <= 5; ++change) {
        if (turn >= s.n || (change && (&s != &shapes[0] && &s != &shapes[1]))) continue;
        ++cases;
        const auto at = [&](u32 k) { return (turn + (reverse ? s.n - k : k)) % s.n; };
        gpu::Polygon p{};
        p.nverts = s.n; p.facing = !reverse;
        p.vtop = at(s.top); p.vbot = at(s.bottom);
        p.ytop = s.p[s.top].y; p.ybot = s.p[s.bottom].y;
        for (u32 k = 0; k < s.n; ++k) {
          auto& v = gx.vram_[k];
          v.sx = s.p[k].x; v.sy = s.p[k].y;
          v.tex[0] = k & 1 ? -32768 : 32767;
          v.tex[1] = k & 2 ? 32767 : -32768;
          for (u32 c = 0; c < 3; ++c) v.fcol[c] = (k * 193 + c * 305) & 511;
          p.vtx[at(k)] = static_cast<u16>(k);
          p.w[at(k)] = k + 1 == s.n ? ws[3] : ws[k];
          p.z[at(k)] = (k ^ flags) & 1 ? 0xfffffe : 123;
        }
        if (change == 1) p.vbot = p.vtop; // in-range index contradicting ybot
        if (change == 2) p.z[p.vtop] = 1 << 24;
        if (change == 3) p.w[p.vtop] = 1 << 21;
        p.wbuffer = change == 4;
        p.shadow_mask = change == 5;
        old.sh.dispcnt = candidate.sh.dispcnt = flags & 1 ? 16 : 0;
        old.sh.wireframe = candidate.sh.wireframe = (flags & 2) != 0;
        old.sh.always_fill = candidate.sh.always_fill = flags != 0;
        // A zero-initialized edge never classified by init_edges always
        // takes the ordinary rewind/setup/step route, even in a fast build.
        old.poly = &p;
        r.rewind_edge(old);
        r.init_edges(candidate, p);
        const bool fast = fixed(candidate);
        if (fast && (change || p.ytop == p.ybot)) {
          std::fprintf(stderr, "unexpected fast path in case %u\n", cases);
          return 1;
        }
        if (fast) {
          triangles += s.n == 3;
          caps += candidate.vcr->sy == p.ytop + 1;
          slants += candidate.vcr->sy > p.ytop + 1;
        }
        const s32 end = std::max(p.ytop + 1, p.ybot);
        // Whole run, a re-entry partway down, then the top again in
        // one-row chunks. The same two edge slots survive every case.
        for (int pass = 0; pass < 3; ++pass) {
          s32 start = pass == 1 ? std::min(end - 1, p.ytop + 3) : p.ytop;
          if (pass) for (auto* e : {&old, &candidate}) {
            r.rewind_edge(*e);
            if (!fixed(*e) && start > p.ytop) {
              r.setup_left_edge(*e, start); r.setup_right_edge(*e, start);
            }
          }
          while (start < end) {
            const s32 stop = std::min(end, start + (pass == 2 ? 1 : R::CHUNK));
            r.precompute_lines(old, start, stop);
            const auto reference = r.lines_;
            r.precompute_lines(candidate, start, stop);
            if (fault && fast && candidate.vcr->sy > start) ++r.lines_[0].r_cov;
            for (s32 y = start; y < stop; ++y) {
              ++lines;
              const auto j = static_cast<u32>(y - start);
              if (!same(reference[j], r.lines_[j])) {
                std::fprintf(stderr, "line mismatch case %u pass %d y %d\n", cases, pass, y);
                return 2;
              }
            }
            start = stop;
          }
        }
      }
    }
  }
  std::printf("matched %u polygons %u lines, fixed triangles %u caps %u slants %u\n",
              cases, lines, triangles, caps, slants);
  return fault ? 3 : 0;
}
