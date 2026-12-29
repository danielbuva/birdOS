// SPDX-License-Identifier: GPL-3.0-or-later
// Compile this test with -fno-access-control for the renderer's gather selector.
// Link the normal core, including in builds without the extra raster view.
#include "core/gpu/render3d.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <vector>

using namespace ds;
using namespace ds::gpu;
namespace {
#define CHECK(c) do { if (!(c)) { std::fprintf(stderr, "texture_cases line %d failed %s\n", __LINE__, #c); std::exit(1); } } while (0)
constexpr u32 base = 0x43ff8, info = 0x31ffc;  // slot 2, crossing a 16 KiB page
// Exactly one selector 3 per block. Move it between rows to expose row aliases.
u32 selector(u32 block, u32 x, u32 y) {
  const u32 i = (x + y) & 3;
  return i == 3 && y != ((block >> 2) & 3) ? 2 : i;
}

// A null direct pointer can stand for either empty or overlapping
// banks. Cross both kinds of boundary and wrap the address space.
void views() {
  VramMap vm;
  std::vector<u8> storage[9];
  u8* banks[9];
  for (u32 k = 0; k < 9; ++k) {
    storage[k].resize(VramMap::BANK_MASK[k] + 1);
    banks[k] = storage[k].data();
    for (u32 i = 0; i < storage[k].size(); ++i) banks[k][i] = static_cast<u8>((i * 13) ^ (0x33u << (k & 3)));
  }
  u8 cnt[9] = {0x83, 0x83, 0x93, 0, 0x83, 0x83};
  vm.rebuild(cnt, banks);
  CHECK(!vm.texture.ptr[0] && vm.texture.mask[0] == 3);
  CHECK(vm.texture.ptr[16] && !vm.texture.mask[8]);
  CHECK(!vm.texpal.ptr[0] && vm.texpal.mask[0] == 0x30);
  TextureCache cache;
  TextureCache::Entry e{};
  e.nsrc = 3;
  e.src[0] = {0x7fffd, 0x40009, false};
  e.src[1] = {0x3fff, 0x1c008, true};
  e.src[2] = {0x1ffff, 0x4002, false};
  e.copy.assign(e.src[0].len + e.src[1].len + e.src[2].len, 0xad);
  auto check = [&] {
    cache.snapshot(vm, e);
    size_t k = 0;
    for (const auto& source : e.src) {
      const auto& view = source.palette ? vm.texpal : vm.texture;
      for (u32 i = 0; i < source.len; ++i, ++k)
        CHECK(k < e.copy.size() && e.copy[k] == vm.read8(view, source.addr + i));
    }
    CHECK(k == e.copy.size() && cache.unchanged(vm, e));
  };
  check();
  cache.begin_frame(1);
  const auto old = cache.lookup_ref(vm, 7, 0, 8, 8, 0, 31);
  CHECK(old.texels[0] != 0);
  // Removing both banks changes a live entry. Its existing snapshot
  // must be cleared even when the storage length does not change.
  cnt[0] = cnt[1] = 0;
  vm.rebuild(cnt, banks);
  CHECK(!cache.unchanged(vm, e));
  check();
  cache.begin_frame(2);
  const auto zero = cache.lookup_ref(vm, 7, 0, 8, 8, 0, 31);
  CHECK(zero.id == old.id && zero.version == old.version + 1 && !zero.texels[0]);
  cache.begin_frame(3);
  const auto hit = cache.lookup_ref(vm, 7, 0, 8, 8, 0, 31);
  CHECK(hit.version == zero.version && cache.decodes_this_frame() == 0);
  cnt[0] = 0x83;
  vm.rebuild(cnt, banks);
  CHECK(!cache.unchanged(vm, e));
  check();
}

#if DSPERATE_NEON && defined(__aarch64__)
void gather(const u32* words, const u8* packed, s32 side) {
  using R = Renderer3D;
  using Fn = void (*)(const R::Shade&, const s16*, const s16*, u32, u32*, u32*);
  R::Shade sh{};
  sh.width = sh.height = side;
  sh.fmt = 5; sh.textured = true; sh.texels = words; sh.tex_ptr = packed;
  auto wrap = [side](s16 v, u32 mode) {
    const s32 x = v >> 4, m = side - 1;
    if (!mode) return std::clamp(x, 0, m);
    return mode == 2 && (x & side) ? m - (x & m) : x & m;
  };
  s16 s[528], t[528];
  u32 col[528]{}, alpha[528]{};
  for (s32 i = 0; i < 528; ++i) {
    s[i] = static_cast<s16>(((1237 * i) & 65535) - 32768);
    t[i] = static_cast<s16>(32767 - ((9403 * i) & 65535));
  }
  for (u32 a = 0; a < 3; ++a) for (u32 b = 0; b < 3; ++b) {
    sh.srep = a != 0; sh.sflip = a == 2;
    sh.trep = b != 0; sh.tflip = b == 2;
    const auto read = reinterpret_cast<Fn>(R::select_gather4(sh));
    CHECK(read);
    for (u32 n : {4u, 12u, 508u, 512u}) {
      const u32 stop = (n + 7) & ~7u;
      col[stop] = alpha[stop] = 0xdeadbeef;
      read(sh, s, t, n, col, alpha);
      CHECK(col[stop] == 0xdeadbeef && alpha[stop] == 0xdeadbeef);
      for (u32 i = 0; i < n; ++i) {
        const u32 word = words[wrap(t[i], b) * side + wrap(s[i], a)];
        CHECK(!((col[i] ^ word) & 0x7fff) && alpha[i] == (word >> 16));
      }
    }
  }
}
#endif
}

