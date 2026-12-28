// SPDX-License-Identifier: GPL-2.0-or-later
// Optional PPSSPPUnitTest entry point. Exercise the real transform and
// projection, including vertices that are later culled or clipped away.
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "GPU/GPUState.h"
#include "GPU/GPUDefinitions.h"
#include "GPU/Common/SoftwareTransformCommon.h"
#include "bird-probe.h"

namespace BirdVertices {
struct Decoded {
    float position[3], uv[2], normal[3], color[4];
};

static u32 seed = 32671;
static u32 next() {
    seed = seed * 1664525u + 1013904223u;
    return seed;
}

static float value() {
    return ((int)(next() >> 8) - 8388608) * (1.0f / 8388608.0f);
}

static bool checkColors() {
    for (u32 i = 0; i < 256; i++) {
        u32 rgba = i | ((255 - i) << 8) | (((i + 57) & 255) << 16) | (((3 * i) & 255) << 24);
        Vec4f color;
        Vec4F32::LoadU8Norm((const u8 *)&rgba).Store(color.AsArray());
        if (color.ToRGBA() != rgba || Vec4f::FromRGBA(rgba).ToRGBA() != rgba)
            return false;
    }
    return true;
}

static bool draw(std::FILE *file, int variant, int &vertices, int &clipped) {
    constexpr int count = 33;
    Decoded input[count]{};
    TransformedVertex output[2 * count]{};
    static_assert(sizeof(TransformedVertex) == 40);
    u16 indices[3 * count]{};
    for (int i = 0; i < count; ++i) {
        auto &v = input[i];
        for (float &x : v.position) x = value();
        for (float &x : v.uv) x = value();
        for (float &x : v.normal) x = i ? value() : 0.0f;
        for (float &x : v.color) x = value() + 0.5f;
        indices[i] = i;
    }
    // Cartesian product of four normal and three color formats, UV presence,
    // UV generation and projection modes, reversal, lighting, lmode and clipping.
    const u8 normals[] = {0, DEC_S8_3, DEC_S16_3, DEC_FLOAT_3};
    const u8 colors[] = {0, DEC_U8_4, DEC_FLOAT_4};
    int nrm = variant % 4;
    int color = variant / 4 % 3;
    int mode = variant / 12;
    DecVtxFormat fmt{};
    fmt.posoff = offsetof(Decoded, position);
    fmt.uvfmt = (mode & 1) ? DEC_FLOAT_2 : 0;
    fmt.uvoff = offsetof(Decoded, uv);
    fmt.nrmfmt = normals[nrm];
    fmt.nrmoff = offsetof(Decoded, normal);
    fmt.c0fmt = colors[color];
    fmt.c0off = offsetof(Decoded, color);
    fmt.stride = sizeof(Decoded);
    fmt.ComputeID();
    u32 type = GE_VTYPE_POS_FLOAT | (nrm << GE_VTYPE_NRM_SHIFT);
    if (fmt.uvfmt) type |= GE_VTYPE_TC_FLOAT;
    if (color) type |= GE_VTYPE_COL_8888;
    gstate.vertType = type;
    gstate.texmapmode = ((mode >> 1) & 3) | (((mode >> 3) & 3) << 8);
    gstate.reversenormals = (mode >> 5) & 1;
    gstate.lightingEnable = (mode >> 6) & 1;
    gstate.lmode = (mode >> 7) & 1;
    gstate.depthClipEnable = (mode >> 8) & 1;
    gstate.lightEnable[0] = gstate.lightEnable[1] = 1;
    gstate.texshade = 1 << 8;
    gstate.materialambient = next() & 0xffffff;
    gstate.materialalpha = next() >> 24;
    gstate.materialdiffuse = next() & 0xffffff;
    gstate.materialspecular = next() & 0xffffff;
    gstate.materialspecularcoef = toFloat24(3.0f);
    gstate.materialupdate = next() & 7;
    gstate.ambientalpha = 255;
    gstate.ambientcolor = 0x333333;
    for (int i = 0; i < 12; ++i) {
        gstate.lpos[i] = toFloat24(value());
        gstate.lcolor[i] = next() & 0xffffff;
        gstate.worldMatrix[i] = value();
        gstate.viewMatrix[i] = value();
        gstate.tgenMatrix[i] = value();
    }
    for (int i = 0; i < 16; i++)
        gstate.projMatrix[i] = value() * (i % 4 == 3 ? 0.0625f : 1.0f);
    gstate.projMatrix[15] = 1.0f;
    gstate.viewportxscale = toFloat24(240.0f);
    gstate.viewportyscale = toFloat24(-136.0f);
    gstate.viewportxcenter = gstate.viewportycenter = toFloat24(2048.0f);
    gstate.viewportzscale = toFloat24(30000.0f);
    gstate.viewportzcenter = toFloat24(32000.0f);
    gstate.maxz = 65535;
    gstate.fog1 = toFloat24(value());
    gstate.fog2 = toFloat24(value());
    gstate.texsize[0] = 0x0807;
    gstate_c.curTextureWidth = gstate_c.curTextureHeight = 256;

    u16 *inds = indices;
    SoftwareTransformParams params{};
    params.decoded = (u8 *)input;
    params.transformed = output;
    params.trianglesReversed = (variant & 1) != 0;
#ifdef BIRD_TEST_PROJECT
    params.projectToOutput = true;
    TransformedVertex projected[2 * count + 2];
    std::memset(projected, 0xbd, sizeof(projected));
#endif
    SoftwareTransformResult result{};
    // Group only the call, excluding random input generation and output.
    // Color format varies fastest, then lighting, then presence of normals.
    birdMark(2, 1 + color + 3 * gstate.lightingEnable + 6 * (nrm != 0));
    auto action = RunSoftwareTransform(params, GE_PRIM_TRIANGLES, type, fmt, count,
                                       2 * count, count, inds, 3 * count, &result);
#ifdef BIRD_TEST_PROJECT
    if (action == SW_DRAW_INDEXED && result.drawVertexCount > 0 && result.drawVertexCount <= 2 * count)
        ProjectToOutput(result.drawBuffer, projected + 1, result.drawVertexCount);
#endif
    birdMark(2, 0);
    int nv = result.drawVertexCount, ni = result.drawIndexCount;
    if (action != SW_DRAW_INDEXED || result.drawBuffer != output || inds != indices + count ||
        nv < count || nv > 2 * count || ni < 0 || ni > 2 * count || ni % 3)
        return false;
    for (int i = 0; i < ni; ++i)
        if (inds[i] >= nv)
            return false;
    const TransformedVertex *payload = output;
#ifdef BIRD_TEST_PROJECT
    payload = projected + 1;
    const u8 *bytes = (const u8 *)projected;
    for (size_t i = 0; i < sizeof(projected); ++i) {
        if (i / sizeof(projected[0]) == 0 || i / sizeof(projected[0]) > (size_t)nv) {
            if (bytes[i] != 0xbd)
                return false;
        }
    }
#endif
    vertices += nv;
    clipped += result.stats.clippedTriangles;
    const u32 stats[] = {(u32)nv, (u32)ni, result.stats.clippedTriangles,
                         result.stats.culledTrianglesNear, result.stats.culledTrianglesFar};
    return std::fwrite(stats, sizeof stats, 1, file) == 1 &&
           std::fwrite(payload, sizeof payload[0], nv, file) == (size_t)nv &&
           std::fwrite(inds, sizeof indices[0], ni, file) == (size_t)ni;
}

static int run(const char *path) {
    if (!checkColors())
        return 1;
    auto *file = std::fopen(path, "wbx");
    if (!file)
        return 2;
    int vertices = 0, clipped = 0;
    for (int variant = 0; variant < 6144; ++variant) {
        if (!draw(file, variant, vertices, clipped))
            return 1;
    }
    std::printf("6144 draws, %d vertices, %d clipped triangles\n", vertices, clipped);
    return std::fclose(file) || !clipped;
}
}
