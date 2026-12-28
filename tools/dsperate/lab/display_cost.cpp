// SPDX-License-Identifier: GPL-3.0-or-later
// display_cost [batches [width]]. Measure real, stamped DISPCNT writes
// and replay, isolated from drawing. A batch is 192 writes per engine.
// Width 0 cycles through 8/16/32. The hash covers both final render words.
#include "driver.h"
#include "core/nds.h"

#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <vector>

using namespace ds;

int LAB_ENTRY(display_cost)(int argc, char** argv) {
  const int batches = argc > 1 ? std::atoi(argv[1]) : 64;
  const int width = argc > 2 ? std::atoi(argv[2]) : 0;
  if (batches <= 0 || batches > 4096 || (width && width != 8 && width != 16 && width != 32)) return 2;
  NDS n;
  struct Write { u32 addr, width, value; };
  std::vector<Write> writes(batches * 384);
  std::vector<u32> result(batches * 2);
  u32 seed = scene_seed(0x9927603u);
  for (u32 i = 0; i < writes.size(); ++i) {
    seed ^= seed << 13; seed ^= seed >> 17; seed ^= seed << 5;
    const u32 bits = width ? width : 8u << (i % 3);
    const u32 addr = 0x04000000 + ((i / 192) & 1) * 0x1000 + ((seed >> 16) & (4 - bits / 8));
    writes[i] = {addr, bits, seed};
  }
  for (int e = 0; e < 2; ++e) {
    n.gpu.engine[e].apply_pending();
    n.gpu.engine[e].frame_done();
    if (n.gpu.journal_stamp(e) == gpu::Gpu::NO_STAMP) return 3;
  }
  const Write* p = writes.data();
#ifdef __aarch64__
  __asm__ volatile("hint #42" ::: "memory");
#endif
  for (int i = 0; i < batches * 2; ++i) {
    auto& en = n.gpu.engine[i & 1];
    for (u32 k = 0; k < 192; ++k, ++p) en.write(p->addr, p->width, p->value);
    en.apply_pending();
    result[i] = en.dispcnt();
    en.frame_done();
  }
#ifdef __aarch64__
  __asm__ volatile("hint #42" ::: "memory");
#endif
  u64 hash = 0xcbf29ce484222325ULL;
  for (const u32 word : result) hash = (hash ^ word) * 0x100000001b3ULL;
  std::printf("%016" PRIx64 "\n", hash);
  return 0;
}
