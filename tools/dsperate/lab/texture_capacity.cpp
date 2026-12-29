// SPDX-License-Identifier: GPL-3.0-or-later
// Link the normal core. Compile this test with -fno-access-control and
// the core's switch flags, including DS_NO_PACKED5 when applicable.
// Negative controls: --fault=overlap|equal|grid|fallback|packed|limit
#include "core/gpu/alpha_grid.h"
#include "core/gpu/render3d.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

using namespace ds;
using namespace ds::gpu;
namespace {
#define CHECK(c) do { if (!(c)) { std::fprintf(stderr, "rect line %d failed %s\n", __LINE__, #c); std::exit(1); } } while (0)
constexpr u32 opaque = 31u << 16;
constexpr u32 slot = 0x1000; // TEXPLTT_BASE in 16-byte units, slot 4.
constexpr u16 colours[] = {0xfc1f, 0x03e0, 0x801f, 0x7c00};
const char* fault = "";
bool inject(const char* what) { return !std::strcmp(fault, what); }

struct Banks {
  VramMap vm;
  std::vector<u8> data[9];
  u8* p[9];
  u8 cnt[9] = {0x83, 0x8b, 0x83, 0, 0, 0x93, 0x93};
  Banks() {
    for (int i = 0; i < 9; ++i) {
      data[i].resize(VramMap::BANK_MASK[i]+1);
      p[i] = data[i].data();
    }
  }
  void rebuild() { vm.rebuild(cnt, p); }
  void palette(u32 key, bool split) {
    for (u32 i = 0; i < 4; ++i) {
      const u16 c = colours[i] ^ key;
      for (u32 byte = 0; byte < 2; ++byte) {
        const u32 a = 16*key + 2*i + byte;
        const u8 v = static_cast<u8>(c >> (8*byte));
        data[5][a] = v & 0x55;
        data[6][a] = split ? v & 0xaa : v;
      }
    }
  }
};

// Use both the canonical lookup and the software raster's actual gather.
// Compare the full palette word in the former and the 15 RGB bits plus
// alpha in the latter. Palette bit 15 is not a source of transparency.
template<class Pixel>
TextureCache::Ref check(TextureCache& cache, const VramMap& vm, u32 base, u32 w,
                        u32 key, u64 grid, bool room, Pixel expected) {
  constexpr u32 h = 128;
  const auto r = cache.lookup_ref(vm, 5, base, w, h, slot+key, 31);
  CHECK(r.texels && r.words == w*h);
  CHECK(r.alpha_grid == grid && r.transparent == bool(grid));
  CHECK(alpha_grid_of(r.texels, w, h) == grid);
  CHECK(r.grid31 == ~u64{0} && !r.grid_part);
  u16* packed = nullptr;
#if defined(DSPERATE_PACKED5) && DSPERATE_PACKED5
  auto view = cache.lookup_raster(vm, 5, base, w, h, slot+key, 31);
  CHECK(view && view->texels.data() == r.texels);
  packed = view->packed5.get();
  CHECK(bool(packed) == room);
  if (packed && inject("packed")) packed[w*h-1] ^= 0x8000;
#else
  (void)room;
#endif
#if DSPERATE_NEON && defined(__aarch64__)
  using R = Renderer3D;
  using Fn = void (*)(const R::Shade&, const s16*, const s16*, u32, u32*, u32*);
  R::Shade sh{};
  sh.fmt = 5; sh.textured = true; sh.width = w; sh.height = h;
  sh.texels = r.texels; sh.tex_ptr = reinterpret_cast<const u8*>(packed);
  const auto read = reinterpret_cast<Fn>(R::select_gather4(sh));
  CHECK(read && w <= 128 && !(w & 7));
  s16 s[128], t[128];
  u32 rgb[128], alpha[128];
  for (u32 x = 0; x < w; ++x) s[x] = static_cast<s16>(x*16);
#endif
  for (u32 y = 0; y < h; ++y) {
#if DSPERATE_NEON && defined(__aarch64__)
    std::fill_n(t, w, static_cast<s16>(y*16));
    read(sh, s, t, w, rgb, alpha);
#endif
    for (u32 x = 0; x < w; ++x) {
      const u32 want = expected(x, y);
      CHECK(r.texels[y*w+x] == want);
      if (packed) {
        const u32 offset = 4*((y/4)*w+x) + y%4;
        CHECK(packed[offset] == ((want & 0x7fff) | ((want >> 16) ? 0x8000 : 0)));
      }
#if DSPERATE_NEON && defined(__aarch64__)
      CHECK(!((rgb[x]^want) & 0x7fff) && alpha[x] == (want >> 16));
#endif
    }
  }
  return r;
}

u32 selector(u32 x, u32 y) {
  if ((x == 8 && y == 32) || (x == 63 && y == 127)) return 3;
  return (x+2*y)%3;
}
void rectangle(Banks& b, TextureCache& cache) {
  // A and C each contribute one bit of every two-bit selector.
  for (u32 y = 0; y < 128; ++y) for (u32 x = 0; x < 64; ++x) {
    const u32 a = 64*(y/4) + 4*(x/4) + y%4;
    const u32 bits = selector(x,y) << (2*(x%4));
    b.data[0][a] |= bits & 0x55;
    b.data[2][a] |= bits & 0xaa;
  }
  b.palette(0, true);
  if (inject("overlap")) b.data[6][0] ^= 2;
  // Two 8x16 grid cells. One hole is in its first block, one in its last.
  constexpr u64 holes = (u64{1} << 17) | (u64{1} << 63);
  constexpr u16 masks[] = {0x60, 0x40, 0, 0, 0x60};
  u32 id = 0;
  for (u32 phase = 0; phase < 5; ++phase) {
    if (phase == 1) { // Remove F, keeping the OR result in G alone.
      b.cnt[5] = 0; b.cnt[6] = 0x80; b.rebuild();
      b.palette(0, false); b.cnt[6] = 0x93;
      if (inject("equal")) b.data[6][0] ^= 1;
    }
    if (phase == 2) b.cnt[6] = 0; // Both unmapped. Colours go black.
    if (phase == 3) { // Mode 2 makes even selector 3 opaque black.
      b.cnt[1] = 0x80; b.rebuild();
      for (u32 i = 1; i < 1024; i += 2) b.data[1][i] = 0x80;
      b.cnt[1] = 0x8b;
    }
    if (phase == 4) b.cnt[5] = b.cnt[6] = 0x93;
    b.rebuild();
    CHECK(b.vm.texture.mask[0] == 5 && !b.vm.texture.ptr[0]);
    CHECK(b.vm.texpal.mask[4] == masks[phase]);
    cache.begin_frame(phase+1);
    if (phase == 1 && inject("grid")) cache.entries_.begin()->second.alpha_grid ^= u64{1} << 17;
    const auto r = check(cache, b.vm, 0, 64, 0, phase < 3 ? holes : 0, true, [&](u32 x, u32 y) {
      const u32 k = selector(x,y);
      if (k == 3 && phase < 3) return 0u;
      return opaque | (phase == 2 || phase == 3 ? 0u : colours[k]);
    });
    if (!phase) id = r.id;
    CHECK(r.id == id && r.version == std::max(phase, 1u));
    CHECK(cache.decodes_this_frame() == (phase != 1));
  }
}

void capacity(Banks& b, TextureCache& cache) {
  cache.clear();
  b.cnt[0] = b.cnt[2] = b.cnt[5] = b.cnt[6] = 0x80; b.rebuild();
  std::fill_n(b.p[0]+0x4000, 4096, 0x44);
  std::fill_n(b.p[2]+0x4000, 4096, 0xa0); // OR gives 0xe4, selectors 0,1,2,3.
  for (u32 i = 0; i <= 32; ++i) b.palette(i, true);
  if (inject("fallback")) b.data[5][32*16] ^= 1;
  b.cnt[0] = b.cnt[2] = 0x83; b.cnt[5] = b.cnt[6] = 0x93; b.rebuild();
  auto fetch = [&](u32 i, bool room) {
    return check(cache, b.vm, 0x4000, 128, i, ~u64{0}, room, [i](u32 x, u32) {
      return x%4 == 3 ? 0u : opaque | (colours[x%4]^i);
    }).id;
  };
  cache.begin_frame(6);
  u32 ids[33];
  for (u32 i = 0; i <= 32; ++i) {
    ids[i] = fetch(i, i < 32);
    CHECK(cache.entries_.size() == i+1 && cache.decodes_this_frame() == i+1);
#if defined(DSPERATE_PACKED5) && DSPERATE_PACKED5
    CHECK(cache.packed_bytes_ == std::min(i+1, 32u)*32768);
    if (i == 31 && inject("limit")) cache.packed_bytes_ -= 32768;
#endif
  }
  CHECK(cache.bytes_ == 33u*(65536+4096+2048+8));
  cache.begin_frame(7);
  CHECK(fetch(0,true) == ids[0] && fetch(32,false) == ids[32] && !cache.decodes_this_frame());
  cache.clear();
  CHECK(cache.entries_.empty() && !cache.bytes_);
  cache.begin_frame(8);
  fetch(32,true);
#if defined(DSPERATE_PACKED5) && DSPERATE_PACKED5
  CHECK(cache.packed_bytes_ == 32768);
#endif
}
}

int main(int argc, char** argv) {
  if (argc > 2 || (argc == 2 && std::strncmp(argv[1], "--fault=", 8))) return 2;
  if (argc == 2) fault = argv[1]+8;
#if !defined(DSPERATE_PACKED5) || !DSPERATE_PACKED5
  if (inject("packed") || inject("limit")) return 77;
#endif
  Banks b;
  TextureCache cache;
  rectangle(b, cache);
  capacity(b, cache);
  if (argc == 2) return 2;
  std::puts("64x128 grid and remaps, 33 maps of 128x128, hits and clear passed");
}
