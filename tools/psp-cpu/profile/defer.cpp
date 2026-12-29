// SPDX-License-Identifier: GPL-2.0-or-later
// Compare the decision in Execute_Prim with the real world-matrix
// handler on the same command stream. The guard may only skip a partial
// decode at the exact stall or before a mandatory draw flush.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
#include <cstring>

using u32 = uint32_t;
using u32_le = u32;
enum : u32 {
    GE_CMD_VERTEXTYPE = 0x12, GE_CMD_WORLDMATRIXNUMBER = 0x3a, GE_CMD_WORLDMATRIXDATA,
    GE_VTYPE_WEIGHT_MASK = 3 << 9, FLAG_FLUSHBEFOREONCHANGE = 1,
    GPUCORE_GLES = 0, DIRTY_WORLDMATRIX = 1, DIRTY_WORLD_VIEW_PROJ_MATRIX = 2,
    DIRTY_CULL_MATRIX = 4, Scissor = 0xd4, Bone = 0x2b
};
struct StateData {
    u32 cmdmem[256];
    float worldMatrix[12];
    u32 worldmtxnum;
    void Dirty(u32) {}
} gstate, gstate_c;
static struct { u32 gpuCore; } params;
static inline const auto &PSP_CoreParameter() { return params; }

namespace Memory {
u32 words[24], end;
const u32 *GetPointerUnchecked(u32 address) { return words + address / 4; }
bool IsValidRange(u32 address, u32 size) { return address + size <= end; }
}

struct GPUCommon {
    struct DisplayList { u32 pc, stall; } list{};
    DisplayList *currentList = &list;
    struct CommandInfo { u32 flags; } cmdInfo_[256]{};
    bool debugRecording_ = false, useFastRunLoop_ = true;
    bool partial = false, flushed = false;
    void UpdatePC(u32, u32) {}
    void FlushSkin() { partial = true; }
    void Flush() { flushed = true; }
    void Execute_WorldMtxNum(u32, u32);
    void finish(const u32 *start, const u32 *src, const u32 *stall, u32 vertexType) {
        GPUCommon *drawEngineCommon_ = this;
#include "finish.inc"
        assert(cmdCount == src - start);
    }
};
#include "matrix.inc"

static unsigned total, deferred;
static bool fault;
static void check(u32 prefix, u32 available, bool valid, u32 mode = 0) {
    GPUCommon gpu;
    u32 *src = Memory::words + 1 + prefix;
    const u32 pc = (prefix + 1) * 4;
    gpu.list.stall = pc + available * 4;
    Memory::end = valid ? sizeof(Memory::words) : pc + 4;
    gstate = {};
    gstate.cmdmem[Scissor] = Scissor << 24;
    gpu.cmdInfo_[Scissor].flags = FLAG_FLUSHBEFOREONCHANGE;
    gpu.useFastRunLoop_ = mode != 1;
    params.gpuCore = mode == 2 ? 1u : GPUCORE_GLES;
    gpu.debugRecording_ = mode == 4;
    gpu.finish(Memory::words + 1, src, src + available, mode == 3 ? 0u : GE_VTYPE_WEIGHT_MASK);

    // Replay the real handler, including its independent bounds checks.
    gpu.list.pc = pc;
    if (!available)
        gpu.Flush();
    else if (*src >> 24 == GE_CMD_WORLDMATRIXNUMBER)
        gpu.Execute_WorldMtxNum(*src, 0);
    else if (*src >> 24 == Scissor && *src != gstate.cmdmem[Scissor])
        gpu.Flush();

    bool skip = false;
#ifdef BIRD_DECODE
    skip = gpu.flushed && mode != 1 && mode != 2 && mode != 3;
#endif
    if (fault && !gpu.flushed)
        gpu.partial = false;  // Force an unsafe deferral.
    if (skip == gpu.partial) {
        std::fprintf(stderr, "incorrect skinning boundary\n");
        std::exit(1);
    }
    ++total;
    deferred += !gpu.partial;
}

int main(int argc, char **) {
    fault = argc > 1;
    for (unsigned prefix : {0u, 5u}) {
        u32 *src = Memory::words + 1 + prefix;
        for (u32 op : {Scissor << 24, (Scissor << 24) | 3u, Bone << 24}) {
            src[0] = op;
            for (u32 mode = 0; mode < 4; ++mode) {
                check(prefix, 0, true, mode);
                check(prefix, 1, true, mode);
            }
        }
        for (u32 first = 0; first < 12; ++first) {
            src[0] = (GE_CMD_WORLDMATRIXNUMBER << 24) | first;
            for (u32 change = 0; change <= 12 - first; ++change) {
                for (u32 i = 0; i < 12; ++i)
                    src[1 + i] = (GE_CMD_WORLDMATRIXDATA << 24) | (i == change);
                for (u32 available = 1; available <= 13; ++available)
                    check(prefix, available, true);
                check(prefix, 13, false);
                check(prefix, 13, true, 4);
                src[1] = Bone << 24;
                check(prefix, 13, true);
            }
        }
    }
    std::printf("%u of %u deferred\n", deferred, total);
}
