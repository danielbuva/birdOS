// SPDX-License-Identifier: GPL-3.0-or-later
// Measure on the target ABI. Heap allocations (e.g. the worker pool and
// vector capacities), stack and linked sections are separate.
#include "core/nds.h"
#include <cstdio>

int main() {
  using R = ds::gpu::Renderer3D;
  std::printf("machine %zu, 3D %zu, renderer %zu, chunk %d, ring %d\n"
              "edge %zu, shade %zu, line %zu, job %zu, span buffer %zu\n",
              sizeof(ds::NDS), sizeof(ds::gpu::Gpu3D), sizeof(R), R::CHUNK, R::RING,
              sizeof(R::Edge), sizeof(R::Shade), sizeof(R::LineSpan), sizeof(R::SpanJob),
              sizeof(R::SpanBuf));
}
