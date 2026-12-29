// SPDX-License-Identifier: GPL-3.0-or-later
// Measure on the target ABI. Heap allocations (e.g. the worker pool and
// vector capacities), stack and linked sections are separate.
#include "core/nds.h"
#include <condition_variable>
#include <cstdio>
#include <thread>

// Allow the same probe to build before and after the scheduling changes.
template<class T> auto schedule(int) -> decltype(sizeof(typename T::Schedule)) {
  return sizeof(typename T::Schedule);
}
template<class T> size_t schedule(long) { return 0; }

int main() {
  using R = ds::gpu::Renderer3D;
  using Cache = ds::gpu::TextureCache;
  std::printf("machine %zu, 3D %zu, renderer %zu, chunk %d, ring %d\n"
              "edge %zu, shade %zu, line %zu, job %zu, span buffer %zu\n",
              sizeof(ds::NDS), sizeof(ds::gpu::Gpu3D), sizeof(R), R::CHUNK, R::RING,
              sizeof(R::Edge), sizeof(R::Shade), sizeof(R::LineSpan), sizeof(R::SpanJob),
              sizeof(R::SpanBuf));
  std::printf("2D engine %zu, schedule %zu, texture cache %zu, entry %zu\n"
              "thread slot %zu, condition variable %zu\n",
              sizeof(ds::gpu::Engine2D), schedule<R>(0), sizeof(Cache), sizeof(Cache::Entry),
              sizeof(std::thread), sizeof(std::condition_variable));
  using GX = ds::gpu::Gpu3D;
  std::printf("polygon %zu, alignment %zu, %u banks of %u slots, polygon storage %zu\n",
              sizeof(ds::gpu::Polygon), alignof(ds::gpu::Polygon), GX::BANKS, GX::PRAM_BANK,
              sizeof(ds::gpu::Polygon) * GX::BANKS * GX::PRAM_BANK);
}
