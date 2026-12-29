// SPDX-License-Identifier: GPL-3.0-or-later
// Link the normal core. Compile this translation unit with -fno-access-control.
// Compare each row with the original walker chosen by rewind on a fresh edge.
#include "core/nds.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <tuple>

using namespace ds;
using R = gpu::Renderer3D;
namespace {
u32 seed = 0x31909db0u;
u32 rnd(u32 limit) {
  seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
  return seed % limit;
}
template<class E> auto fixed(const E& e, int) -> decltype(e.fixed_sides) { return e.fixed_sides; }
template<class E> bool fixed(const E&, long) { return false; }
template<class E> auto segments(const E& e, int) -> decltype(e.segments) { return e.segments; }
template<class E> bool segments(const E&, long) { return false; }
bool same(const R::LineSpan& a, const R::LineSpan& b) {
  const auto fields = [](const R::LineSpan& v) {
    return std::tie(v.xstart, v.xend, v.wl, v.wr, v.zl, v.zr, v.l_len, v.r_len, v.l_cov,
                    v.r_cov, v.xa, v.xb, v.yedge, v.l_fill, v.r_fill, v.wf_skip);
  };
  return fields(a) == fields(b) && std::equal(a.al, a.al + 5, b.al) && std::equal(a.ar, a.ar + 5, b.ar);
}
void print(const R::LineSpan& l) {
  std::fprintf(stderr, "x %d-%d clip %d-%d w %d/%d z %d/%d len %d/%d cov %x/%x flags %d/%d/%d/%d\n",
               l.xstart, l.xend, l.xa, l.xb, l.wl, l.wr, l.zl, l.zr, l.l_len, l.r_len,
               static_cast<u32>(l.l_cov), static_cast<u32>(l.r_cov), l.yedge, l.l_fill, l.r_fill, l.wf_skip);
  for (int i = 0; i < 5; ++i) std::fprintf(stderr, "(%d %d) ", l.al[i], l.ar[i]);
  std::fputc('\n', stderr);
}
// At y=9 the left numerator is 4,831,828,992 before reducing to
// 32 bits. On the same row the right denominator is zero. Choosing
// S from 0 to 512 on the left makes the projected factor observable.
template<class G> bool wrapped(R& r, G& gx) {
  gpu::Polygon p{};
  p.nverts = 4; p.facing = true; p.vbot = 2; p.ybot = 17;
  constexpr s32 x[4] = {10, 4, 32, 29}, y[4] = {0, 17, 17, 1};
  constexpr s32 w[4] = {2097149, 2097151, 1, 0}, z[4] = {0xffffff, 0, 0xabcdef, 0};
  constexpr s16 s[4] = {0, 512, 30000, -30000};
  for (u32 i = 0; i < 4; ++i) {
    p.vtx[i] = static_cast<u16>(i);
    p.w[i] = w[i]; p.z[i] = z[i];
    auto& v = gx.vram_[i];
    v = {};
    v.sx = x[i]; v.sy = y[i]; v.tex[0] = s[i];
  }
  R::Edge ref{}, opt{};
  ref.sh.dispcnt = opt.sh.dispcnt = 16;
  ref.sh.always_fill = opt.sh.always_fill = true;
  ref.poly = &p;
  r.rewind_edge(ref);
  r.init_edges(opt, p);
  if (std::getenv("DS_LAB_REQUIRE_FIXED") && !fixed(opt, 0)) return false;
  for (s32 n = 0; n < 17; ++n) {
    r.precompute_lines(ref, n, n + 1);
    const auto line = r.lines_[0];
    r.precompute_lines(opt, n, n + 1);
    auto& test = r.lines_[0];
    if (n == 9 && std::getenv("DS_LAB_WRAP_FAULT")) test.al[3] = 271;
    if (!same(line, test) || (n == 9 && (line.al[3] != 30 || line.ar[3] != -30000))) {
      std::fprintf(stderr, "wrapped edge y=%d\n", n);
      print(line); print(test);
      return false;
    }
  }
  return true;
}
}

