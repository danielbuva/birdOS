// SPDX-License-Identifier: GPL-3.0-or-later
// AArch64 span and resolve check. Compile this file with -fno-access-control
// and the same feature definitions as the core. Leave DS_PROFILE and
// DS_3D_NARROW unset. DS_LAB_TAIL_FAULT drops shadow top hits and must fail.
#include "core/nds.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>

#if DSPERATE_NEON && defined(__aarch64__) && !defined(DS_NO_SPAN_RUNS) && !defined(DS_NO_OPAQUE_ROWS)
using namespace ds;
using R = gpu::Renderer3D;
namespace {
constexpr s32 y = R::RING - 2;
constexpr u32 row = R::row_of(y) + 1;
static_assert(row + 256 == R::RSIZE - 1);

// The last ring row ends against the guard words. Make the spare lanes
// hits, including on rows with no live dots. Use integer division as the
// perspective oracle and an unscaled 64-bit product for Z.
template<class T>
bool spans(T& r) {
  gpu::Polygon poly{};
  R::Edge e{};
  e.poly = &poly;
  e.sh.vec = e.sh.textured = true;
  auto& ls = r.lines_[0];
  ls = {};
  ls.xb = 256;
  ls.xend = 255;
  ls.l_fill = ls.r_fill = true;
  ls.l_len = ls.r_len = 1;
  ls.ar[3] = 256;
  ls.al[4] = 32767;
  ls.ar[4] = -32768;
  unsigned rows = 0, lower = 0, empty = 0;
  for (s32 n = 1; n <= 256; ++n) for (int flags = 0; flags < 8; ++flags) {
    const bool aa = flags & 1, front = flags & 2, down = flags & 4;
    e.sh.dispcnt = aa ? 17 : 1;
    e.sh.mode = front ? 1 : 0;
    ls.xa = ls.xstart = 256 - n;
    ls.zl = down ? 0xffffff : 0;
    ls.zr = down ? 0 : 0xffffff;
    for (int pattern = 0; pattern < 5; ++pattern) {
      ++rows;
      // For the last pattern the extrapolated denominator is zero at
      // x=n+1 when that lane exists. The earlier live lanes must agree.
      ls.wl = pattern == 4 ? 1 : 65535;
      ls.wr = pattern == 4 ? n + 1 : 65533;
      // Both products exceed INT_MAX at the last hit. The reciprocal
      // estimate gives 256, but the signed remainder is -256.
      if (pattern == 3 && n == 256) { ls.wl = 65400; ls.wr = 1; }
      s32 z[256];
      u8 want[256]{};
      s32 lo = n, hi = 0;
      for (s32 x = 0; x < n + 7; ++x) {
        const u32 a = row + ls.xa + x, b = a + R::RSIZE;
        r.attr_[a] = r.attr_[b] = 0x11;
        r.depth_[a] = r.depth_[b] = 0x7fffffff;
        if (x >= n) continue;
        const u64 k = down ? n - x : x;
        z[x] = static_cast<s32>((k * 32767 * ((1u << 22) / n)) / 8192);
        // Negative stored depths are deliberate. Neither may be
        // interpreted as a large positive Z during a signed comparison.
        r.depth_[a] = 0xffffffffu;
        r.depth_[b] = 0x80000000u;
        if (pattern == 1) {
          r.depth_[a] = r.depth_[b] = static_cast<u32>(z[x]);
          // Opaque back, translucent back, no edge, translucent under.
          const u32 top[] = {0x11, 0x400011, 0, 1};
          r.attr_[a] = top[x & 3];
          if ((x & 3) == 3) r.attr_[b] = 0x400011;
          if (front && (x & 3) == 0) want[x] = 1;
          if (front && aa && (x & 3) == 1) want[x] = 2;
        } else if (pattern == 2 && x == n / 2) {
          r.depth_[aa ? b : a] = static_cast<u32>(z[x]) + 1;
          want[x] = aa ? 2 : 1;
        } else if (pattern == 4 || (pattern == 3 && (x == 0 || x == n-1))) {
          r.depth_[a] = static_cast<u32>(z[x]) + 1;
          want[x] = 1;
        }
        lower += want[x] == 2;
        if (want[x]) { lo = std::min(lo, x); hi = x + 1; }
      }
      r.njobs_ = r.batch_px_ = 0;
      const s32 stop = r.stage_spans(e, y, y+1);
      if (stop != y+1 || r.njobs_ != static_cast<u32>(hi != 0) ||
          r.batch_px_ != static_cast<u32>(hi)) {
        std::fprintf(stderr, "batch n=%d flags=%d pattern=%d stop=%d jobs=%u pixels=%u expected end=%d\n",
                     n, flags, pattern, stop, r.njobs_, r.batch_px_, hi);
        return false;
      }
      if (!hi) { ++empty; continue; }
      const auto& j = r.jobs_[0];
      if (j.ca != ls.xa + lo || j.cb != ls.xa + hi || j.off != static_cast<u32>(lo)) {
        std::fprintf(stderr, "bounds n=%d flags=%d pattern=%d\n", n, flags, pattern);
        return false;
      }
      const auto& sb = r.spanbuf_;
      for (s32 x = lo; x < hi; ++x) {
        const s32 d = x * ls.wl + (n-x) * ls.wr;
        const s32 s = static_cast<s32>((u64{256} * x * ls.wl) / d);
        const s32 t = 32767 - (65535 * s + 255) / 256;
        if (sb.pass[x] != want[x] || sb.z[x] != z[x] ||
            (want[x] && (sb.sc[x] != s || sb.tc[x] != t))) {
          std::fprintf(stderr, "lane n=%d flags=%d pattern=%d x=%d pass=%u/%u z=%d/%d st=%d,%d/%d,%d\n",
                       n, flags, pattern, x, unsigned(sb.pass[x]), unsigned(want[x]),
                       sb.z[x], z[x], sb.sc[x], sb.tc[x], s, t);
          return false;
        }
      }
    }
  }
  // These must stop before the first row. The two 16-bit inputs in
  // the third pair still give 65535 when the decremented values are ORed.
  for (auto w : {0, 65536, 65535, 4096, -1}) {
    ls.wl = w; ls.wr = w == 65535 ? 65534 : 4096;
    r.njobs_ = r.batch_px_ = 0;
    if (r.stage_spans(e, y, y+1) != y || r.njobs_ || r.batch_px_) {
      std::fprintf(stderr, "unexpected admission W=%d,%d\n", ls.wl, ls.wr);
      return false;
    }
  }
  ls.wl = 1; ls.wr = 2;
  for (s32 z : {-1, 0x1000000}) {
    ls.zl = z;
    if (r.stage_spans(e, y, y+1) != y || r.njobs_ || r.batch_px_) {
      std::fprintf(stderr, "unexpected admission Z=%d\n", z);
      return false;
    }
  }
  std::printf("%u spans, %u empty, %u lower hits\n", rows, empty, lower);
  return true;
}

struct Pixel { u32 c, z, a; };

// Exhaust all post-shading pass bytes, including a top hit that also
// carries the shadow stencil marker. Check both layers before and after
// the tail, near the physical end of both the ring and the batch.
bool tails(R& r) {
  const bool fault = std::getenv("DS_LAB_TAIL_FAULT") != nullptr;
  unsigned cases = 0;
  auto& sb = r.spanbuf_;
  for (int flags = 0; flags < 4; ++flags) {
    const bool aa = flags & 1, edge = flags & 2, push = aa && edge;
    R::Shade sh{};
    sh.vec = sh.opaque = sh.textured = true;
    sh.shadow = aa; sh.blendmode = aa ? 3 : 0;
    sh.polyattr = 0x12008010; sh.polyalpha = 31;
    sh.dispcnt = aa ? 17 : 1;
    sh.resolve = r.select_resolve(sh);
    for (s32 prefix : {0, 8}) for (s32 len = 1; len < 8; ++len) {
      R::SpanJob j{};
      j.y = y; j.ca = 255 - len - prefix; j.cb = 255;
      j.off = 255 + j.ca;
      j.lim0 = 1; j.lim1 = 255; j.lim2 = 256;
      j.l_fill = j.r_fill = true;
      j.yedge = edge ? 4 : 0;
      const u32 out = sh.polyattr | static_cast<u32>(j.yedge) | (push ? 31u << 8 : 0);
      const u32 bits = aa ? 2 : 1;
      for (u32 mask = 0; mask < (1u << (bits * len)); ++mask) {
        ++cases;
        Pixel ref[2][24];
        const s32 size = prefix + len;
        for (s32 x = -1; x < size + 7; ++x) {
          const u32 a = row + j.ca + x;
          for (u32 layer : {0u, 1u}) {
            const u32 b = a + layer * R::RSIZE;
            ref[layer][x+1] = {0x1f000000u + b, 0x00400000u + b, 0x22000000u + b};
            const Pixel& p = ref[layer][x+1];
            r.color_[b] = p.c; r.depth_[b] = p.z; r.attr_[b] = p.a;
          }
          const u32 i = j.off + x;
          sb.pass[i] = 1; // outside the live interval, force a write if a mask leaks
          sb.col[i] = 0x1f201000 + i;
          sb.z[i] = static_cast<s32>(0x230000 + i);
          if (x < 0 || x >= size) continue;
          const u8 values[] = {0, 1, 2, 5};
          const u8 pass = x < prefix ? 1 : values[(mask >> (bits * (x-prefix))) & (aa ? 3 : 1)];
          sb.pass[i] = fault && pass == 5 ? 0 : pass;
          if (!pass) continue;
          if (push && (pass & 1)) ref[1][x+1] = ref[0][x+1];
          ref[pass == 2][x+1] = {sb.col[i], static_cast<u32>(sb.z[i]), out};
        }
        (r.*sh.resolve)(sh, &j, 1);
        for (s32 x = -1; x < size + 7; ++x) for (u32 layer : {0u, 1u}) {
          const Pixel& p = ref[layer][x+1];
          const u32 b = row + j.ca + x + layer * R::RSIZE;
          if (r.color_[b] != p.c || r.depth_[b] != p.z || r.attr_[b] != p.a) {
            std::fprintf(stderr, "tail flags=%d prefix=%d len=%d mask=%x x=%d layer=%u\n",
                         flags, prefix, len, mask, x, layer);
            return false;
          }
        }
      }
    }
  }
  std::printf("%u tail masks and placements\n", cases);
  return true;
}
// The control through state-arrays predates the span entry point.
template<class T>
auto run(T& r, int) -> decltype(&T::stage_spans, int{}) {
  return spans(r) && tails(r) ? 0 : 1;
}
int run(R&, ...) { return 77; }
} // namespace

int main() {
  auto nds = std::make_unique<NDS>();
  nds->gpu3d.set_ahead(false);
  return run(nds->gpu3d.renderer(), 0);
}
#else
int main() { return 77; }
#endif
