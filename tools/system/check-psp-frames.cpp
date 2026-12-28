// The frames of a resume point (bird-psp-frames.h): unpacked side by side as zstd itself reads them,
// and never taken for whole when a byte is wrong. Run by test-psp-frames.py.
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
typedef uint8_t u8;
typedef uint32_t u32;
#include "bird-psp-frames.h"

// As bird-psp-write.h does it.
static std::vector<u8> pack(const std::vector<u8> &data) {
    BirdFrames list = BirdFramesFor(data.size());
    std::vector<u8> out(sizeof(list));
    ZSTD_CCtx *ctx = ZSTD_createCCtx();
    ZSTD_CCtx_setParameter(ctx, ZSTD_c_compressionLevel, 1);
    ZSTD_CCtx_setParameter(ctx, ZSTD_c_checksumFlag, 1);
    for (u32 i = 0; i < list.count; i++) {
        const size_t start = (size_t)i * list.each, n = std::min(data.size() - start, (size_t)list.each), at = out.size();
        out.resize(at + ZSTD_compressBound(n));
        list.packed[i] = (u32)ZSTD_compress2(ctx, out.data() + at, out.size() - at, data.data() + start, n);
        assert(!ZSTD_isError(list.packed[i]));
        out.resize(at + list.packed[i]);
    }
    ZSTD_freeCCtx(ctx);
    memcpy(out.data(), &list, sizeof(list));
    return out;
}

static bool unpack(const std::vector<u8> &file, std::vector<u8> &out) {
    FILE *f = tmpfile();
    const size_t head = 180;
    std::vector<u8> before(head, 7);
    assert(f && fwrite(before.data(), 1, head, f) == head && fwrite(file.data(), 1, file.size(), f) == file.size() && !fflush(f));
    bool ok = BirdUnpack(f, head, file.size(), out.data(), out.size());
    fclose(f);
    return ok;
}

static bool ordinary(const std::vector<u8> &file, std::vector<u8> &out) {
    return ZSTD_decompress(out.data(), out.size(), file.data(), file.size()) == out.size();
}

int main() {
    const size_t mb = 1 << 20;
    int refused = 0, whole = 0;
    for (size_t size : { (size_t)1, mb, 8 * mb - 1, 8 * mb, 8 * mb + 1, 37 * mb + 12345, 256 * mb - 3 }) {
        // Memory of a game: empty stretches, tables, and what doesn't pack.
        std::vector<u8> data(size), out(size), plain(size);
        u32 x = 1;
        for (size_t i = 0; i < size; i++) {
            const size_t kind = (i >> 16) % 5;
            if (kind == 1)
                data[i] = (u8)(i * i >> 9);
            else if (kind == 2)
                data[i] = (u8)((x = x * 1664525 + 1013904223) >> 24);
        }
        std::vector<u8> file = pack(data);
        assert(unpack(file, out) && out == data);
        assert(ordinary(file, plain) && plain == data);
        if (size != 37 * mb + 12345)
            continue;
        // One wrong bit anywhere, the list too: refused, or the data is right all the same.
        for (size_t i = 0; i < 400; i++) {
            const size_t at = i < 160 ? i : (size_t)(((uint64_t)i * 2654435761u) % file.size());
            file[at] ^= 1 << i % 8;
            std::fill(out.begin(), out.end(), 1);
            if (unpack(file, out))
                assert(out == data), whole++;
            else
                refused++;
            file[at] ^= 1 << i % 8;
        }
        for (size_t cut : { (size_t)1, (size_t)99, file.size() / 2, file.size() - 40 }) {
            std::vector<u8> part(file.begin(), file.end() - cut), more(file);
            more.insert(more.end(), cut, 0);
            assert(!unpack(part, out) && !unpack(more, out));
        }
        // An older point is one frame without the list: not for us, and that is said at once.
        std::vector<u8> old(ZSTD_compressBound(size));
        old.resize(ZSTD_compress(old.data(), old.size(), data.data(), size, 1));
        assert(!unpack(old, out) && ordinary(old, plain) && plain == data);
        std::vector<u8> less(size - 1), again(size + 1);
        assert(!unpack(file, less) && !unpack(file, again));
        assert(unpack(file, out) && out == data);
    }
    printf("ok - points in frames: whole ones alike, %d damaged ones refused, %d bits that don't matter\n", refused, whole);
}
