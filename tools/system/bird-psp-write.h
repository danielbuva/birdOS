/* "ppsspp --bird-write-save ID": put the resume point of a closed game on the
 * card, compressed. Included by Serializer.cpp, which owns the format. No
 * settings, game or display. It may be killed at any point and run again: the
 * card holds the old point or the complete new one. */
#include <csignal>
#include <sys/statvfs.h>
#include "bird-psp-job.h"

static void BirdClaimClear(const std::string &claim) {
    DIR *dir = opendir(claim.c_str());
    while (dirent *e = dir ? readdir(dir) : nullptr)
        if (*e->d_name != '.' || !strncmp(e->d_name, ".bird-save-", 11))
            unlinkat(dirfd(dir), e->d_name, 0);
    if (dir)
        closedir(dir);
}

// A point that was refused stays the person's: in the last slot while that is
// free, else beside the slots. Never more than one slot, so that saves that come
// from another handheld every day do not fill them.
static bool BirdKeepPoint(const std::string &path, unsigned slots,
                          const std::string &note) {
    const std::string tail = "_resume.ppst";
    if (path.size() <= tail.size() || path.compare(path.size() - tail.size(), tail.size(), tail))
        return false;
    std::string stem = path.substr(0, path.size() - tail.size()), to;
    struct stat st;
    // An empty file, from a power cut, has nothing to keep, and bird_save_end()
    // refuses one. Failing over it would hold up every later point.
    if (!lstat(path.c_str(), &st) && S_ISREG(st.st_mode) && !st.st_size)
        return true;
    if (slots) {
        to = stem + "_" + std::to_string(slots - 1) + ".ppst";
        if (!lstat(to.c_str(), &st)) {
            if (bird_save_same(path.c_str(), to.c_str()))
                return true;    // copied by a run that was cut
            to.clear();
        } else if (errno != ENOENT) {
            to.clear();
        }
    }
    if (to.empty())
        to = stem + "_kept.ppst";
    // A copy, not a rename: exFAT can lose a file renamed to a new name. The
    // new point replaces this one afterwards.
    bird_save *out = bird_save_begin(to.c_str(), false);
    if (out)    // before any byte, for a kill during the copy
        bird_save_note(out, note.c_str());
    bool ok = out && !stat(path.c_str(), &st) && BirdCopyState(path.c_str(), out->fd);
    const timespec times[] = { st.st_atim, st.st_mtim };    // the date the list shows
    return out && bird_save_end(out, ok && !futimens(out->fd, times), nullptr);
}