int main(int argc, char** argv) {
  auto nds = std::make_unique<NDS>();
  auto& gx = nds->gpu3d;
  gx.set_ahead(false);
  auto& r = gx.renderer();
  r.gx_ = &gx;
  if (!wrapped(r, gx)) return 2;
  // Leave the reference on its default Slope objects. Reuse one
  // candidate across trials to force changes of active union member.
  R::Edge old{}, candidate{};
  const int count = argc > 1 ? std::atoi(argv[1]) : 12500;
  if (argc > 2 || count < 1 || count > 1000000) return 2;
  const bool fault = std::getenv("DS_LAB_SEGMENT_FAULT");
  unsigned rows = 0, normal = 0, fast = 0, linear = 0, recycles = 0, previous = 0, overlaps = 0, wbuf = 0, single = 0;
  for (int i = 0; i < count; ++i) {
    const u32 entry = seed;
    gpu::Polygon p{};
    // Alternate equal and unequal W, 45-degree edges, clipping,
    // flat rows, malformed bounds and fallback-only shadow masks.
    const u32 kind = i % 20;
    const bool rectangle = kind < 6;
    p.nverts = rectangle ? 4 : kind == 16 ? 2 : 3 + rnd(8);
    const u32 first = rnd(p.nverts), step = rnd(2) ? 1 : p.nverts - 1;
    p.facing = rnd(2);
    p.ytop = kind == 6 ? 0 : rnd(192);
    p.ybot = p.ytop + 1 + rnd(192 - p.ytop);
    if (kind == 17) p.ybot = p.ytop;
    if ((i & 64) || (kind == 18 && (i & 32))) p.wbuffer = true;
    if (kind == 1 && p.wbuffer) p.ybot = p.ytop + 1;
    if (kind == 19) p.shadow_mask = true;
    const u32 w = kind == 1 ? rnd(2) : rnd(1 << 14) * 128 + rnd(2);
    const bool aligned = kind == 0 || kind == 1 || kind == 7 || kind == 10 || kind == 11;
    const s32 cap = kind % 2 && p.ybot > p.ytop + 1 ? 1 : 0;
    const s32 x0 = rnd(2) ? 1 : 0, x1 = rnd(2) ? 254 : 255;
    const u32 stop = rectangle ? 2 : 1 + rnd(p.nverts - 1);
    for (u32 j = 0; j < p.nverts; ++j) {
      const u32 k = (first + step * j) % p.nverts;
      auto& v = gx.vram_[j];
      p.vtx[k] = static_cast<u16>(j);
      v.sx = rnd(512);
      v.sy = p.ytop + rnd(p.ybot - p.ytop + 1);
      if (rectangle) {
        v.sx = j < 2 ? x0 : x1;
        v.sy = j == 3 ? p.ytop + cap : p.ybot;
        if (kind == 5) v.sx += static_cast<s32>(rnd(3)) - 1;
        if (kind == 1 && p.wbuffer) {
          const s32 far[] = { 3, 0, 254, 251 };
          v.sx = far[j];
        }
      } else if (kind == 8) {
        v.sx = rnd(2) ? 0 : 511;
      } else if (kind == 9) {
        v.sx = 255 + (static_cast<s32>(rnd(2)) ? -1 : 1) * (j == 0 ? 0 : j == stop ? p.ybot - p.ytop : v.sy - p.ytop);
      } else if (kind == 10) {
        v.sx = 0;
      } else if (kind == 11) {
        v.sx = 255;
      }
      if (kind == 6) v.sy = 255;
      if (kind == 14) v.sy = rnd(256);
      if (!j) { p.vtop = k; v.sy = p.ytop; }
      if (j == stop) { p.vbot = k; v.sy = p.ybot; }
      if (j == 1 && kind == 18 && !(i & 32)) p.z[k] = 1 << 24;
      else p.z[k] = rnd(3) ? rnd(1 << 24) : (rnd(2) ? 0 : 0xffffff);
      p.w[k] = aligned ? w : kind == 12 ? rnd(2) : kind == 13 ? 2097151 - rnd(3) : rnd(1 << 21);
      for (int lane = 0; lane < 3; ++lane) v.fcol[lane] = rnd(512);
      for (int lane = 0; lane < 2; ++lane) v.tex[lane] = rnd(2) ? static_cast<s16>(rnd(65536)) : (rnd(2) ? -32768 : 32767);
    }
    if (kind == 1 || kind == 2 || kind == 3) p.facing = step == 1;
    if (kind == 4 && (i & 32)) p.vbot = p.vtop;
    if (kind == 15 && (i & 32)) { gx.vram_[0].fcol[1] = 1048575; p.wbuffer = true; }
    const u32 bits = rnd(8);
    old.sh.dispcnt = candidate.sh.dispcnt = (bits & 1) ? 16 : 0;
    old.sh.wireframe = candidate.sh.wireframe = (bits & 2) != 0;
    old.sh.always_fill = candidate.sh.always_fill = bits != 0;
    old.poly = &p;
    r.rewind_edge(old);
    r.init_edges(candidate, p);
    const bool is_fixed = fixed(candidate, 0), uses_segments = segments(candidate, 0);
    const u32 mode = is_fixed ? 2 : uses_segments;
    recycles += previous != mode;
    previous = mode;
    if (uses_segments && (p.shadow_mask || p.ybot == p.ytop || p.vbot == p.vtop ||
        (kind == 18 && !(i & 32)) || (kind == 15 && (i & 32)))) {
      std::fprintf(stderr, "unexpected fast path in trial %d\n", i);
      return 1;
    }
    const s32 last = std::max(p.ytop + 1, p.ybot);
    // Replay the full height, seed in the middle, revisit the top
    // two rows, then jump over gaps as a worker can between bins.
    for (int pass = 0; pass < 4; ++pass) {
      s32 y = pass == 0 ? p.ytop : pass == 1 ? p.ytop + rnd(last - p.ytop) : p.ytop;
      if (pass) for (auto* q : { &old, &candidate }) {
        r.rewind_edge(*q);
        if (y > p.ytop && !fixed(*q, 0)) {
          r.setup_left_edge(*q, y); r.setup_right_edge(*q, y);
        }
      }
      s32 end = pass == 2 ? std::min(last, y + 2) : last;
      while (y < end) {
        s32 z = std::min(end, y + static_cast<s32>(1 + rnd(R::CHUNK)));
        r.precompute_lines(old, y, z);
        const auto ref = r.lines_;
        r.precompute_lines(candidate, y, z);
        if (fault && aligned && uses_segments && !is_fixed && z - y > 1) ++r.lines_[1].ar[4];
        for (s32 n = y; n < z; ++n) {
          ++rows; normal += uses_segments && !is_fixed; fast += is_fixed; linear += aligned && uses_segments;
          overlaps += pass != 0;
          wbuf += p.wbuffer && uses_segments; single += kind == 1 && p.wbuffer && uses_segments;
          if (same(ref[n - y], r.lines_[n - y])) continue;
          std::fprintf(stderr, "trial %d seed 0x%08x type %u pass %d mode %u y %d n %u top %u bot %u facing %d\n",
                       i, entry, kind, pass, mode, n, p.nverts, p.vtop, p.vbot, p.facing);
          for (u32 j = 0; j < p.nverts; ++j) {
            auto& v = gx.vram_[p.vtx[j]];
            std::fprintf(stderr, "  %d,%d w=%d z=%d\n", v.sx, v.sy, p.w[j], p.z[j]);
          }
          print(ref[n - y]); print(r.lines_[n - y]);
          return 2;
        }
        y = z;
        if (pass == 3 && end - y > 2) {
          y += 1 + rnd(end - y - 1);
          for (auto* q : { &old, &candidate }) if (!fixed(*q, 0)) {
            r.setup_left_edge(*q, y); r.setup_right_edge(*q, y);
          }
        }
      }
    }
  }
  std::printf("%d cases %u rows (%u ordinary segment, %u fixed, %u equal-W, %u repeated, "
              "%u route changes, %u W-buffer, %u W=0/1 height one)\n",
              count, rows, normal, fast, linear, overlaps, recycles, wbuf, single);
  if (fault || std::getenv("DS_LAB_WRAP_FAULT")) {
    std::fprintf(stderr, "No injected fault was detected. Check the case count and enabled paths.\n");
    return 3;
  }
  if (std::getenv("DS_LAB_REQUIRE_SEGMENTS") &&
      !(normal && linear && overlaps && wbuf && single && recycles)) return 1;
  return 0;
}
