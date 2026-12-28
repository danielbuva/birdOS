// SPDX-License-Identifier: GPL-2.0-or-later
// The real software transform, with independent checks on the expanded draw.
#pragma once

#include <cstddef>
#include <cstdio>
#include <cstring>
#include <vector>
#include "Core/Config.h"
#include "Core/System.h"
#include "bird-vertices.h"

namespace BirdRectangles {
struct Input {
    float xyz[3];
    float uv[2];
    u32 color;
};

struct Totals {
    int draws = 0, rejected = 0, locked = 0, mapped = 0, snapped = 0;
    int vertices = 0, indices = 0;
};

static bool draw(std::FILE *file, unsigned mode, int n, int limit, Totals &totals) {
    const bool through = !(mode & 1);
    const bool texture = (mode & 2) != 0;
    const bool color = (mode & 4) != 0;
    const int pairs = n / 2;
    const int capacity = pairs * 4;
    const int slots = n + pairs * 6;
    std::vector<Input> input(n + 1);
    std::vector<TransformedVertex> transformed(n + 1), expanded(capacity + 2);
    std::vector<u16> elements(slots + 2, 0xffff);
    std::memset(transformed.data(), 0xa5, transformed.size() * sizeof(TransformedVertex));
    std::memset(expanded.data(), 0xcd, expanded.size() * sizeof(TransformedVertex));
    DecVtxFormat fmt{};
    fmt.stride = sizeof(Input);
    fmt.posoff = offsetof(Input, xyz);
    fmt.uvfmt = texture ? DEC_FLOAT_2 : 0;
    fmt.uvoff = offsetof(Input, uv);
    fmt.c0fmt = color ? DEC_U8_4 : 0;
    fmt.c0off = offsetof(Input, color);
    fmt.ComputeID();
    u32 type = GE_VTYPE_POS_FLOAT | (through ? GE_VTYPE_THROUGH : 0) |
        (texture ? GE_VTYPE_TC_FLOAT : 0) | (color ? GE_VTYPE_COL_8888 : 0);
    gstate.vertType = type;
    // Configure this test process's mutable CoreParameter without a title or an INI.
    auto &flags = const_cast<CompatFlags &>(PSP_CoreParameter().compat.flags());
    flags.SnapHalfPixelSprites = (mode & 8) != 0;
    const float border[] = {0.0f, 1.0f, -1.0f, 0.25f};
    flags.SpriteBorderFix = border[(mode >> 8) & 3];
    g_Config.bSmart2DTexFiltering = (mode & 16) != 0;
    gstate.texfilter = (mode & 32) ? 0x100 : 0;
    gstate.textureMapEnable = texture;
    gstate.alphaBlendEnable = 1;
    gstate.texfunc = 0x100;
    gstate.texsize[0] = 0x0708;
    gstate_c.curTextureWidth = 256;
    gstate_c.curTextureHeight = 128;
    gstate_c.curTextureXOffset = (mode >> 8) & 3;
    gstate_c.shaderDepalMode = (mode & 64) ? ShaderDepalMode::CLUT8 : ShaderDepalMode::OFF;
    gstate_c.depalTextureFormat = (mode & 128) ? GE_FORMAT_8888 : GE_FORMAT_565;
    gstate.materialambient = 0x123456;
    gstate.materialalpha = 255;
    gstate.worldMatrix[0] = gstate.worldMatrix[4] = gstate.worldMatrix[8] = 1.0f;
    gstate.viewMatrix[0] = gstate.viewMatrix[4] = gstate.viewMatrix[8] = 1.0f;
    gstate.projMatrix[0] = gstate.projMatrix[5] = gstate.projMatrix[10] = gstate.projMatrix[15] = 1.0f;
    gstate.viewportxscale = gstate.viewportxcenter = toFloat24(240.0f);
    gstate.viewportyscale = gstate.viewportycenter = toFloat24(136.0f);
    gstate.viewportzscale = gstate.viewportzcenter = toFloat24(32000.0f);
    gstate.maxz = 65535;

    for (int i = 0; i < n; ++i) {
        const int pair = i / 2;
        const int axis = (pair + (mode >> 10)) & 3;
        const float x = (i & 1) ? (axis & 1 ? -7.f : 7.f) : 0;
        const float y = (i & 1) ? (axis & 2 ? -23.f : 23.f) : 0;
        auto &v = input[i];
        v.xyz[0] = through ? 12.5f + x : (pair == 4 ? 50.0f : x / 10.f);
        v.xyz[1] = through ? 24.5f + y : y / 25.f;
        v.xyz[2] = through ? (float)((i * 971) % 70000 - 4) : 0.25f;
        v.uv[0] = x * (float)(1 << ((pair + (mode >> 8)) % 3)) + (pair % 5) * 0.125f;
        v.uv[1] = y + 0.25f;
        v.color = BirdVertices::next();
        elements[1 + i] = (i < 2 * pairs && (mode & 128)) ? (u16)(((pairs - 1 - pair) * 2) + (i & 1)) : (u16)i;
    }
    SoftwareTransformParams params{};
    params.decoded = (u8 *)input.data();
    params.transformed = transformed.data();
    params.transformedExpanded = expanded.data() + 1;
    SoftwareTransformResult result{};
    u16 *inds = elements.data() + 1;
    const int group = (through ? 1 : 4) + (n == 2 ? 0 : n == 14 ? 1 : 2);
    birdMark(2, limit || n > 15 ? 7 : group);
    const auto action = RunSoftwareTransform(params, GE_PRIM_RECTANGLES, type, fmt, n,
        capacity - (limit == 1), n, inds, slots - (limit == 2), &result);
    birdMark(2, 0);
    const int nv = result.drawVertexCount, ni = result.drawIndexCount;
    if (limit) {
        if (action != SW_CULLED || nv || ni || result.drawBuffer || inds != elements.data() + 1)
            return false;
        ++totals.rejected;
    } else {
        if (action != SW_DRAW_INDEXED || result.drawBuffer != params.transformedExpanded ||
                inds != elements.data() + 1 + 2 * pairs || nv < 0 || nv > capacity || nv % 4 ||
                (through && nv != capacity) || ni != (nv / 4) * 6)
            return false;
        constexpr int corners[] = {0, 1, 2, 3, 0, 2};
        for (int i = 0; i < ni; ++i)
            if (inds[i] != (i / 6) * 4 + corners[i % 6])
                return false;
        if (through && texture && flags.SnapHalfPixelSprites && n == 2 &&
                ((mode >> 10) & 3) == 0 && result.drawBuffer[0].x == 19.f)
            ++totals.snapped;
        totals.locked += gstate_c.nextDepalLockedByte != 0;
        totals.mapped += result.pixelMapped;
        totals.vertices += nv;
        totals.indices += ni;
        ++totals.draws;
    }
    TransformedVertex guard;
    std::memset(&guard, 0xcd, sizeof guard);
    if (std::memcmp(&guard, expanded.data(), sizeof guard) ||
            std::memcmp(&guard, &expanded[nv + 1], sizeof guard) ||
            elements.front() != 0xffff || elements.back() != 0xffff)
        return false;
    const u32 metadata[] = {mode, (u32)n, (u32)limit, (u32)action, (u32)nv, (u32)ni,
        result.pixelMapped, gstate_c.nextDepalLockedByte};
    return std::fwrite(metadata, sizeof metadata, 1, file) == 1 &&
        std::fwrite(expanded.data() + 1, sizeof(TransformedVertex), nv, file) == (size_t)nv &&
        std::fwrite(inds, sizeof(u16), ni, file) == (size_t)ni;
}

static int run(const char *path) {
    auto *file = std::fopen(path, "wbx");
    if (!file)
        return 2;
    Totals t;
    for (unsigned mode = 0; mode < 4096; ++mode) {
        for (int n : {2, 14, 15}) {
            if (!draw(file, mode, n, 0, t)) {
                std::fprintf(stderr, "rectangle mismatch in mode %u, size %d\n", mode, n);
                return 1;
            }
        }
    }
    for (int limit = 0; limit < 3; ++limit)
        if (!draw(file, 254, 32768, limit, t))
            return 1;
    std::printf("draws %d rejected %d vertices %d indices %d snapped %d pixel-mapped %d locked %d\n",
        t.draws, t.rejected, t.vertices, t.indices, t.snapped, t.mapped, t.locked);
    return std::fclose(file) || t.draws != 12289 || t.rejected != 2 || !t.snapped || !t.locked || !t.mapped;
}
}
