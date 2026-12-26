/* A PSP game's own save, a folder of files, with the real writer (bird-psp.h).
 * The process is killed, the power is cut or the card refuses, at every step. What
 * a game finds next is all old or all new. test-source-system.sh runs it. */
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
static ssize_t simWrite(int fd, const void *data, size_t n) { return step() ? -1 : write(fd, data, n); }
static ssize_t simPwrite(int fd, const void *data, size_t n, off_t at) { return step() ? -1 : pwrite(fd, data, n, at); }
static ssize_t simPread(int fd, void *data, size_t n, off_t at) { return step() ? -1 : pread(fd, data, n, at); }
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

int main() {
    assert((run = (decltype(run))mmap(nullptr, sizeof(*run), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0)) != MAP_FAILED);
    assert(!mkdir(top.c_str(), 0755) && !mkdir(folder.c_str(), 0755));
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
            assert(BirdFinishSave(top) && !left(top) && read() == expected("three", 3));
        }
    }
    // A save that was deleted meanwhile stays deleted, and holds nothing up.
    play(KILL, 12, "four");
    assert(left(top) == 1);
    for (auto &f : read())
        unlink((folder + "/" + f.first).c_str());
    assert(left(folder) || !rmdir(folder.c_str()));
    printf("psp files: ok, %d ways to end\n", total);
}
