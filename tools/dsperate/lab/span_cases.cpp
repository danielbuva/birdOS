// SPDX-License-Identifier: GPL-3.0-or-later
// Compare depth hits and all live interpolants before texture lookup.
#include "core/nds.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <tuple>

using namespace ds;
using R = gpu::Renderer3D;
namespace {
u32 state = 1373053;
u32 rnd(u32 n) {
  state ^= state << 13;
  state ^= state >> 17;
  state ^= state << 5;
  return state % n;
}

// A control compiled through an earlier patch has no block entry point.
template<class T>
auto stage(T& r, R::Edge& e, s32 y0, s32 y1, int) -> decltype(r.stage_spans(e, y0, y1)) {
  return r.stage_spans(e, y0, y1);
}
template<class T>
auto stage(T& r, R::Edge& e, s32 y0, s32 y1, long) -> decltype(r.stage_short(e, y0, y1)) {
  return r.stage_short(e, y0, y1);
}
s32 stage(R&, R::Edge&, s32 y0, s32, ...) { return y0; }

template<class T>
auto has_runs(T*, int) -> decltype(&T::stage_spans, bool{}) { return true; }
bool has_runs(...) { return false; }

auto job(const R::SpanJob& j) {
  // Offsets can differ when depth rejects the right end of a span.
  return std::tie(j.y, j.ca, j.cb, j.xdraw, j.lim0, j.lim1, j.lim2,
                  j.l_cov, j.r_cov, j.yedge, j.l_fill, j.r_fill, j.wf_skip);
}
auto values(const R::SpanBuf& s, u32 i) {
  return std::tie(s.z[i], s.vr[i], s.vg[i], s.vb[i], s.sc[i], s.tc[i]);
}

#if DSPERATE_NEON && defined(__aarch64__)
bool flush_test(R& r) {
  gpu::Polygon p{};
  R::Edge e{};
  e.poly = &p;
  auto& sh = e.sh;
  u32 texels[64]{};
  for (u32 i = 0; i < 64; ++i) texels[i] = (i * 17) | ((i % 5 ? 31u : 0u) << 16);
  sh.width = sh.height = 8;
  sh.texels = texels; sh.fmt = 4;
  sh.vec = sh.opaque = sh.textured = sh.srep = sh.trep = true;
  sh.polyalpha = 31; sh.dispcnt = 17;
  sh.gather4 = r.select_gather4(sh);
  sh.resolve = r.select_resolve(sh);
  constexpr s32 y0 = R::RING - 2;
  constexpr int widths[] = {255, 256, 127, 129, 1, 16};
  static_assert(R::CHUNK >= 6);
  for (int i = 0; i < 6; ++i) {
    auto& ls = r.lines_[i];
    ls = {};
    ls.wl = 123; ls.wr = 456; ls.zl = 1234; ls.zr = 123456;
    ls.xb = 256; ls.xend = 255; ls.xa = ls.xstart = 256 - widths[i];
    ls.l_len = ls.r_len = 1; ls.l_fill = ls.r_fill = true;
    ls.l_cov = 13; ls.r_cov = 23;
    for (int j = 0; j < 5; ++j) {
      ls.al[j] = 151 + i * 3; ls.ar[j] = 321 - j * 13;
    }
  }
  auto run = [&](bool block) {
    r.depth_.fill(0xffffff); r.attr_.fill(0); r.color_.fill(0);
    r.spanbuf_ = {}; r.batch_px_ = r.njobs_ = 0;
    const s32 start = block ? stage(r, e, y0, y0 + 6, 0) : y0;
    r.flush_batch(sh);
    for (s32 y = start; y < y0 + 6; ++y) {
      r.stage_line(e, y, r.lines_[y-y0]);
      r.flush_batch(sh);
    }
  };
  // Resolve the same six rows individually, then in a single polygon.
  // The block must flush after both a 511-dot and a 256-dot batch.
  run(false);
  const auto z = r.depth_, attr = r.attr_, color = r.color_;
  if (std::all_of(color.begin(), color.end(), [](u32 c) { return c == 0; })) return false;
  run(true);
  return z == r.depth_ && attr == r.attr_ && color == r.color_;
}
#endif
}

