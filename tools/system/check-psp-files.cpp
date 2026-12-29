/* A PSP game's own save, a folder of files, with the real writer (bird-psp.h).
 * The process is killed, the power is cut or the card refuses, at every step. What
 * a game finds next is all old or all new. test-psp-files.sh runs it. */
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstring>
#include <dirent.h>
#include <fcntl.h>
#include <list>
#include <map>
#include <string>
#include <sys/mman.h>
#include <sys/sendfile.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <vector>

enum How { NONE, KILL, CUT, REFUSE, STUCK };    // STUCK: every step from there on, until the next game
static struct { How how; int step, steps; } *run;

static bool step(const char *moving = nullptr) {
    if (run->how == NONE || ++run->steps < run->step)
        return false;
    if (run->steps == run->step && (run->how == KILL || run->how == CUT)) {
        // exFAT takes the written file's entry off the card before it points the old
        // one at the new blocks. A cut between the two leaves the old file only.
        if (moving && run->how == CUT)
            unlink(moving);
        _exit(9);
    }
    if (run->steps > run->step && run->how != STUCK)
        return false;
    errno = EIO;
    return true;
}
static bool full;    // no room for one more byte
static ssize_t simWrite(int fd, const void *data, size_t n) {
    if (full) {
        errno = ENOSPC;
        return -1;
    }
    return step() ? -1 : write(fd, data, n);
}
static ssize_t simPwrite(int fd, const void *data, size_t n, off_t at) { return step() ? -1 : pwrite(fd, data, n, at); }
static bool unreadable;
static ssize_t simPread(int fd, void *data, size_t n, off_t at) {
    if (unreadable) {
        errno = EIO;
        return -1;
    }
    return step() ? -1 : pread(fd, data, n, at);
}
static int simFsync(int fd) { return step() ? -1 : fsync(fd); }
static int simUnlink(const char *path) { return step() ? -1 : unlink(path); }
static int simRename(const char *from, const char *to) {
    return step(access(to, F_OK) ? nullptr : from) ? -1 : rename(from, to);
}
#define write simWrite
#define pwrite simPwrite
#define pread simPread
#define fsync simFsync
#define unlink simUnlink
#define rename simRename
#define BIRD_NOTE_PATIENCE 1
#include "bird-psp.h"
#undef unlink
#undef rename
#undef write

static const std::string top = "saves", folder = top + "/GAME01";
using Files = std::map<std::string, std::string>;

static Files read() {
    Files all;
    DIR *d = opendir(folder.c_str());
    while (dirent *e = d ? readdir(d) : nullptr) {
        if (*e->d_name == '.')
            continue;
        char data[4096];
        int fd = open((folder + "/" + e->d_name).c_str(), O_RDONLY);
        ssize_t n = ::read(fd, data, sizeof(data));
        assert(fd >= 0 && n >= 0);
        close(fd);
        all[e->d_name] = std::string(data, n);
    }
    if (d)
        closedir(d);
    return all;
}

static Files expected(const std::string &v, int files) {
    Files all{ { "PARAM.SFO", v }, { "DATA.BIN", v + std::string(3000, *v.c_str()) }, { "ICON0.PNG", "" } };
    if (files < 3)
        all.erase("ICON0.PNG");
    if (files < 2)
        all.erase("DATA.BIN");
    return all;
}

static bool save(const std::string &v, int files = 3) {
    BirdSaveFiles out(top, "GAME01");
    auto add = [&](const char *name, const std::string &data) {
        out.Add(name, reinterpret_cast<const uint8_t *>(data.data()), data.size());
    };
    Files all = expected(v, files);
    add("PARAM.SFO", all["PARAM.SFO"]);
    if (files > 1) {
        add("DATA.BIN", "dropped");
        add("DATA.BIN", all["DATA.BIN"]);
    }
    if (files > 2)
        add("ICON0.PNG", "");
    return out.Publish();
}