bool CChunkFileReader::BirdWritePoint(const std::string &claim) {
    bird_psp_job job;
    char path[4096], stage[4096];
    struct stat st;
    if (BirdClaimRead(claim + "/job", &job, sizeof(job)) != sizeof(job) || memcmp(job.tag, "BIRDPSP1", 8))
        return false;
    ssize_t n = BirdClaimRead(claim + "/0.path", path, sizeof(path));
    const size_t head = sizeof(SChunkHeader) + 128;
    if (n < 2 || n >= (ssize_t)sizeof(path) || *path != '/' || memchr(path, 0, n) || job.size <= head)
        return false;
    path[n] = 0;
    int fd = open((claim + "/0.data").c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    void *map = !fstat(fd, &st) && (uint64_t)st.st_size == job.size ?
        mmap(nullptr, job.size, PROT_READ, MAP_PRIVATE, fd, 0) : MAP_FAILED;
    close(fd);
    if (map == MAP_FAILED)
        return false;
    const u8 *data = (const u8 *)map;
    const size_t size = job.size - head;
    SChunkHeader header;
    memcpy(&header, data, sizeof(header));
    bool ok = header.Revision == REVISION_CURRENT && !header.Compress && header.ExpectedSize == size;
    // A killed writer leaves one unfinished file beside the state.
    n = BirdClaimRead(claim + "/stage", stage, sizeof(stage) - 1);
    if (n > 0) {
        stage[n] = 0;
        const char *leaf = strrchr(stage, '/');
        if (leaf && !strncmp(leaf, "/.bird-save-", 12))
            unlink(stage);
    }
    const std::string kept = claim + "/kept";
    if (ok && job.keep && access(kept.c_str(), F_OK)) {
        // Nothing there means that an earlier run already moved it.
        ok = lstat(path, &st) ? errno == ENOENT : BirdKeepPoint(path, job.slots, claim + "/stage");
        ok = ok && bird_save_buffer(kept.c_str(), "1", 1, false);
    }
    bird_save *out = ok ? bird_save_begin(path, false) : nullptr;
    ZSTD_CCtx *ctx = out ? ZSTD_createCCtx() : nullptr;
    std::vector<u8> piece(ZSTD_CStreamOutSize());
    if (out) {
        bird_save_note(out, (claim + "/stage").c_str());
        ok = ctx && bird_save_chunk(out, data, head);
        // The state is mostly empty memory, so the quickest level already
        // leaves little to write.
        ZSTD_CCtx_setParameter(ctx, ZSTD_c_compressionLevel, 1);
        ZSTD_CCtx_setParameter(ctx, ZSTD_c_checksumFlag, 1);
        BirdFrames list = BirdFramesFor(size);
        ok = ok && bird_save_chunk(out, &list, sizeof(list));
        size_t total = sizeof(list);
        for (u32 i = 0; i < list.count; i++) {
            const size_t start = (size_t)i * list.each;
            ZSTD_inBuffer in{ data + head + start, std::min(size - start, (size_t)list.each), 0 };
            size_t left = 1;
            ZSTD_CCtx_setPledgedSrcSize(ctx, in.size);
            while (ok && left) {
                ZSTD_outBuffer to{ piece.data(), piece.size(), 0 };
                left = ZSTD_compressStream2(ctx, &to, &in, ZSTD_e_end);
                ok = !ZSTD_isError(left) && (!to.pos || bird_save_chunk(out, piece.data(), to.pos));
                list.packed[i] += to.pos;
            }
            total += list.packed[i];
        }
        header.Compress = (int)SerializeCompressType::ZSTD;
        header.ExpectedSize = (u32)total;
        ok = ok && pwrite(out->fd, &header, sizeof(header), 0) == (ssize_t)sizeof(header) &&
            pwrite(out->fd, &list, sizeof(list), head) == (ssize_t)sizeof(list);
        ok = bird_save_end(out, ok, nullptr);
        ZSTD_freeCCtx(ctx);
    } else {
        ok = false;
    }
    munmap(map, job.size);
    if (ok && !stat((claim + "/0.path").c_str(), &st))
        BirdPointSupersede(path, st.st_mtim);
    return ok;
}

int CChunkFileReader::BirdWriteSave(const char *id) {
    if (!BirdClaimName(id))
        return 2;
    signal(SIGTERM, SIG_IGN);
    int lock = open(BIRD_SAVE_RUN "/save-writer.lock", O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
    while (lock >= 0 && flock(lock, LOCK_EX))
        if (errno != EINTR)
            return 74;
    if (lock < 0)
        return 74;
    const std::string run = BIRD_SAVE_RUN "/", claim = run + "unsaved-" + id, done = run + "done-" + id;
    bool ok = access((claim + "/job").c_str(), F_OK) != 0;  // another writer was first
    if (!ok) {
        ok = BirdWritePoint(claim);
        if (!ok)
            fprintf(stderr, "Bird save incomplete. Check %s before shutting down.\n", claim.c_str());
        // One step, so a shutdown check never sees half a claim.
        ok = ok && !rename(claim.c_str(), done.c_str());
    }
    if (ok) {
        BirdClaimClear(done);
        rmdir(done.c_str());
    }
    close(lock);
    return ok ? 0 : 74;
}

// Room for the state in RAM, next to what the running system needs. RAM that
// is short leaves no point rather than taking another program down.
static bool BirdRoom(uint64_t need) {
    FILE *f = fopen("/proc/meminfo", "re");
    char line[128];
    unsigned long long kb = 0;
    while (f && fgets(line, sizeof(line), f) && sscanf(line, "MemAvailable: %llu", &kb) != 1)
        ;
    if (f)
        fclose(f);
    struct statvfs fs;
    return kb * 1024 > need + (64 << 20) &&
        !statvfs(BIRD_SAVE_RUN, &fs) && (uint64_t)fs.f_bavail * fs.f_frsize > need;
}

u8 *CChunkFileReader::BirdMap(const std::string &file, const std::string &title, const char *gitVersion,
                              size_t size, uint64_t *total) {
    const size_t head = sizeof(SChunkHeader) + 128;
    *total = head + size;
    if (!size || *total > UINT32_MAX || !BirdRoom(*total))
        return nullptr;
    int fd = open(file.c_str(), O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0)
        return nullptr;
    void *map = ftruncate(fd, *total) ? MAP_FAILED :
        mmap(nullptr, *total, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (map == MAP_FAILED)
        return nullptr;
    SChunkHeader header{};
    header.Revision = REVISION_CURRENT;
    header.ExpectedSize = header.UncompressedSize = (u32)size;
    truncate_cpy(header.GitVersion, gitVersion);
    char text[128]{};
    truncate_cpy(text, title.c_str());
    memcpy(map, &header, sizeof(header));
    memcpy((u8 *)map + sizeof(header), text, sizeof(text));
    return (u8 *)map + head;
}

bool CChunkFileReader::BirdUnmap(u8 *data, uint64_t total) {
    return !munmap(data - sizeof(SChunkHeader) - 128, total);
}
