// SPDX-License-Identifier: GPL-2.0-or-later
// Optional PPSSPPUnitTest entry point. Call the generated function directly,
// so a fallback decoder cannot make a comparison pass without testing the JIT.
#pragma once
#include <cstdio>
#include <cstring>
#include <vector>
#include "GPU/GPUState.h"
#include "GPU/Common/VertexDecoderCommon.h"
#include "bird-probe.h"

namespace BirdDecode {
static u32 seed = 0x61736466;
static u32 next() {
    seed = 1664525u * seed + 1013904223u;
    return seed;
}

static float value() {
    return ((int)(next() >> 8) - 8388608) * (1.0f / 8388608.0f);
}

static void store(u8 *p, int type, float v) {
    if (type == 3)
        std::memcpy(p, &v, sizeof v);
    else if (type == 2) {
        u16 s = (u16)next();
        std::memcpy(p, &s, sizeof s);
    } else
        *p = (u8)(next() >> 24);
}

static bool test(std::FILE *file, VertexDecoderJitCache &cache, int n, int w, int pos) {
    const u32 format = GE_VTYPE_TC_16BIT | GE_VTYPE_COL_8888 |
        (pos << GE_VTYPE_POS_SHIFT) | (pos << GE_VTYPE_NRM_SHIFT) |
        (w << GE_VTYPE_WEIGHT_SHIFT) | ((n - 1) << GE_VTYPE_WEIGHTCOUNT_SHIFT);
    VertexDecoder dec;
    dec.SetVertexType(format, {}, &cache);
    if (!dec.skinInDecode || !dec.jitted_ || dec.jittedSize_ <= 0 || dec.nweights != n)
        return false;
    const UVScale scale{1.25f, 0.625f, -0.25f, 0.5f};
    for (int count : {1, 257}) {
        for (float &x : gstate.boneMatrix)
            x = value();
        // The decoder explicitly permits an extra vertex plus 16 bytes.
        std::vector<u8> src(count * dec.VertexSize() + 256, 0);
        std::vector<u8> dst(count * dec.decFmt.stride + 256, 0xcd);
        for (int i = 0; i < count; ++i) {
            u8 *p = src.data() + i * dec.VertexSize();
            for (int j = 0; j < n; ++j) {
                if (i % 7 || i % n == j)
                    store(p + dec.weightoff + (j << (w - 1)), w, value() + 1.0f);
            }
            for (int j = 0; j < 4; ++j) {
                p[dec.tcoff + j] = (u8)(next() >> 24);
                p[dec.coloff + j] = (u8)(next() >> 24);
            }
            for (int j = 0; j < 3; ++j) {
                store(p + dec.nrmoff + (j << (pos - 1)), pos, value());
                store(p + dec.posoff + (j << (pos - 1)), pos, value());
            }
        }
        gstate_c.vertexFullAlpha = true;
        birdMark(2, n + (count == 1 ? 0 : 8));
        {
            BirdScope<BirdVertex> scope;
            dec.jitted_(src.data(), dst.data(), count, &scale);
        }
        birdMark(2, 0);
        const u32 meta[] = {format, (u32)count, dec.decFmt.stride, gstate_c.vertexFullAlpha};
        if (std::fwrite(meta, sizeof meta, 1, file) != 1 ||
            std::fwrite(dst.data(), 1, dst.size(), file) != dst.size())
            return false;
    }
    return true;
}

static int run(const char *path) {
    auto *file = std::fopen(path, "wbx");
    if (!file)
        return 2;
    VertexDecoderJitCache cache;
    for (int n = 1; n <= 8; ++n)
        for (int w = 1; w <= 3; ++w)
            for (int pos = 1; pos <= 3; ++pos)
                if (!test(file, cache, n, w, pos))
                    return 1;
    std::printf("72 generated decoders, 144 calls, 18576 vertices\n");
    return std::fclose(file);
}
}
