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
// beside the old ones before the first takes its place. The first one added goes
// last: PARAM.SFO, without which a save isn't one yet. Before any moves, a note
// beside the folders holds the whole save. What a crash, a power cut or a refusal
// interrupts is written again from there, before the next save and the next game.
// Names alone would not do: a cut in a move can lose the written file while the
// old one is still there (exfat-replace.patch).
#define BIRD_SAVE_NOTE "/.bird-save-note"
#define BIRD_SAVE_LOST "/.bird-save-lost"

struct BirdNote {
    char tag[8];    // BIRDSET1
    uint64_t size;  // of what follows: the folder, then a name, a size and the bytes for each file.
    uint64_t sum;   // Names end with a zero.
};

static inline uint64_t BirdSum(const std::string &text) {
    uint64_t sum = 0xcbf29ce484222325;
    for (unsigned char c : text)
        sum = (sum ^ c) * 0x100000001b3;
    return sum;
}

static inline bool BirdSyncFolder(const std::string &folder) {
    int fd = open(folder.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
    return fd >= 0 && bird_save_sync(fd);
}

// What a cut left beside the files. Nothing is being written there.
static inline void BirdSweep(const std::string &folder) {
    DIR *d = opendir(folder.c_str());
    while (dirent *e = d ? readdir(d) : nullptr)
        if (!strncmp(e->d_name, ".bird-save-", 11))
            unlinkat(dirfd(d), e->d_name, 0);
    if (d)
        closedir(d);
}

// The note is done. Its first bytes go before its name: a power cut can bring a
// removed file back, and an old note would then undo what was saved since.
static inline bool BirdDropNote(const std::string &saves) {
    const std::string note = saves + BIRD_SAVE_NOTE;
    const BirdNote nothing{};
    int fd = open(note.c_str(), O_WRONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return errno == ENOENT;
    bool ok = pwrite(fd, &nothing, sizeof(nothing), 0) == (ssize_t)sizeof(nothing) && !fsync(fd);
    close(fd);
    return (!unlink(note.c_str()) && BirdSyncFolder(saves)) || ok;
}

static inline bool BirdReadNote(int fd, std::string &text) {
    struct stat st;
    if (fstat(fd, &st))
        return false;
    text.resize(st.st_size);
    for (size_t at = 0; at < text.size();) {
        ssize_t n = pread(fd, &text[at], text.size() - at, at);
        if (n <= 0 && !(n < 0 && errno == EINTR))
            return false;
        at += n > 0 ? n : 0;
    }
    return true;
}

// Finish what was interrupted. `saves` holds all the folders. false: that isn't
// possible now. The note stays, and until then no save may be written.
static inline bool BirdFinishSave(const std::string &saves) {
    const std::string note = saves + BIRD_SAVE_NOTE;
    int fd = open(note.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return errno == ENOENT;
    std::string text;
    bool whole = BirdReadNote(fd, text) || BirdReadNote(fd, text) || BirdReadNote(fd, text);
    close(fd);
    if (!whole)     // The card doesn't give it back. It is kept, out of the way.
        return !rename(note.c_str(), (saves + BIRD_SAVE_LOST).c_str());
    BirdNote head{};
    if (text.size() > sizeof(head))
        memcpy(&head, text.data(), sizeof(head));
    text.erase(0, sizeof(head));
    // Cut while it was written: nothing had moved, and the old save is whole.
    if (memcmp(head.tag, "BIRDSET1", 8) || head.size != text.size() || head.sum != BirdSum(text)) {
        unlink(note.c_str());
        return true;
    }
    struct Part {
        std::string name;
        size_t at;
        uint64_t size;
    };
    std::vector<Part> parts;
    size_t at = text.find('\0') + 1;
    const std::string folder = saves + "/" + text.c_str() + "/";
    while (at < text.size()) {
        Part part{ text.c_str() + at, 0, 0 };
        at += part.name.size() + 1;
        memcpy(&part.size, &text[at], sizeof(part.size));
        part.at = at + sizeof(part.size);
        at = part.at + part.size;
        for (auto &p : parts)   // the last one of a name counts
            if (p.name == part.name)
                p.name.clear();
        parts.push_back(part);
    }
    if (bird_absent(folder.c_str()))    // deleted since
        parts.clear();
    for (; !parts.empty(); parts.pop_back()) {
        const Part &part = parts.back();
        if (part.name.empty())
            continue;
        const std::string file = folder + part.name;    // bird_save points into it
        bird_save *out = bird_save_begin(file.c_str(), false);
        if (out)
            out->allow_empty = !part.size;
        if (!bird_save_end(out, !part.size || bird_save_chunk(out, &text[part.at], part.size), nullptr))
            return false;
    }
    BirdSweep(folder);
    return BirdDropNote(saves);
}

class BirdSaveFiles {
    struct File {
        std::string path;
        bird_save *out;
    };
    std::string saves, dir, text;   // the note without its head
    std::list<File> files;
    bool ok;

    bool Note() {
        const BirdNote head{ { 'B', 'I', 'R', 'D', 'S', 'E', 'T', '1' }, text.size(), BirdSum(text) };
        int fd = open((saves + BIRD_SAVE_NOTE).c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644);
        if (fd < 0)
            return false;
        bool done = write(fd, &head, sizeof(head)) == (ssize_t)sizeof(head) &&
                    write(fd, text.data(), text.size()) == (ssize_t)text.size() && !fsync(fd);
        return !close(fd) && done && BirdSyncFolder(saves);
    }

public:
    BirdSaveFiles(const std::string &all, const std::string &folder)
        : saves(all), dir(all + "/" + folder + "/"), text(folder + '\0'), ok(BirdFinishSave(all)) {
        if (ok)
            BirdSweep(dir);
    }
    BirdSaveFiles(const BirdSaveFiles &) = delete;
    ~BirdSaveFiles() { ok = false; Publish(); }

    void Add(const std::string &file, const uint8_t *data, size_t size) {
        ok = ok && !file.empty() && file.find('/') == file.npos;
        if (!ok)
            return;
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
        ok = out && (!size || bird_save_chunk(out, data, size));
        const uint64_t bytes = size;
        text.append(file.c_str(), file.size() + 1).append(reinterpret_cast<const char *>(&bytes), sizeof(bytes));
        if (size)
            text.append(reinterpret_cast<const char *>(data), size);
    }

    bool Publish() {
        size_t moves = 0;
        for (auto &f : files)
            moves += f.out != nullptr;
        // One file is replaced in one step and needs no note.
        const bool noted = ok && moves > 1;
        bool moved = false;
        ok = ok && (!noted || Note());
        for (; !files.empty(); files.pop_back()) {
            if (!files.back().out)
                continue;
            auto result = bird_save_publish(files.back().out, ok, nullptr);
            moved = moved || result != BIRD_UNCHANGED;
            ok = ok && result == BIRD_COMMITTED;
        }
        if (noted && (ok || !moved))
            BirdDropNote(saves);
        else if (noted)
            ok = BirdFinishSave(saves);
        return ok;
    }
};
