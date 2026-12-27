// SPDX-License-Identifier: GPL-3.0-or-later
// layers_cost [pictures [first [seed]]] -- one caller does both 2D workers' drawing.
// Zero jobs dispatched. The 3D input is generated before the measured interval.
// Pass a nonzero seed to vary the registers and sprite attributes for
// differential tests. Leave it out for the four pairs in the cost model.
// Frame hashes include both outputs after master brightness and colour expansion.
#include "driver.h"
#include "core/nds.h"
#include "core/gpu/kernels.h"

#include <array>
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <vector>

using namespace ds;
namespace {
using Picture = std::array<u32, 256 * 192>;
alignas(64) Picture opaque, mixed;
u32 seed = 7305;
bool stress = false;
u32 next_word() {
  seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
  return seed;
}

void setup(NDS& n) {
  for (u32 i = 0; i < opaque.size(); ++i) {
    const u32 c = next_word() & 0x3f3f3f;
    const u32 a = (i % 77) < 7 ? next_word() & 31 : (i % 383) < 40 ? 0 : 31;
    opaque[i] = c | (31u << 24);
    mixed[i] = c | (a << 24);
  }
  n.gpu.set_powcnt(0x820f);
  // VRAM A/B back engine A's BG/OBJ, C/D back engine B's.
  for (int e = 0; e < 2; ++e) {
    auto& en = n.gpu.engine[e];
    const int b = e * 2;
    n.bus.write8(Cpu::ARM9, 0x04000240 + b, e ? 0x84 : 0x81);
    n.bus.write8(Cpu::ARM9, 0x04000241 + b, e ? 0x84 : 0x82);
    auto* bg = n.bus.vram_bank(b);
    auto* obj = n.bus.vram_bank(b + 1);
    // Map 0 and tile 0 blank. The other maps alternate empty patches, flips
    // and tiles from a shared set. Both 4-bit and 8-bit views are used.
    for (u32 i = 0; i < 0x20000; ++i) {
      obj[i] = next_word() % 5 ? next_word() & 255 : 0;
      if (i >= 0x10040) bg[i] = next_word() % 3 ? next_word() & 255 : 0;
    }
    for (u32 i = 0x2000; i < 0x10000; i += 2) {
      const u16 t = i % 56 < 12 ? 0 : static_cast<u16>(next_word() & 0xfcff);
      bg[i] = t & 255;
      bg[i + 1] = t >> 8;
    }
    for (u32 i = 0; i < 1024; i += 4) en.palette_written(i, 32, next_word());
  }
}

// Four pairs: 3D alone, over a backdrop, under a HUD, and amidst windows,
// sprites and rotated tiles. Engine B also covers text, blend and bitmap.
void draw(gpu::Engine2D& en, int engine, u32 frame, Picture& out) {
  const u32 phase = frame % 4;
  const bool a = engine == 0;
  const u32 display_a[] = {0x0108, 0x0108, 0x1318, 0x7f1a};
  const u32 display_b[] = {0, 0x1310, 0x7f10, 0x1515};
  const u16 effects_a[] = {0, 0x2000, 0x0100, 0x3f5f};
  const u16 effects_b[] = {0, 0, 0x3f5f, 0x009f};
  const auto write = [&](u32 r, u32 v) { en.write(0x04000000 + engine * 0x1000 + r, 16, v); };
  en.write(0x04000000 + engine * 0x1000, 32, 0x10000 | (a ? display_a : display_b)[phase]);
  for (int bg = 0; bg < 4; ++bg) {
    const u32 map = a && bg == 0 && phase < 2 ? 0 : (4 + bg * 4) << 8;
    const u32 priority = a && bg == 0 ? 2 : bg;
    write(8 + bg * 2, map | 0x10 | priority | (bg & 1 ? 0 : 0x80) | (bg >= 2 ? 0x6000 : 0));
    write(0x10 + bg * 4, frame * (bg + 3));
    write(0x12 + bg * 4, frame + bg * 9);
  }
  if (!a && phase == 3) write(0x0c, 0x4086);   // 256x256 direct colour
  for (u32 base : {0x20u, 0x30u}) {
    write(base, a ? 231 : 256); write(base + 2, a ? -107 : 0);
    write(base + 4, a ? 107 : 0); write(base + 6, a ? 231 : 256);
  }
  write(0x40, 0x1880); write(0x42, 0x90ec); write(0x44, 0x1078); write(0x46, 0x40b0);
  write(0x48, 0x1b3d); write(0x4a, 0x003f);
  write(0x50, (a ? effects_a : effects_b)[phase]); write(0x52, 0x0808); write(0x54, 7);
  for (u32 s = 0; s < 128; ++s) {
    const u32 y = (s * 33 + frame * 5) % 224;
    const u32 x = (s * 15 + frame * 3) % 267;
    const u16 flags = (s % 7 ? 0 : 0x400) | (s & 1 ? 0x2000 : 0);
    en.oam_written(8 * s, 16, y | flags);
    en.oam_written(8 * s + 2, 16, x | ((s & 1) << 14) | ((s & 3) << 12));
    en.oam_written(8 * s + 4, 16, (s * 7) | ((s % 4) << 10));
  }
  if (stress) {
    // Power and display stay on. Include both 3D and ordinary text BG0,
    // often with nothing else on the line. Mode 6 has no text plane.
    const u32 mask = next_word() % 4 ? next_word() & 0xff00 : 0x100;
    const u32 d = 0x10000 | mask | (next_word() & 0x3f);
    en.write(0x04000000 + engine * 0x1000, 32, d);
    for (int bg = 0; bg < 4; ++bg) write(8 + bg * 2, next_word());
    for (u32 r = 0x40; r < 0x50; r += 2) write(r, next_word());
    write(0x50, next_word() % 3 ? next_word() : next_word() & 0x2000);
    write(0x52, next_word()); write(0x54, next_word());
    en.palette_written(0, 16, next_word());
    for (u32 s = 0; s < 1024; s += 4) en.oam_written(s, 32, next_word());
  }
  en.apply_pending(); en.frame_done();
  // Prime the enable latches and line 0 sprites. Advance all latches on every line.
  en.pre_draw(261, false); en.pre_draw(262, true); en.post_draw(true);
  en.render_sprites(0);
  for (u32 y = 0; y < 192; ++y) {
    en.update_windows(y);
    en.pre_draw(y, false);
    if (a) {
      const u32 row = stress ? (y + frame) % 192 : y;
      en.set_3d_line(stress && !(frame % 19) ? nullptr : (phase ? mixed : opaque).data() + 256 * row);
    }
    en.render_line(y);
    gpu::kern::active::output_line(en.output(), en.master_bright(), out.data() + 256 * y);
    if (y < 191) en.render_sprites(y + 1);
    en.post_draw(false);
  }
}
} // namespace

int LAB_ENTRY(layers_cost)(int argc, char** argv) {
  const int pictures = argc > 1 ? std::atoi(argv[1]) : 4;
  const int first = argc > 2 ? std::atoi(argv[2]) : 0;
  if (pictures < 1 || pictures > 2048 || first < 0) return 2;
  if (argc > 3) {
    seed = static_cast<u32>(std::strtoul(argv[3], nullptr, 0));
    if (!seed) return 2;
    stress = true;
  }
  NDS nds;
  setup(nds);
  std::vector<Picture> output(pictures * 2);
#ifdef __aarch64__
  __asm__ volatile("hint #42" ::: "memory");
#endif
  for (int i = 0; i < pictures; ++i) {
    for (int e = 0; e < 2; ++e)
      draw(nds.gpu.engine[e], e, static_cast<u32>(first) + i, output[2 * i + e]);
  }
#ifdef __aarch64__
  __asm__ volatile("hint #42" ::: "memory");
#endif
  for (const auto& p : output) {
    u64 hash = 0xcbf29ce484222325ULL;
    for (auto pixel : p) hash = (hash ^ pixel) * 0x100000001b3ULL;
    std::printf("%016" PRIx64 "\n", hash);
  }
  return 0;
}
