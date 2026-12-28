// SPDX-License-Identifier: GPL-3.0-or-later
// Exercise a queued write followed by an immediate one. Force the
// transition by filling the journal or revisiting line 191 via VCOUNT.
#include "core/nds.h"
#include <cstdio>
#include <cstring>
#include <memory>

using namespace ds;

namespace {
struct Write { u32 off, width; };
constexpr Write writes[] = {{0,8},{1,8},{2,8},{3,8},{0,16},{2,16},{0,32}};

u32 merge(u32 word, Write op, u32 value, u32 mask) {
  const u32 bits = 0xFFFFFFFFu >> (32 - op.width);
  const u32 shift = op.off * 8;
  return ((word & ~(bits << shift)) | ((value & bits) << shift)) & mask;
}

int trial(int index, Write late, Write immediate, bool jump) {
  auto nds = std::make_unique<NDS>();
  auto& gpu = nds->gpu;
  auto& engine = gpu.engine[index];
  gpu.set_lazy(true);
  nds->io.powcnt1 = 0x820F;
  gpu.set_powcnt(0x820F);
  const u32 base = 0x04000000 + 0x1000 * index;
  const u32 mask = index ? 0xC0B1FFF7u : 0xFFFFFFFFu;
  for (int i = 0; i < 2; ++i) gpu.engine[i].write(0x04000000 + 0x1000 * i, 32, 0x10100);
  gpu.begin_frame();
  for (u32 y = 0; y < SCREEN_H; ++y) {
    if (y) gpu.on_scanline_start();
    gpu.on_hblank();
  }
  u32 old = 0, word = 0;
  if (jump) {
    // After the original last line has finished, write VCOUNT in
    // VBlank so that the next line revisits 191. There are no rows
    // left for the render worker. HBlank can end stamping once more.
    gpu.quiesce();
    for (unsigned y = SCREEN_H; y <= 202; ++y) {
      gpu.on_scanline_start();
      gpu.on_hblank();
    }
    if (gpu.line() != 202) return 2;
    gpu.request_vcount(191);
    gpu.on_scanline_start();
    if (gpu.line() != 191 || gpu.journal_stamp(index) == gpu::Gpu::NO_STAMP) return 2;
    word = 0x96787703u;
    old = engine.read(base, 32);
    engine.write(base + late.off, late.width, word);
    gpu.on_hblank();
  } else {
    if (gpu.journal_stamp(index) == gpu::Gpu::NO_STAMP) {
      std::fprintf(stderr, "engine %d has no deferred work\n", index);
      return 2;
    }
    for (u32 i = 1; i <= 16385; ++i) {
      old = engine.read(base, 32);
      word = i * 0x9E3779B9u;
      engine.write(base + late.off, late.width, word);
      if (gpu.journal_stamp(index) == gpu::Gpu::NO_STAMP) break;
    }
  }
  if (gpu.journal_stamp(index) != gpu::Gpu::NO_STAMP) return 2;
  // The first write has the previous stamp. The new write goes
  // directly to the render word. Quiescing replays the older one.
  const u32 operand = 0xA5825AC3u;
  const u32 guest = merge(merge(old, late, word, mask), immediate, operand, mask);
  engine.write(base + immediate.off, immediate.width, operand);
  const u32 now = engine.dispcnt();
  const u32 expect = merge(old, immediate, operand, mask);
  gpu.quiesce();
  const u32 drained = engine.dispcnt();
  const u32 last = merge(expect, late, word, mask);
  if (now != expect || drained != last || engine.read(base, 32) != guest) {
    std::fprintf(stderr, "engine %d late %u/%u next %u/%u before %08x now %08x/%08x drained %08x/%08x\n",
                 index, late.off, late.width, immediate.off, immediate.width,
                 old, now, expect, drained, last);
    return 1;
  }
  // A differing guest and render word can survive the join.
  engine.write(base, 8, 0x7B);
  return engine.dispcnt() != merge(last, {0, 8}, 0x7B, mask);
}
}

int main(int argc, char** argv) {
  const bool jump = argc == 2;
  if (argc > 2 || (jump && std::strcmp(argv[1], "jump"))) return 2;
  unsigned n = 0;
  for (int e = 0; e < 2; ++e) for (auto a : writes) for (auto b : writes) {
    if (int ret = trial(e, a, b, jump)) return ret;
    ++n;
  }
  std::printf("%u %s transitions OK\n", n, jump ? "VCOUNT" : "journal overflow");
}
