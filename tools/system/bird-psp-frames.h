/* A resume point as several zstd frames of 8 MB, with their sizes in front in a frame that
 * zstd skips. Every PPSSPP reads such a state as before, one frame after the other. Ours
 * unpacks them side by side, because a game that opens waits for its point.
 * Included by Serializer.cpp. bird-psp-write.h writes the list. */
#include <atomic>
#include <thread>
#include <zstd.h>
#include <unistd.h>

struct BirdFrames {
    u32 magic, length;              // a frame to skip, and what follows of it
    char tag[8];
    u32 each, count, packed[32];    // bytes in every frame but the last, and what each takes in the file
};
static const char birdFramesTag[8] = { 'B', 'I', 'R', 'D', 'F', 'R', 'M', '1' };

static BirdFrames BirdFramesFor(size_t size) {
    BirdFrames list{};
    list.magic = ZSTD_MAGIC_SKIPPABLE_START + 11;
    list.length = sizeof(list) - 8;
    memcpy(list.tag, birdFramesTag, sizeof(list.tag));
    list.each = (u32)std::max((size_t)8 << 20, (size + 31) / 32);
    list.count = (u32)((size + list.each - 1) / list.each);
    return list;
}

static bool BirdUnpackFrame(ZSTD_DCtx *ctx, std::vector<u8> &in, int fd, off_t at, size_t left, u8 *out, size_t size) {
    ZSTD_outBuffer to{ out, size, 0 };
    size_t ret = 1;
    ZSTD_DCtx_reset(ctx, ZSTD_reset_session_only);
    while (left) {
        ssize_t n = pread(fd, in.data(), std::min(left, in.size()), at);
        if (n < 0 && errno == EINTR)
            continue;
        if (n <= 0)
            return false;
        at += n;
        left -= n;
        for (ZSTD_inBuffer from{ in.data(), (size_t)n, 0 }; from.pos < from.size;) {
            const size_t before = from.pos + to.pos;
            ret = ZSTD_decompressStream(ctx, &to, &from);
            if (ZSTD_isError(ret) || from.pos + to.pos == before)
                return false;
        }
    }
    return !ret && to.pos == size;  // whole, and its checksum was right
}

// The whole state, or false: then the caller reads it the ordinary way, which also judges a damaged one.
static bool BirdUnpack(FILE *file, off_t at, size_t length, u8 *out, size_t size) {
    const int fd = fileno(file);
    const BirdFrames plain = BirdFramesFor(size);
    BirdFrames list;
    if (length < sizeof(list) || pread(fd, &list, sizeof(list), at) != (ssize_t)sizeof(list) ||
        memcmp(&list, &plain, offsetof(BirdFrames, packed)))
        return false;
    off_t from[33] = { at + (off_t)sizeof(list) };
    for (u32 i = 0; i < list.count; i++)
        from[i + 1] = from[i] + list.packed[i];
    if (from[list.count] != at + (off_t)length)
        return false;
    std::atomic<u32> next{ 0 };
    std::atomic<bool> good{ true };
    auto work = [&] {
        ZSTD_DCtx *ctx = ZSTD_createDCtx();
        std::vector<u8> in(ZSTD_DStreamInSize());
        for (u32 i; ctx && good && (i = next++) < list.count;) {
            const size_t start = (size_t)i * list.each;
            if (!BirdUnpackFrame(ctx, in, fd, from[i], list.packed[i], out + start, std::min(size - start, (size_t)list.each)))
                good = false;
        }
        if (!ctx)
            good = false;
        ZSTD_freeDCtx(ctx);
    };
    // One core stays free for the game's own start. They have the priority of the thread that asks.
    std::thread others[2];
    for (std::thread &other : others)
        other = std::thread(work);
    work();
    for (std::thread &other : others)
        other.join();
    return good;
}