int main() {
  auto nds = std::make_unique<NDS>();
  nds->gpu3d.set_ahead(false);
  auto& r = nds->gpu3d.renderer();
  gpu::Polygon p{};
  R::Edge e{};
  e.poly = &p;
  auto& sh = e.sh;
  sh.vec = sh.textured = true;
  r.spanbuf_ = {};
#if DSPERATE_NEON && defined(__aarch64__)
  if (!flush_test(r)) {
    std::fprintf(stderr, "different output across a batch boundary\n");
    return 1;
  }
  // Equal W can select a truncated 16.16 step. At x=3 the integer
  // factor is 127, so S is 254. Exact division would give 256 and
  // select the next texel. This uses ground truth independent of job().
  auto& test = r.lines_[0];
  test = {};
  test.wl = test.wr = 4097; test.xend = 5; test.xb = 6; test.ar[3] = 512;
  test.l_fill = test.r_fill = true; test.l_len = test.r_len = 1;
  r.depth_.fill(1);
  if (!stage(r, e, 0, 1, 0)) r.stage_line(e, 0, test);
  if (r.njobs_ != 1 || r.spanbuf_.sc[3] != 254) {
    std::fprintf(stderr, "wrong equal-W coordinate, expected 254 and got %d\n", r.spanbuf_.sc[3]);
    return 1;
  }
  // At offset 1, S = floor(256 * wl / (wl + wr)). Choose one
  // example on each side of the reciprocal estimate, plus a near-
  // integer case and a numerator above the signed 32-bit limit.
  auto check = [&](int width, int wl, int wr, int x, int want) {
    r.batch_px_ = r.njobs_ = 0;
    test.wl = wl; test.wr = wr; test.xend = width - 1; test.xb = width;
    test.ar[3] = 256;
    r.spanbuf_.sc[x] = -1;
    if (!stage(r, e, 0, 1, 0)) {
      if (has_runs(&r, 0)) {
        std::fprintf(stderr, "missed span path for width %d W %d/%d\n", width, wl, wr);
        return false;
      }
      r.stage_line(e, 0, test);
    }
    if (r.njobs_ == 1 && r.spanbuf_.sc[x] == want) return true;
    std::fprintf(stderr, "width %d W %d/%d x %d expected S=%d got %d\n",
                 width, wl, wr, x, want, r.spanbuf_.sc[x]);
    return false;
  };
  if (!check(2, 120, 1, 1, 253) || !check(2, 1, 3, 1, 64) ||
      !check(4, 1023, 1, 3, 255) || !check(2, 65535, 1, 1, 255) ||
      !check(256, 65535, 65533, 255, 255))
    return 1;
  // Put a single hit behind a rejected prefix. In an 18-dot row
  // x=9 produces S=254 at W=4097 and S=256 at W=4096. The former
  // truncates its 16.16 step before it skips the nine hidden dots.
  r.depth_.fill(0);
  r.attr_.fill(0);
  for (s32 n = 2; n <= 256; ++n) {
    const s32 x = n / 2;
    test.xb = n; test.xend = n - 1; test.ar[3] = 512;
    const u32 lane = R::row_of(0) + 1 + x;
    r.depth_[lane] = 1;
    for (s32 w : {1, 4096, 4097, 65535}) {
      r.njobs_ = r.batch_px_ = 0;
      test.wl = test.wr = w;
      std::fill_n(r.spanbuf_.sc, n, -1);
      if (!stage(r, e, 0, 1, 0)) r.stage_line(e, 0, test);
      const auto& j = r.jobs_[0];
      if (r.njobs_ != 1 || j.ca != x || j.cb != x + 1 || j.off >= R::BATCH_CAP) {
        std::fprintf(stderr, "wrong interval behind %d hidden dots, width %d W=%d\n", x, n, w);
        return 1;
      }
      const s32 want = (w & 127) ? 2 * ((x * ((1 << 24) / n)) >> 16) : 512 * x / n;
      const s32 got = r.spanbuf_.sc[j.off];
      if (got != want) {
        std::fprintf(stderr, "after %d hidden dots, width %d W=%d expected S=%d got %d\n", x, n, w, want, got);
        return 1;
      }
    }
    r.depth_[lane] = 0;
  }
#endif
  unsigned lines = 0, fast = 0, hits = 0, under = 0, empty = 0;
  const bool fault = std::getenv("DS_LAB_SPAN_FAULT") != nullptr;
  for (unsigned trial = 0; trial < 32768; ++trial) {
    sh.dispcnt = (trial & 256) ? 16 : 0;
    sh.mode = (trial >> 9) & 1;
    sh.rgb_constant = (trial & 1024) != 0;
    sh.attrs_constant = sh.rgb_constant && (trial & 2048);
    const s32 y0 = trial % 3 ? rnd(192 - R::CHUNK + 1) : R::RING - 2;
    s32 rows = 0;
    u32 total = 0;
    // Stay below the flush threshold until the last line. It may
    // fill the slack all the way up to 255 + 256 dots.
    for (; rows < R::CHUNK && total < R::BATCH_PX; ++rows) {
      const s32 y = y0 + rows;
      const s32 n = !rows ? 1 + (trial & 255) : (rows == 1 && total == 255 ? 256 : 1 + rnd(22));
      total += n;
      auto& ls = r.lines_[rows];
      const s32 x0 = trial % 3 ? rnd(257 - n) : 256 - n;
      ls.xstart = ls.xa = x0; ls.xb = x0 + n; ls.xend = ls.xb - 1;
      ls.l_len = 1 + rnd(n); ls.r_len = 1 + rnd(n);
      ls.l_cov = rnd(32); ls.r_cov = rnd(32);
      ls.l_fill = rnd(2); ls.r_fill = rnd(2); ls.wf_skip = false;
      ls.yedge = rnd(3) * 4;
      ls.wl = 1 + rnd(65535); ls.wr = 1 + rnd(65535);
      switch ((trial / 11) % 9) {
        case 0: ls.wl = 1; ls.wr = 65535; break;
        case 1: ls.wl = 65472; ls.wr = 1; break;
        case 2: ls.wr = ls.wl; break;
        case 3: ls.wl = ls.wr = 4096; break;
        case 4: ls.wl = 65536; break;
        default: break;
      }
      ls.zl = rnd(1u << 24);
      ls.zr = (trial & 7) ? rnd(1u << 24) : ls.zl;
      for (int k = 0; k < 5; ++k) {
        const auto value = [k]() -> s32 {
          return k < 3 ? static_cast<s32>(rnd(512)) : static_cast<s16>(rnd(65536));
        };
        ls.al[k] = value();
        ls.ar[k] = (k < 3 ? sh.rgb_constant : sh.attrs_constant) ? ls.al[k] : value();
      }
      for (s32 i = 0; i < n; ++i) {
        const u32 at = R::row_of(y) + 1 + x0 + i;
        for (u32 layer : {0u, static_cast<u32>(R::RSIZE)}) {
          const u32 a = at + layer;
          r.attr_[a] = rnd(2) * 0x400000 + rnd(32);
          r.depth_[a] = trial % 13 == 0 ? 0 : !(trial & 7) ? ls.zl : rnd(1u << 24);
        }
      }
    }
    const s32 y1 = y0 + rows;
    lines += rows;
    r.batch_px_ = r.njobs_ = 0;
    for (s32 y = y0; y < y1; ++y) r.stage_line(e, y, r.lines_[y-y0]);
    const auto expected = r.spanbuf_;
    const auto count = r.njobs_;
    empty += rows - count;
    const auto old = r.jobs_;
    r.spanbuf_ = {};
    r.batch_px_ = r.njobs_ = 0;
    const s32 stop = stage(r, e, y0, y1, 0);
    fast += stop - y0;
    for (s32 y = stop; y < y1; ++y) r.stage_line(e, y, r.lines_[y-y0]);
    if (count != r.njobs_) {
      std::fprintf(stderr, "job count differs in batch %u\n", trial);
      return 1;
    }
    for (u32 j = 0; j < count; ++j) {
      const auto& now = r.jobs_[j];
      if (job(now) != job(old[j]) || now.off + now.cb - now.ca > r.batch_px_) {
        std::fprintf(stderr, "bounds differ in batch %u job %u\n", trial, j);
        return 1;
      }
      for (s32 k = 0; k < now.cb - now.ca; ++k) {
        const u32 i = old[j].off + k, t = now.off + k;
        const u8 pass = expected.pass[i];
        if (fault && now.y < stop && pass == 2) r.spanbuf_.sc[t] ^= 16;
        if (r.spanbuf_.pass[t] != pass || (pass && values(expected, i) != values(r.spanbuf_, t))) {
          std::fprintf(stderr, "lane differs in batch %u job %u x %d pass %u\n", trial, j, now.ca+k, pass);
          return 2;
        }
        hits += pass != 0; under += pass == 2;
      }
    }
  }
  std::printf("matched %u lines, %u direct, %u hidden, %u hits, %u underneath\n",
              lines, fast, empty, hits, under);
  return fault ? 3 : 0;
}
