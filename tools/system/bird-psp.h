#pragma once

#include <dirent.h>
#include <list>
#include <string>
#include <sys/sendfile.h>
#include "Common/Crypto/sha256.h"
#define BIRD_SAVE_RAW
#define BIRD_SAVE_EMPTY
#include "bird-save.h"

// The exact start path is available to both pause and hotkeys. Never infer
// ownership of old basename slots, or read an entire disc at launch.
static inline std::string BirdSlotPrefix(const std::string &path) {
    sha256_context ctx;
    uint8_t digest[32];
    sha256_starts(&ctx);
    sha256_update(&ctx, reinterpret_cast<const uint8_t *>(path.data()), path.size());
    sha256_finish(&ctx, digest);
    std::string key;
    key.reserve(64);
    constexpr char hex[] = "0123456789abcdef";
    for (auto b : digest) {
        key += hex[b >> 4];
        key += hex[b & 15];
    }
    return key;
}

static inline bool BirdCopyState(const char *from, int dest) {
    int fd = open(from, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0)
        return false;
    struct stat st;
    bool ok = !fstat(fd, &st) && S_ISREG(st.st_mode) && st.st_size > 0;
    if (ok) {
        off_t left = st.st_size;
        while (left) {
            ssize_t n = sendfile(dest, fd, nullptr, left);
            if (n < 0 && errno == EINTR)
                continue;
            if (n <= 0) {
                ok = false;
                break;
            }
            left -= n;
        }
    }
    return !close(fd) && ok;
}

// Keep live and Undo readable throughout staging. A leftover .previous
// belongs to recovery, never overwrite it. exFAT cannot make hard links.
static inline bool BirdKeepPrevious(const char *live, const char *previous) {
    if (!link(live, previous))
        return true;
    if (errno != EPERM && errno != EOPNOTSUPP && errno != ENOSYS)
        return false;
    int fd = open(previous, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (fd < 0)
        return false;
    bool ok = BirdCopyState(live, fd) && !fsync(fd);
    if (!close(fd) && ok)
        return true;
    unlink(previous);
    return false;
}

static inline bool BirdPublishState(bird_save *out, bool complete, const char *undo) {
    if (!out || !complete || !undo || !out->inode)
        return bird_save_end(out, complete, nullptr);

    const char *live = out->target;
    std::string backup = std::string(live) + ".previous";
    const char *previous = backup.c_str();
    struct stat st;
    int dir = bird_save_parent(backup.data());
    if (dir < 0 || out->resolved ||
        (lstat(undo, &st) ? errno != ENOENT : !S_ISREG(st.st_mode) || st.st_nlink != 1) ||
        !BirdKeepPrevious(live, previous)) {
        if (dir >= 0)
            close(dir);
        return bird_save_end(out, false, nullptr);
    }
    auto result = bird_save_publish(out, true, nullptr);
    bool ok = false;
    if (result == BIRD_UNCHANGED)
        unlink(previous);
    else if (result == BIRD_COMMITTED) {
        ok = !rename(previous, undo);
        if (!ok)
            rename(previous, live);  // If rollback fails, retain both generations.
    }
    return bird_save_sync(dir) && ok;
}

static inline bool BirdUndoState(const char *live, const char *undo) {
    auto out = bird_save_begin(live, false);
    return BirdPublishState(out, out && out->inode && BirdCopyState(undo, out->fd), undo);
}

// A game's save is a folder of files that belong together. All are written
// beside the old ones and on the card before the first takes its place. The
// first one added goes last: PARAM.SFO, without which a save isn't one yet.
class BirdSaveFiles {
    struct File {
        std::string path;
        bird_save *out;
    };
    std::string dir;
    std::list<File> files;
    bool ok = true;

public:
    explicit BirdSaveFiles(const std::string &folder) : dir(folder + "/") {
        if (DIR *d = opendir(dir.c_str())) {
            while (dirent *e = readdir(d))      // what a power cut left behind
                if (!strncmp(e->d_name, ".bird-save-", 11))
                    unlinkat(dirfd(d), e->d_name, 0);
            closedir(d);
        }
    }
    BirdSaveFiles(const BirdSaveFiles &) = delete;
    ~BirdSaveFiles() { ok = false; Publish(); }

    void Add(const std::string &name, const uint8_t *data, size_t size) {
        for (auto &f : files) {
            if (f.path == dir + name) {
                bird_save_end(f.out, false, nullptr);
                f.out = nullptr;
            }
        }
        files.push_back({ dir + name, nullptr });
        bird_save *out = files.back().out = bird_save_begin(files.back().path.c_str(), false);
        if (out)
            out->allow_empty = !size;
        ok = ok && out && (!size || bird_save_chunk(out, data, size)) && !fsync(out->fd);
    }

    bool Publish() {
        for (; !files.empty(); files.pop_back()) {
            if (files.back().out)
                ok = bird_save_end(files.back().out, ok, nullptr) && ok;
        }
        return ok;
    }
};
