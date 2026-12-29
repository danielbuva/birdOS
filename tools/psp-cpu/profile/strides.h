// SPDX-License-Identifier: GPL-2.0-or-later
// Exercise the actual ARM64 decoder at both edges of a guarded page.
#pragma once

#include <sys/mman.h>
#include <unistd.h>
#include "bird-decode.h"

namespace BirdStrides {
class Page {
    const size_t size_ = (size_t)sysconf(_SC_PAGESIZE);
    u8 *base_ = (u8 *)mmap(nullptr, 3 * size_, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);

public:
    ~Page() {
        if (base_ != MAP_FAILED)
            munmap(base_, 3 * size_);
    }

    u8 *reset(size_t length, bool end) {
        if (base_ == MAP_FAILED || length + 16 > size_ ||
                mprotect(base_ + size_, size_, PROT_READ | PROT_WRITE))
            return nullptr;
        std::memset(base_ + size_, 0xcd, size_);
        return base_ + size_ + (end ? size_ - length - 16 : 0);
    }

    bool readOnly() const {
        return !mprotect(base_ + size_, size_, PROT_READ);
    }

    bool untouched(const u8 *start, size_t length) const {
        // The last original Q store also writes its fourth lane.
        for (const u8 *p = base_ + size_; p < start; ++p)
            if (*p != 0xcd)
                return false;
        for (const u8 *p = start + length + 4; p < base_ + size_ * 2; ++p)
            if (*p != 0xcd)
                return false;
        return true;
    }
};

static bool compareEdges(std::FILE *file, VertexDecoderJitCache &cache, Page &source, Page &target,
        u32 format, int group) {
    if (cache.GetSpaceLeft() < 4096)
        cache.Clear();
    VertexDecoder dec;
    dec.SetVertexType(format, {}, &cache);
    if (!dec.skinInDecode || !dec.jitted_ || dec.jittedSize_ <= 0)
        return false;
    const UVScale scale{1.25f, -0.75f, 0.125f, -0.25f};
    for (float &x : gstate.boneMatrix)
        x = BirdDecode::value();
    for (int count : {1, 33}) {
        const size_t input = count * dec.VertexSize();
        const size_t output = count * dec.decFmt.stride;
        std::vector<u8> bytes(input + 16), reference(output + 16);
        for (auto &x : bytes)
            x = BirdDecode::next() >> 24;
        bool alpha = true;
        for (int end : {0, 1}) {
            u8 *src = source.reset(input, end);
            u8 *dst = target.reset(output, end);
            if (!src || !dst)
                return false;
            std::memcpy(src, bytes.data(), bytes.size());
            if (!source.readOnly())
                return false;
            gstate_c.vertexFullAlpha = true;
            birdMark(2, group + (count == 1 ? 0 : 4) + end * 8);
            {
                BirdScope<BirdVertex> scope;
                dec.jitted_(src, dst, count, &scale);
            }
            birdMark(2, 0);
            if (!target.untouched(dst, output))
                return false;
            if (end == 0) {
                alpha = gstate_c.vertexFullAlpha;
                std::memcpy(reference.data(), dst, reference.size());
            } else if (alpha != gstate_c.vertexFullAlpha || std::memcmp(reference.data(), dst, reference.size())) {
                return false;
            }
        }
        const u32 meta[] = {format, (u32)count, dec.decFmt.stride, alpha};
        if (std::fwrite(meta, sizeof meta, 1, file) != 1 ||
                std::fwrite(reference.data(), 1, reference.size(), file) != reference.size())
            return false;
    }
    return true;
}

static int run(const char *path) {
    auto *file = std::fopen(path, "wbx");
    if (!file)
        return 2;
    Page src, dst;
    VertexDecoderJitCache cache;
    unsigned formats = 0;
    for (int mode : {GE_TEXMAP_TEXTURE_COORDS, GE_TEXMAP_ENVIRONMENT_MAP})
    for (int uv = 0; uv <= 3; ++uv)
    for (int n = 1; n <= 8; ++n)
    for (int w = 1; w <= 3; ++w)
    for (int color : {0, 4, 5, 6, 7})
    for (int normal = 0; normal <= 3; ++normal)
    for (int pos = 1; pos <= 3; ++pos) {
        const u32 format = GetVertTypeID((uv << GE_VTYPE_TC_SHIFT) | (color << GE_VTYPE_COL_SHIFT) |
            (normal << GE_VTYPE_NRM_SHIFT) | (pos << GE_VTYPE_POS_SHIFT) | (w << GE_VTYPE_WEIGHT_SHIFT) |
            ((n - 1) << GE_VTYPE_WEIGHTCOUNT_SHIFT), mode);
        const int group = !uv ? 1 : mode == GE_TEXMAP_ENVIRONMENT_MAP ? 2 : w == 3 && n >= 7 ? 3 : 4;
        if (!compareEdges(file, cache, src, dst, format, group)) {
            std::fprintf(stderr, "bad guarded format %08x\n", format);
            return 1;
        }
        ++formats;
    }
    std::printf("%u generated formats, %u calls\n", formats, formats * 4);
    return std::fclose(file);
}
}
