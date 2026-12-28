// SPDX-License-Identifier: GPL-3.0-or-later
// Link the normal core. Compile just this driver with -fno-access-control.
// Compare individually shaded reference rows with one direct-palette batch.
#include "core/nds.h"
#include <algorithm>
#include <cstdio>
#include <cstring>
#include <iterator>
#include <memory>

using namespace ds;
using R = gpu::Renderer3D;

#if DSPERATE_NEON && defined(__aarch64__)
namespace {
template<class T>
auto runs(T& r, R::Edge& e, s32 lo, s32 hi, int) -> decltype(r.stage_spans(e, lo, hi)) {
  return r.stage_spans(e, lo, hi);
}
s32 runs(R&, R::Edge&, s32 lo, s32, ...) { return lo; }

constexpr s32 first_row = R::RING - 2; // First row in the last slot, next row in slot 0.
static_assert(R::CHUNK >= 4);
struct Shape { s32 count, width[4]; };
constexpr Shape shapes[] = {
  {3, {15, 17, 63}}, {3, {15, 17, 64}}, {3, {15, 17, 65}},
  {2, {255, 256}}, {4, {6, 7, 8, 9}}, {4, {16, 31, 17, 31}}
};
struct Ink { u32 mode, alpha, ref, alpha0, flags; };
// Include edge marking on its own (filled fringes without AA or blending).
constexpr Ink inks[] = {
  {0,31,30,31,24}, {0,31, 0, 0,24}, {0,30,29, 0,24}, {0, 1, 0,31,32},
  {0,30,30,31,24}, {0,31,31, 0,16}, {1,31,30, 0,16}, {1,30,29, 0,16},
  {1,30,30,31,32}, {3,31,30, 0,16}, {0,30,29,31, 8}, {0,30,29,31,32}
};
struct Size { s32 w, h; };
constexpr Size sizes[] = {{1024,1024}, {1024,8}, {8,1024}};

template<class A>
bool differs(const char* name, const A& a, const A& b) {
  const auto m = std::mismatch(a.begin(), a.end(), b.begin());
  if (m.first == a.end()) return false;
  std::fprintf(stderr, "%s[%td] reference %08x batch %08x\n", name, m.first-a.begin(),
               static_cast<u32>(*m.first), static_cast<u32>(*m.second));
  return true;
}

void prepare(R& a, R& b, const Shape& s, bool compact, bool solid, bool shadow, bool linear) {
  // Keep all unaddressed ring slots from the last case. Poison only the
  // batch scratch, including the pass bytes neighbouring real jobs.
  a.spanbuf_ = {};
  std::memset(&b.spanbuf_, 0xa5, sizeof b.spanbuf_);
  for (s32 r = 0; r < s.count; ++r) {
    auto& l = b.lines_[r];
    l = {};
    const s32 n = s.width[r];
    // The older control lacks the three stencil padding bytes. Keep its
    // last shadow group inside the row, with identical inputs on both cores.
    l.xstart = l.xa = shadow ? 0 : 256-n;
    l.xb = l.xa+n; l.xend = l.xb-1;
    l.l_len = compact ? n-2 : 1; l.r_len = compact ? n-1 : 1;
    l.l_fill = l.r_fill = true;
    l.l_cov = static_cast<s32>(0x803ff3ffu); // sentinel, maximal step
    l.r_cov = static_cast<s32>(0x8000101fu);
    l.yedge = r == 0 ? 4 : r+1 == s.count ? 8 : 0;
    l.wl = r & 1 ? 65535 : 1; l.wr = 65536-l.wl;
    if (r == 2 && !compact) { l.wl = 32767; l.wr = 32768; }
    if (compact && r == 3) l.wl = l.wr = linear ? 4096 : 4097;
    l.zl = 0x700000; l.zr = 0x900000;
    for (int k = 0; k < 3; ++k) {
      l.al[k] = 511; l.ar[k] = 123*k;
    }
    l.al[3] = r & 1 ? -32768 : 32767; l.ar[3] = -1-l.al[3];
    l.al[4] = r & 2 ? -32768 : 32767; l.ar[4] = -1-l.al[4];
    const s32 y = first_row+r;
    const u32 slot = (y+1) & (R::RING-1);
    a.prev_shadow_mask_[slot] = b.prev_shadow_mask_[slot] = true;
    for (s32 k = 0; k < n; ++k) {
      const u32 x = static_cast<u32>(l.xa+k), top = R::row_of(y)+1+x;
      a.stencil_[slot*256+x] = b.stencil_[slot*256+x] = 3;
      const bool dead = compact && (r == 2 || (r < 2 && (k < 2 || k >= n-3)));
      const bool gap = !solid && k && k+1 < n;
      for (u32 layer : {0u, 1u}) {
        const u32 i = top+layer*R::RSIZE;
        const bool fail = dead || (gap && (k%7 == 3 || (!layer && k%7 == 1)));
        a.depth_[i] = b.depth_[i] = fail ? 0 : 0xffffff;
        // Top ID zero suppresses its own translucent write at k=0.
        // The edge still admits an independent write underneath.
        const u32 same = k%5 == (layer ? 2 : 0) ? 0x00400000 : 0;
        const u32 fog = k & 1 ? 0 : 0x8000;
        a.attr_[i] = b.attr_[i] = 0x07001f11 | same | fog;
        a.color_[i] = b.color_[i] = layer && !(k%3) ? 0u : 0x1f013f3f;
      }
    }
  }
}
} // namespace
#endif

