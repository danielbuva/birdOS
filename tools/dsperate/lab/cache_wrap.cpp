// SPDX-License-Identifier: GPL-3.0-or-later
// Compare cache hits with independent decodes across a wrapped slot.
#include "core/gpu/render3d.h"
#include <cstdio>
#include <cstdlib>
#include <vector>
using namespace ds;
using namespace ds::gpu;
int exercise(u32 start, u32 slot) {
  std::printf("start %05x slot %05x\n", start, slot);
  std::vector<u8> tex(0x80000), pal(0x20000);
  pal[0] = 0x1f;
  pal[4] = 0xe0; pal[5] = 3;
  VramMap vm;
  vm.over_copy(tex.data(), pal.data());
  TextureCache persistent;
  auto read = [&](TextureCache& cache, u32 frame) {
    cache.begin_frame(frame);
#if defined(DSPERATE_PACKED5) && DSPERATE_PACKED5
    const auto* view = cache.lookup_raster(vm, 5, start, 32, 32, 0, 0);
    if (!view || !view->packed5) std::exit(2);
#endif
    const auto r = cache.lookup_ref(vm, 5, start, 32, 32, 0, 0);
    if (!r.texels || r.words != 1024) std::exit(2);
#if defined(DSPERATE_PACKED5) && DSPERATE_PACKED5
    for (int i = 0; i < 1024; ++i) {
      const u16 expected = static_cast<u16>((r.texels[i] & 0x7fff) | ((r.texels[i] >> 16) ? 0x8000 : 0));
      if (view->packed5[((i >> 7) << 7) + 4 * (i & 31) + ((i >> 5) & 3)] != expected) std::exit(2);
    }
#endif
    return r.texels[8];
  };
  for (u32 f = 1; f <= 3; ++f) {
    if (f == 2) { tex[slot] = 1; vm.copy_changed(1u << (slot >> 14), 0); }
    if (f == 3) { tex[start] = 1; vm.copy_changed(1u << (start >> 14), 0); }
    TextureCache fresh;
    const auto actual = read(persistent, f), ref = read(fresh, f);
    std::printf("%u retained %08x fresh %08x decodes %u\n", f, actual, ref, persistent.decodes_this_frame());
    if (ref != (f == 1 ? 0x1f001fu : 0x1f03e0u) || (f != 2 && actual != ref)) return 2;
  }
  return 0;
}

int main() {
  if (int r = exercise(0x7fff8, 0x20000)) return r;
  return exercise(0x5fff8, 0x30000);
}
