// SPDX-License-Identifier: GPL-2.0-or-later
// Included once by the test copy of sceDisplay.cpp.
#pragma once
#include "ext/xxhash.h"
#include "Core/MemMap.h"
#include "Core/MIPS/MIPS.h"
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <vector>

namespace BirdCapture {
static const bool check = getenv("BIRD_CHECK") != nullptr;
static const bool measure = getenv("BIRD_MEASURE") != nullptr;
static std::vector<s32> audio;
static unsigned index;
static uint64_t wall, cpu;

static uint64_t now(clockid_t id) {
    timespec t;
    if (clock_gettime(id, &t))
        abort();
    return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static void digest(const char *name, const void *data, size_t size) {
    if (!size)
        abort();
    // A one-bit fault in a private copy of a REAL sample, before hashing.
    // Never write the fault into emulated memory or a mixer buffer.
    const char *fault = getenv("BIRD_FAULT");
    std::vector<u8> copy;
    if (index == 3 && fault && !strcmp(fault, name)) {
        const auto *p = (const u8 *)data;
        copy.assign(p, p + size);
        copy[size / 2] ^= 1;
        data = copy.data();
    }
#ifdef BIRD_CAPTURE_BYTES
    // Independent full-byte comparison. Only the disposable ELF test
    // processes receive a path. No snapshots in timing or counting runs.
    if (const char *path = getenv("BIRD_BYTES")) {
        bool first = index == 1 && !strcmp(name, "picture");
        FILE *out = fopen(path, first ? "wbx" : "ab");
        if (!out || fprintf(out, "%u %s %zu\n", index, name, size) < 0 ||
            fwrite(data, 1, size, out) != size || fclose(out))
            abort();
    }
#endif
    XXH128_hash_t hash = XXH3_128bits(data, size);
    fprintf(stderr, "BIRD_HASH %u %s %zu %016llx%016llx\n", index, name, size,
            (unsigned long long)hash.high64, (unsigned long long)hash.low64);
}

static void snapshot(MIPSState *mips, u32 address) {
    // The loads finish and sync their GE list before presenting the same
    // buffer. Read GLES back from the render target, never stale host VRAM.
    if ((gstate.getFrameBufRawAddress() & 0x1fffff) != (address & 0x1fffff))
        abort();
    gpu->FlushPendingDrawing();
    GPUDebugBuffer buf;
    if (!gpu->GetCurrentFramebuffer(buf, GPU_DBG_FRAMEBUF_RENDER, 1) ||
        buf.GetStride() < 480 || buf.GetHeight() < 272 ||
        (buf.GetFormat() != GPU_DBG_FORMAT_8888 && buf.GetFormat() != GPU_DBG_FORMAT_8888_BGRA))
        abort();
    std::vector<u32> pixels(480 * 272);
    for (int y = 0; y < 272; ++y) {
        unsigned row = buf.GetFlipped() ? 271 - y : y;
        memcpy(&pixels[y * 480], buf.GetData() + row * buf.GetStride() * 4, 480 * 4);
    }
    digest("picture", pixels.data(), pixels.size() * 4);
    digest("sound", audio.data(), audio.size() * sizeof(s32));
    fprintf(stderr, "BIRD_PCM %u %d %d\n", index, (int)buf.GetFormat(),
            (int)std::any_of(audio.begin(), audio.end(), [](s32 x) { return x != 0; }));
    digest("ram", Memory::GetPointerUnchecked(PSP_GetKernelMemoryBase()), Memory::g_MemorySize);
    digest("vram", Memory::GetPointerUnchecked(PSP_GetVidMemBase()), 0x200000);
    digest("scratch", Memory::GetPointerUnchecked(PSP_GetScratchpadMemoryBase()), 0x4000);
    digest("gpr", mips->r, sizeof mips->r);
    digest("fpr", mips->fi, sizeof mips->fi);
    digest("vfpu", mips->vi, sizeof mips->vi);
    digest("prefix", mips->vfpuCtrl, sizeof mips->vfpuCtrl);
    const u32 control[] = {mips->pc, mips->lo, mips->hi, mips->fcr31, mips->fpcond, address};
    digest("control", control, sizeof control);
}

static void present(MIPSState *mips, u32 address, int stride, int format) {
    if ((!measure && !check) || !address)
        return;
    if (g_Config.iSkipGPUReadbackMode != 1) {
        fprintf(stderr, "Expected SkipGPUReadbackMode=1 (use --appendconfig)\n");
        abort();
    }
    if (index > 16 || stride != 512 || format != GE_FORMAT_8888)
        abort();
    // The initial sceGuDisplay sets the back buffer, before any measured work.
    if (index) {
        birdMark(2, 0);
        if (measure) {
            uint64_t w = now(CLOCK_MONOTONIC) - wall;
            uint64_t c = now(CLOCK_THREAD_CPUTIME_ID) - cpu;
            fprintf(stderr, "BIRD_TIME %u %llu %llu\n", index,
                    (unsigned long long)w, (unsigned long long)c);
        }
        if (check)
            snapshot(mips, address);
    }
    audio.clear();
    if (++index <= 16) {
        cpu = now(CLOCK_THREAD_CPUTIME_ID);
        wall = now(CLOCK_MONOTONIC);
        birdMark(2, index);
    }
}
}

void birdSamples(const s32 *samples, int pairs) {
    using namespace BirdCapture;
    if (check && BirdCapture::index && BirdCapture::index <= 16)
        audio.insert(audio.end(), samples, samples + pairs * 2);
}