int main(int argc, char** argv) {
#if DSPERATE_NEON && defined(__aarch64__)
  const bool uv = argc == 2 && !std::strcmp(argv[1], "--fault=uv");
  const bool lower = argc == 2 && !std::strcmp(argv[1], "--fault=lower");
  const bool alpha = argc == 2 && !std::strcmp(argv[1], "--fault=alpha");
  const bool shadow = argc == 2 && !std::strcmp(argv[1], "--fault=shadow");
  if (argc != 1 && !(uv || lower || alpha || shadow)) return 2;
  gpu::RenderState state{};
  auto nds = std::make_unique<NDS>();
  nds->gpu3d.set_ahead(false);
  auto second = std::make_unique<R>(*nds);
  auto& a = nds->gpu3d.renderer();
  auto& b = *second;
  a.rs_ = b.rs_ = &state;
  u32 cases = 0, blocks = 0, resumed = 0, under = 0, gaps = 0, both = 0;
  for (u32 fmt : {2u, 3u}) for (auto size : sizes) {
    const u32 bytes = size.w*size.h / (fmt == 2 ? 4u : 2u);
    const u32 entries = fmt == 2 ? 4 : 16;
    // Keep allocations exact so ASan sees unwanted adjacent loads.
    auto tex = std::make_unique<u8[]>(bytes);
    auto pal = std::make_unique<u16[]>(entries);
    for (u32 i = 0; i < bytes; ++i) tex[i] = static_cast<u8>((i*73) ^ (i>>9) ^ (i>>16));
    tex[0] = 0; tex[bytes-1] = 255;
    for (u32 i = 0; i < entries; ++i) pal[i] = static_cast<u16>(i*0x3127);
    pal[0] = 0x83e0; pal[entries-1] = 0xfc1f;
    for (int wrap = 0; wrap < 9; ++wrap) for (int wb : {0,1})
    for (u32 shape = 0; shape < std::size(shapes); ++shape)
    for (u32 style = 0; style < std::size(inks); ++style, ++cases) {
      const auto& s = shapes[shape];
      const auto ink = inks[style];
      gpu::Polygon p{};
      R::Edge e{};
      e.poly = &p; p.wbuffer = wb;
      auto& sh = e.sh;
      sh.dispcnt = a.dispcnt_ = b.dispcnt_ = 1u | ink.flags;
      sh.mode = style & 1;
      sh.blendmode = ink.mode; sh.shadow = ink.mode == 3;
      sh.polyalpha = ink.alpha; sh.alpha_ref = ink.ref; sh.alpha0 = ink.alpha0;
      sh.polyattr = (sh.shadow ? 1u<<24 : 0u) | (sh.mode ? 0u : 0x10u) | (wb ? 0u : 0x8000u);
      sh.polyattr_z = !wb; sh.opaque = ink.alpha == 31;
      sh.textured = sh.always_fill = true;
      sh.fmt = fmt; sh.width = size.w; sh.height = size.h;
      sh.srep = wrap%3 != 0; sh.sflip = wrap%3 == 2;
      sh.trep = wrap/3 != 0; sh.tflip = wrap/3 == 2;
      sh.tex_ptr = tex.get(); sh.pal_ptr = pal.get();
      sh.gather4 = b.select_gather4(sh);
      if (!sh.gather4) return 2;
      prepare(a, b, s, shape == 5, style == 0 || style == 9, sh.shadow, style & 1);
      sh.vec = false;
      sh.resolve = a.select_resolve(sh);
      for (s32 r = 0; r < s.count; ++r) {
        a.stage_line(e, first_row+r, b.lines_[r]);
        a.flush_batch(sh);
      }
      const u32 at = R::row_of(first_row)+1+b.lines_[0].xa;
      if (!cases && a.color_[at] != 0x1f3f003f) return 2;
      if (cases == 2 && (a.color_[at] != 0x1f013f3f || a.color_[at+R::RSIZE] != 0x1e3f003f)) return 2;
      sh.vec = true;
      sh.resolve = b.select_resolve(sh);
      const s32 next = runs(b, e, first_row, first_row+s.count, 0);
      blocks += next != first_row;
      resumed += next != first_row && next != first_row+s.count;
      for (s32 y = next; y < first_row+s.count; ++y) b.stage_line(e, y, b.lines_[y-first_row]);
      if (b.njobs_ != static_cast<u32>(s.count - (shape == 5))) return 2;
      if (shape < 4 && b.batch_px_ != (shape == 3 ? 511u : 95u+shape)) return 2;
      for (u32 j = 0; j < b.njobs_; ++j) {
        const auto& job = b.jobs_[j];
        for (s32 k = 0; k < job.cb-job.ca; ++k) {
          const u8 pass = b.spanbuf_.pass[job.off+k];
          under += pass == 2; gaps += !pass; both += pass == 5;
        }
      }
      const u32 i = b.jobs_[0].off;
      if (uv && !cases) b.spanbuf_.sc[i] = b.spanbuf_.tc[i] = 0;
      if (lower && cases == 2) b.spanbuf_.pass[i] = 0;
      if (alpha && cases == 4) --sh.alpha_ref;
      if (shadow && shape == 4 && style == 9) b.spanbuf_.pass[i+1] = 0;
      b.flush_batch(sh);
      if (a.njobs_ || a.batch_px_ || b.njobs_ || b.batch_px_) return 2;
      if (differs("colour", a.color_, b.color_) || differs("depth", a.depth_, b.depth_) ||
          differs("attr", a.attr_, b.attr_) || differs("stencil", a.stencil_, b.stencil_) ||
          differs("shadow mask", a.prev_shadow_mask_, b.prev_shadow_mask_)) {
        std::fprintf(stderr, "case %u format %u %dx%d wrap %d W-buffer %d shape %u style %u\n",
                     cases, fmt, size.w, size.h, wrap, wb, shape, style);
        return 1;
      }
    }
  }
  std::printf("%u batches, %u block starts, %u mixed starts, %u lower, %u holes, %u shadow pairs\n",
              cases, blocks, resumed, under, gaps, both);
  return argc != 1 || !under || !gaps || !both || (blocks && !resumed) ? 2 : 0;
#else
  (void)argc; (void)argv;
  return 77;
#endif
}
