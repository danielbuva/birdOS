#pragma once

#include <dirent.h>
#include <list>
#include <string>
#include <sys/sendfile.h>
#include <vector>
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
// A note beside the folders names the files while they move, so what a crash
// or a power cut interrupts there is finished before the next game starts.
// Without a whole note none had moved yet, and the old save is still whole.
#define BIRD_SAVE_NOTE "/.bird-save-note"

static inline bool BirdSyncFolder(const std::string &folder) {
    int fd = open(folder.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    return fd >= 0 && bird_save_sync(fd);
}

// `saves` holds all the folders. The note is a folder, then pairs of names:
// the file as written and what it becomes. Every name ends with a zero, and
// so does the empty one behind the last pair.
static inline void BirdFinishSave(const std::string &saves) {
    const std::string note = saves + BIRD_SAVE_NOTE;
    int fd = open(note.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return;
    std::string text(65536, 0);
    ssize_t n = read(fd, &text[0], text.size());
    close(fd);
    text.resize(n > 0 ? n : 0);
    std::vector<std::string> names;
    for (size_t at = 0, end; (end = text.find('\0', at)) != text.npos; at = end + 1)
        names.push_back(text.substr(at, end - at));
    bool whole = names.size() > 3 && names.size() % 2 == 0 && names.back().empty();
    for (size_t i = 0; i < names.size(); i++)
        whole = whole && names[i].empty() == (i + 1 == names.size()) && names[i].find('/') == names[i].npos;
    if (whole) {
        const std::string folder = saves + "/" + names[0];
        for (size_t i = 1; i + 1 < names.size(); i += 2) {
            const std::string from = folder + "/" + names[i], to = folder + "/" + names[i + 1];
            if (names[i].compare(0, 11, ".bird-save-") || (rename(from.c_str(), to.c_str()) && errno != ENOENT))
                return;
        }
        if (!BirdSyncFolder(folder))
            return;
    }
    unlink(note.c_str());
}

class BirdSaveFiles {
    struct File {
        std::string path;
        bird_save *out;
    };
    std::string saves, name, dir;
    std::list<File> files;
    bool ok = true;

    // One file is replaced in one step and needs no note.
    bool Note() {
        std::string text = name + '\0';
        size_t moves = 0;
        for (auto f = files.rbegin(); f != files.rend(); ++f) {
            if (f->out) {
                text += strrchr(f->out->stage, '/') + 1 + std::string(1, '\0') + f->path.substr(dir.size()) + '\0';
                moves++;
            }
        }
        if (moves < 2)
            return false;
        text += '\0';
        int fd = -1;
        ok = ok && BirdSyncFolder(dir) &&
             (fd = open((saves + BIRD_SAVE_NOTE).c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644)) >= 0 &&
             write(fd, text.data(), text.size()) == (ssize_t)text.size() && !fsync(fd);
        if (fd >= 0)
            ok = !close(fd) && BirdSyncFolder(saves) && ok;
        return true;
    }

public:
    BirdSaveFiles(const std::string &all, const std::string &folder) : saves(all), name(folder), dir(all + "/" + folder + "/") {
        BirdFinishSave(saves);
        if (DIR *d = opendir(dir.c_str())) {
            while (dirent *e = readdir(d))      // what a power cut left behind
                if (!strncmp(e->d_name, ".bird-save-", 11))
                    unlinkat(dirfd(d), e->d_name, 0);
            closedir(d);
        }
    }
    BirdSaveFiles(const BirdSaveFiles &) = delete;
    ~BirdSaveFiles() { ok = false; Publish(); }

    void Add(const std::string &file, const uint8_t *data, size_t size) {
        for (auto &f : files) {
            if (f.path == dir + file) {
                bird_save_end(f.out, false, nullptr);
                f.out = nullptr;
            }
        }
        files.push_back({ dir + file, nullptr });
        bird_save *out = files.back().out = bird_save_begin(files.back().path.c_str(), false);
        if (out)
            out->allow_empty = !size;
        ok = ok && out && (!size || bird_save_chunk(out, data, size)) && !fsync(out->fd);
    }

    bool Publish() {
        bool noted = ok && Note();
        for (; !files.empty(); files.pop_back()) {
            if (files.back().out)
                ok = bird_save_end(files.back().out, ok, nullptr) && ok;
        }
        if (noted)
            unlink((saves + BIRD_SAVE_NOTE).c_str());
        return ok;
    }
};