// In a process of its own, which `how` strikes at `at`. Returns its status: 0 saved, 1 refused, 9 gone.
static int play(How how, int at, const std::string &v, int files = 3) {
    pid_t pid = fork();
    assert(pid >= 0);
    if (!pid) {
        *run = { how, at, 0 };
        _exit(!save(v, files));
    }
    int status;
    assert(waitpid(pid, &status, 0) == pid && WIFEXITED(status));
    run->how = NONE;
    return WEXITSTATUS(status);
}

static int left(const std::string &where) {
    int n = 0;
    DIR *d = opendir(where.c_str());
    while (dirent *e = readdir(d))
        n += !strncmp(e->d_name, ".bird-save-", 11);
    closedir(d);
    return n;
}

static void leave(const std::string &note) {
    int fd = open((top + BIRD_SAVE_NOTE).c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
    assert(fd >= 0 && ::write(fd, note.data(), note.size()) == (ssize_t)note.size() && !close(fd));
}

static std::string part(const std::string &name, const std::string &data, uint64_t size) {
    return name + std::string(1, 0) + std::string((const char *)&size, sizeof(size)) + data;
}
static std::string part(const std::string &name) { return part(name, "bad", 3); }

// A note from a stranger, whole by its sum. It may not reach out of the folder
// nor past its own end, and then nothing of it is done.
static void foreign() {
    const std::string zero(1, 0), good = part("DATA.BIN");
    const std::string whole = "GAME01" + zero;
    const uint64_t most = ~0ull;
    const std::vector<std::string> bodies{
        "", "GAME01", zero, zero + good, "." + zero + good, ".." + zero + good, "../out" + zero + good, "/tmp" + zero + good,
        "GAME01/../../out" + zero + good, whole + good + part(""), whole + good + part("."), whole + good + part(".."),
        whole + good + part("../DATA.BIN"), whole + good + part("../../out/x"), whole + good + part("/tmp/x"),
        whole + good + "NAME", whole + good + "NAME" + zero, whole + good + "NAME" + zero + "1234567",
        whole + good + part("NAME", "bad", 4), whole + good + part("NAME", "bad", most), whole + good + part("NAME", "bad", most - 7),
        whole + good + part("NAME", "bad", most - good.size() - whole.size() - 12), whole + good + part("NAME", "bad", 1ull << 63),
    };
    assert(!mkdir("out", 0755) && !mkdir((top + "/out").c_str(), 0755));
    auto nothing = [] {
        assert(BirdFinishSave(top) && read() == expected("three", 3));
        // It may have been one of ours that was damaged, so it stays once, under a name that nothing reads.
        int kept = left(top);
        assert(kept == !unlink((top + BIRD_SAVE_LOST).c_str()) && !left(top));
        assert(!rmdir("out") && !rmdir((top + "/out").c_str()) && access((top + "/DATA.BIN").c_str(), F_OK) && access("DATA.BIN", F_OK));
        assert(!mkdir("out", 0755) && !mkdir((top + "/out").c_str(), 0755));
    };
    for (auto &body : bodies) {
        const BirdNote head{ { 'B', 'I', 'R', 'D', 'S', 'E', 'T', '1' }, body.size(), BirdSum(body) };
        leave(std::string((const char *)&head, sizeof(head)) + body);
        nothing();
    }
    // As older builds wrote it.
    for (const std::string &body : { ".." + zero + ".bird-save-a" + zero + "x" + zero + zero, "GAME01" + zero + "PARAM.SFO" + zero + "x" + zero + zero,
             "GAME01" + zero + ".bird-save-a" + zero + "../x" + zero + zero, "GAME01" + zero + ".bird-save-../../out" + zero + "x" + zero + zero,
             "GAME01" + zero + ".bird-save-a" + zero + zero, "GAME01" + zero + ".bird-save-a" + zero + "x" + zero,
             "GAME01" + zero + zero, "GAME01" + zero + ".bird-save-a" + zero + "x" + zero + zero + zero }) {
        leave(body);
        nothing();
    }
    // Far too large to be one, though its head could be ours.
    leave("BIRDSET1");
    assert(!truncate((top + BIRD_SAVE_NOTE).c_str(), 1ll << 40));
    nothing();
    assert(!rmdir("out") && !rmdir((top + "/out").c_str()));
}

// Build 22 or older was interrupted: its note has names only, and the written
// files lie beside the old ones. It is finished whatever had moved already.
static void older() {
    const std::string zero(1, 0);
    Files next = expected("four", 3);
    const std::vector<std::string> order{ "ICON0.PNG", "DATA.BIN", "PARAM.SFO" };
    for (size_t moved = 0; moved <= order.size(); moved++) {
        for (int at = 0; at < 8; at++) {
            assert(save("three"));
            std::string note = "GAME01" + zero;
            for (size_t i = 0; i < order.size(); i++) {
                const std::string from = ".bird-save-" + std::to_string(i), data = next[order[i]];
                note += from + zero + order[i] + zero;
                int fd = open((folder + "/" + (i < moved ? order[i] : from)).c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
                assert(fd >= 0 && ::write(fd, data.data(), data.size()) == (ssize_t)data.size() && !close(fd));
            }
            leave(note + zero);
            if (at) {       // and this start is interrupted as well
                pid_t pid = fork();
                if (!pid) {
                    *run = { KILL, at, 0 };
                    BirdFinishSave(top);
                    _exit(0);
                }
                waitpid(pid, nullptr, 0);
                run->how = NONE;
            }
            assert(BirdFinishSave(top) && !left(top) && !left(folder) && read() == next);
        }
    }
    assert(save("three"));
}

int main() {
    assert((run = (decltype(run))mmap(nullptr, sizeof(*run), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0)) != MAP_FAILED);
    assert(!mkdir(top.c_str(), 0755) && !mkdir(folder.c_str(), 0755));
    // The note can hold the only remaining bytes of a save. Keep it through a
    // failed attempt, and keep a second game's note beside it, too.
    const std::string notePath = top + BIRD_SAVE_NOTE, lost = top + BIRD_SAVE_LOST;
    const std::string damaged(100, 'A');
    leave(damaged);
    *run = { REFUSE, 2, 0 };
    assert(!BirdFinishSave(top));
    run->how = NONE;
    assert(!access(notePath.c_str(), F_OK));
    // A card with no room for a copy of the note: it is kept all the same, and the next save works.
    full = true;
    assert(BirdFinishSave(top) && !access(lost.c_str(), F_OK) && left(top) == 1);
    full = false;
    assert(save("after") && read()["PARAM.SFO"] == "after");
    std::string other(100, 'B');
    other[0] = 0;
    leave(other);
    assert(BirdFinishSave(top) && left(top) == 2);
    for (auto &entry : Files{{lost, damaged}, {lost + "-2", other}}) {
        char data[101];
        int in = open(entry.first.c_str(), O_RDONLY);
        assert(in >= 0 && ::read(in, data, sizeof(data)) == 100);
        assert(!close(in) && std::string(data, 100) == entry.second && !unlink(entry.first.c_str()));
    }
    int total = 0;
    for (int files = 1; files <= 3; files++) {
        for (How how : { KILL, CUT, REFUSE, STUCK }) {
            for (int at = 1;; at++, total++) {
                assert(save("old", files));
                Files old = read(), fresh = old;
                for (auto &f : expected("new", files))
                    fresh[f.first] = f.second;
                int status = play(how, at, "new", files);
                bool struck = run->steps >= at;
                Files now = read();
                // The game itself goes on after a refusal. "Saved" has to be true.
                assert(status || now == fresh);
                // The next start may be struck too. It never makes it worse.
                for (int second = 1; status && second < 40; second += 3) {
                    pid_t pid = fork();
                    if (!pid) {
                        *run = { how, second, 0 };
                        BirdFinishSave(top);
                        _exit(0);
                    }
                    waitpid(pid, nullptr, 0);
                    run->how = NONE;
                }
                assert(BirdFinishSave(top) && !left(top));
                now = read();
                if (now != old && now != fresh) {
                    fprintf(stderr, "%d files, way %d, step %d: the save is half new\n", files, how, at);
                    return 1;
                }
                // The next save finds nothing in its way and leaves nothing.
                assert(save("next", files) && read()["PARAM.SFO"] == "next" && !left(folder) && !left(top));
                if (!struck)
                    break;
            }
        }
    }
    // Cut short anywhere, or with zeros behind, a note says nothing.
    play(KILL, 12, "two");
    int fd = open((top + BIRD_SAVE_NOTE).c_str(), O_RDONLY);
    char note[8192];
    ssize_t n = ::read(fd, note, sizeof(note));
    close(fd);
    assert(fd >= 0 && n > 3000);
    assert(save("three"));
    for (ssize_t size = 0; size < n; size += size < 64 || size > n - 64 ? 1 : 97) {
        for (bool zeros : { false, true }) {
            std::string torn(note, size);
            torn.resize(zeros ? n : size);
            if (zeros && torn == std::string(note, n))
                continue;
            fd = open((top + BIRD_SAVE_NOTE).c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
            assert(::write(fd, torn.data(), torn.size()) == (ssize_t)torn.size() && !close(fd));
            assert(BirdFinishSave(top) && read() == expected("three", 3));
            // The length itself can be damaged. Keep any body with an uncleared header.
            int kept = left(top);
            assert(kept == !unlink((top + BIRD_SAVE_LOST).c_str()) && !left(top));
        }
    }
    // While the card refuses, the caller hears which save is the half one.
    play(KILL, 12, "half");
    *run = { STUCK, 2, 0 };
    std::string half;
    assert(!BirdFinishSave(top, &half) && half == "GAME01");
    run->how = NONE;
    assert(BirdFinishSave(top) && read() == expected("half", 3));
    // DATA.BIN has moved, PARAM.SFO hasn't. If the card won't give the note
    // back, neither a load nor another save may pass it by.
    assert(play(KILL, 15, "next") == 9);
    const Files mixed = read();
    assert(mixed.at("PARAM.SFO") == "half" && mixed.at("DATA.BIN") == expected("next", 3).at("DATA.BIN"));
    unreadable = true;
    std::string unknown;
    assert(!BirdFinishSave(top, &unknown) && unknown.empty());
    assert(!save("later") && read() == mixed && !access((top + BIRD_SAVE_NOTE).c_str(), F_OK));
    unreadable = false;
    assert(BirdFinishSave(top) && read() == expected("next", 3) && !left(top));
    // A note that never comes back doesn't stop the games for good or replace
    // another game's only copy.
    leave(damaged);
    assert(!rename(notePath.c_str(), lost.c_str()));
    assert(play(KILL, 15, "last") == 9);
    unreadable = true;
    assert(!BirdFinishSave(top) && !BirdFinishSave(top));
    sleep(BIRD_NOTE_PATIENCE + 2);
    assert(BirdFinishSave(top) && !access((lost + "-2").c_str(), F_OK));
    unreadable = false;
    struct stat old;
    assert(!stat(lost.c_str(), &old) && old.st_size == (off_t)damaged.size());
    assert(!unlink(lost.c_str()) && !unlink((lost + "-2").c_str()) && save("next"));
    // And the next one gets its own time.
    assert(play(KILL, 15, "last") == 9);
    unreadable = true;
    assert(!BirdFinishSave(top) && !access((top + BIRD_SAVE_NOTE).c_str(), F_OK));
    unreadable = false;
    assert(BirdFinishSave(top) && save("next"));
    assert(save("three"));
    foreign();
    older();
    // A save that was deleted meanwhile stays deleted, and holds nothing up.
    play(KILL, 12, "four");
    assert(left(top) == 1);
    for (auto &f : read())
        unlink((folder + "/" + f.first).c_str());
    assert(left(folder) || !rmdir(folder.c_str()));
    printf("psp files: ok, %d ways to end\n", total);
}