int main() {
  views();
  // Red, blue, green, white. Preserve bit 15 of direct palette entries.
  // The two interpolation modes produce 15:15, 19:11 and 11:19 in R:B.
  constexpr u32 colours[4][4] = {{0x801f, 0xfc00, 0x83e0, 0},
                                 {0x801f, 0xfc00, 0x3c0f, 0},
                                 {0x801f, 0xfc00, 0x83e0, 0xffff},
                                 {0x801f, 0xfc00, 0x2c13, 0x4c0b}};
  std::vector<u8> tex(0x80000), pal(0x20000);
  for (u32 i = 0; i < 4; ++i) {
    pal[2*i] = static_cast<u8>(colours[2][i]);
    pal[2*i+1] = static_cast<u8>(colours[2][i] >> 8);
  }
  for (u32 b = 0; b < 64; ++b) {
    tex[info + 2*b + 1] = static_cast<u8>((b & 3) << 6);
    for (u32 y = 0; y < 4; ++y) for (u32 x = 0; x < 4; ++x)
      tex[base + 4*b + y] |= static_cast<u8>(selector(b, x, y) << (2*x));
  }
  VramMap vm;
  vm.over_copy(tex.data(), pal.data());
  TextureCache cache;
  u32 id = 0;
  for (u32 frame = 1; frame <= 7; ++frame) {
    // Miss, hit, palette refresh, mode refresh, selector refresh, small
    // fallback and finally a new key with the other colour-zero flag.
    if (frame == 3) { pal[0] = 0xff; pal[1] = 0x83; vm.copy_changed(0, 1); }
    if (frame == 4) { tex[info+1] = 0x80; vm.copy_changed(1u << (info >> 14), 0); }
    if (frame == 5) { tex[base] ^= 1; vm.copy_changed(1u << (base >> 14), 0); }
    cache.begin_frame(frame);
    const u32 side = frame == 6 ? 8 : 32, a0 = frame == 7 ? 31 : 0;
    if (frame == 3) cache.lookup(vm, 5, base, side, side, 0, a0);
#if defined(DSPERATE_PACKED5) && DSPERATE_PACKED5
    const auto* view = cache.lookup_raster(vm, 5, base, side, side, 0, a0);
    CHECK(view && bool(view->packed5) == (side == 32));
#endif
    const auto r = cache.lookup_ref(vm, 5, base, side, side, 0, a0);
    CHECK(r.texels && r.words == side*side && r.grid31 == ~u64{0} && !r.grid_part);
    CHECK(cache.decodes_this_frame() == (frame != 2));
    if (frame == 1) id = r.id;
    CHECK((r.id == id) == (frame <= 5));
    CHECK(r.version == (frame <= 2 || frame >= 6 ? 1 : frame - 1));
    u64 grid = 0;
    for (u32 y = 0; y < side; ++y) for (u32 x = 0; x < side; ++x) {
      const u32 b = (y/4) * (side/4) + x/4;
      const u32 mode = frame >= 4 && !b ? 2 : b & 3;
      const u32 i = frame >= 5 && !x && !y ? 1 : selector(b, x & 3, y & 3);
      u32 c = colours[mode][i];
      if (frame >= 3) c |= (c & 31) << 5;  // red became yellow
      CHECK(r.texels[y*side+x] == (c ? c | (31u << 16) : 0));
      if (!c) grid |= u64{1} << ((y*8/side)*8 + x*8/side);
    }
    CHECK(r.alpha_grid == grid && r.transparent == bool(grid));
#if DSPERATE_NEON && defined(__aarch64__)
    const u8* packed = nullptr;
#if defined(DSPERATE_PACKED5) && DSPERATE_PACKED5
    CHECK(r.texels == view->texels.data());
    packed = reinterpret_cast<const u8*>(view->packed5.get());
#endif
    gather(r.texels, packed, static_cast<s32>(side));
#endif
  }
  std::puts("texture cases passed");
}
