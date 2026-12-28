// SPDX-License-Identifier: GPL-3.0-or-later
// Link the normal core, compiling only this test with -fno-access-control.
// Compare the final colour, attributes and depth with the per-dot walk.
#include "core/nds.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <memory>

using namespace ds;
using R = gpu::Renderer3D;
#if DSPERATE_NEON
namespace {
u32 seed = 0x6b7fc412;
u32 next(u32 n) {
  seed ^= seed << 13;
  seed ^= seed >> 17;
  seed ^= seed << 5;
  return seed % n;
}
s32 coverage() {
  if (next(4)) return static_cast<s32>(next(32));
  // Include the 1023 sentinel and the largest step.
  const u32 start = next(8) ? next(1024) : 1023;
  return static_cast<s32>(0x80000000u | (start << 12) | next(1024));
}
template<class T>
void report(const char* what, const T& a, const T& b) {
  const auto it = std::mismatch(a.begin(), a.end(), b.begin());
  if (it.first != a.end())
    std::fprintf(stderr, "%s at %td, scalar %08x vector %08x\n", what, it.first - a.begin(), static_cast<u32>(*it.first), static_cast<u32>(*it.second));
}
}
#endif

int main(int argc, char** argv) {
#if DSPERATE_NEON
  const int cases = argc > 1 ? std::atoi(argv[1]) : 65536;
  if (argc > 2 || cases < 1 || cases > 1000000) return 2;
  const bool fault = std::getenv("DS_LAB_RESOLVE_FAULT");
  gpu::RenderState state{};
  auto nds = std::make_unique<NDS>();
  nds->gpu3d.set_ahead(false);
  auto& a = nds->gpu3d.renderer();
  auto second = std::make_unique<R>(*nds);
  auto& b = *second;
  a.rs_ = b.rs_ = &state;
  alignas(16) u16 palette[256];
  alignas(16) u8 tex[128];
  for (auto& t : tex) t = static_cast<u8>(next(256));
  for (auto& c : palette) c = static_cast<u16>(next(65536));
  for (auto& c : state.toon) c = static_cast<u16>(next(32768));
  a.expand_toon();
  b.expand_toon();
  gpu::Polygon p{};
  // Keep the previous contents of both rings between cases. Every
  // dot in the input interval gets matching initial layers. Writes
  // past the interval or into an adjacent row also fail the check.
  u32 top = 0, lower = 0, holes = 0, jobs = 0, shadow = 0, kill = 0;
  for (int i = 0; i < cases; ++i) {
    const u32 start = seed;
    const bool aa = next(2), blend = next(2);
    R::Edge edge{};
    edge.poly = &p;
    auto& sh = edge.sh;
    sh.dispcnt = a.dispcnt_ = b.dispcnt_ = (aa ? 16u : 0u) | (blend ? 8u : 0u) | 1u;
    sh.polyalpha = next(2) ? 31 : 1 + next(30);
    sh.polyattr = ((1 + next(63)) << 24) | (next(2) << 15) | (next(2) << 4);
    sh.polyattr_z = next(2);
    sh.mode = next(4);
    p.wbuffer = sh.mode == 3;
    sh.alpha_ref = next(2) ? 0 : next(32);
    sh.blendmode = next(2) ? 0 : next(4);
    sh.shadow = sh.blendmode == 3;
    sh.highlight = next(2);
    sh.toon = state.toon.data();
    const u32 formats[] = {0, 1, 2, 3, 4, 6, 7};
    sh.fmt = formats[next(7)];
    sh.textured = sh.fmt != 0;
    sh.alpha0 = next(2) ? 0 : 31;
    sh.width = sh.height = 8;
    sh.tex_ptr = tex;
    sh.pal_ptr = palette;
    sh.srep = next(2); sh.sflip = next(2);
    sh.trep = next(2); sh.tflip = next(2);
    sh.gather4 = b.select_gather4(sh);
    sh.always_fill = aa || (blend && sh.polyalpha < 31);
    sh.opaque = sh.polyalpha == 31 && ((sh.blendmode & 1) || (sh.fmt != 1 && sh.fmt != 6));
    const s32 y = next(192);
    const u32 row = R::row_of(y) + 1;
    R::LineSpan ls{};
    const s32 n = 1 + next(i % 8 == 7 ? 256 : i % 4 ? 16 : 8);
    const s32 x = i % 4 == 3 ? 256 - n : next(257 - n);
    ls.xa = ls.xstart = x;
    ls.xb = x + n; ls.xend = ls.xb - 1;
    ls.l_len = next(4) ? 1 : 1 + next(n);
    ls.r_len = next(4) ? 1 : 1 + next(n);
    ls.l_fill = sh.always_fill || next(2);
    ls.r_fill = sh.always_fill || next(2);
    ls.yedge = next(2) ? 0 : next(2) ? 4 : 8;
    ls.l_cov = coverage(); ls.r_cov = coverage();
    ls.wl = 1 + next(65535); ls.wr = 1 + next(65535);
    const s32 z = 8192 + next(0xff0000);
    ls.zl = z;
    ls.zr = next(2) ? z : z + static_cast<s32>(next(2049)) - 1024;
    for (int k = 0; k < 5; ++k) {
      ls.al[k] = k < 3 ? static_cast<s32>(next(512)) : static_cast<s16>(next(65536));
      ls.ar[k] = k < 3 ? static_cast<s32>(next(512)) : static_cast<s16>(next(65536));
    }
    const bool clear = !next(4);
    for (s32 k = x; k < x + n; ++k) {
      const u32 at = 256 * ((y + 1) & (R::RING - 1)) + k;
      a.stencil_[at] = b.stencil_[at] = static_cast<u8>(next(4));
      for (u32 j : {row + k, row + k + R::RSIZE}) {
        const u32 delta = next(2) ? next(2) : next(2049);
        a.depth_[j] = b.depth_[j] = clear ? 0xffffff : next(2) ? z + delta : z - delta;
        const u32 group = next(4) ? next(64) : sh.polyattr >> 24;
        const u32 trans = next(2) ? (0x40u | group) << 16 : 0;
        const u32 old = (group << 24) | trans | (next(2) << 15) | (next(32) << 8) | (next(2) << 4);
        a.attr_[j] = b.attr_[j] = old | (next(2) ? next(16) : 0);
        a.color_[j] = b.color_[j] = next(~0u) & 0x1f3f3f3fu;
      }
    }
    sh.vec = false;
    sh.resolve = a.select_resolve(sh);
    a.stage_line(edge, y, ls);
    a.flush_batch(sh);
    sh.vec = true;
    sh.resolve = b.select_resolve(sh);
    b.stage_line(edge, y, ls);
    if (b.njobs_) {
      ++jobs; shadow += sh.shadow; kill += sh.polyalpha <= sh.alpha_ref;
      const auto& j = b.jobs_[0];
      for (s32 k = 0; k < j.cb - j.ca; ++k) {
        const u32 pass = b.spanbuf_.pass[j.off + k];
        top += (pass & 1) != 0; lower += (pass & 2) != 0; holes += pass == 0;
        if (fault && (pass & 2)) b.spanbuf_.pass[j.off + k] = 0;
      }
    }
    b.flush_batch(sh);
    if (a.color_ != b.color_ || a.attr_ != b.attr_ || a.depth_ != b.depth_ ||
        a.stencil_ != b.stencil_ || a.prev_shadow_mask_ != b.prev_shadow_mask_) {
      std::fprintf(stderr, "case %d seed %08x x %d y %d width %d aa %d blend %d fmt %u mode %d shader %u alpha %u ref %u\n",
                   i, start, x, y, n, aa, blend, sh.fmt, sh.mode, sh.blendmode, sh.polyalpha, sh.alpha_ref);
      report("colour", a.color_, b.color_); report("depth", a.depth_, b.depth_); report("attr", a.attr_, b.attr_);
      report("stencil", a.stencil_, b.stencil_);
      report("mask", a.prev_shadow_mask_, b.prev_shadow_mask_);
      return 1;
    }
  }
  std::printf("%d cases, %u jobs, %u top, %u lower, %u gaps, %u shadow, %u below or at threshold\n",
              cases, jobs, top, lower, holes, shadow, kill);
  return fault || !top || !lower || !holes || !shadow || !kill ? 2 : 0;
#else
  (void)argc; (void)argv;
  std::puts("NEON required for resolve comparison");
  return 77;
#endif
}
