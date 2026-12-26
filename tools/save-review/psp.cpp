// SPDX-License-Identifier: GPL-2.0-or-later
// PPSSPP's real multi-file publisher, replay, mark builder and exit policy.
#include <algorithm>
#include <cassert>
#include <cstdarg>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sys/wait.h>
#define BIRD_SAVE_RUN "run"
#include "bird-psp-job.h"
#include "bird-close.h"

namespace fs = std::filesystem;
static const char *failMove;
static bool die, failRead;
extern "C" int __real_rename(const char *, const char *);
extern "C" int __wrap_rename(const char *a, const char *b) {
    if (failMove && !strcmp(failMove, b)) {
        if (die)
            _exit(20);
        failMove = nullptr;
        errno = EIO;
        return -1;
    }
    return __real_rename(a, b);
}
extern "C" ssize_t __real_read(int, void *, size_t);
extern "C" ssize_t __wrap_read(int fd, void *p, size_t n) {
    if (failRead) {
        failRead = false;
        errno = EIO;
        return -1;
    }
    return __real_read(fd, p, n);
}

static constexpr auto top = "PSP/SAVEDATA";
static constexpr auto game = "ABCD12345A";
static constexpr auto meta = "PSP/SAVEDATA/ABCD12345A/PARAM.SFO";
static constexpr auto data = "PSP/SAVEDATA/ABCD12345A/DATA.BIN";

static bool save(const char *generation) {
    BirdSaveFiles files(top, game);
    for (auto file : {"PARAM.SFO", "DATA.BIN"})
        files.Add(file, reinterpret_cast<const uint8_t *>(generation), strlen(generation));
    return files.Publish();
}

static std::string get(const char *path) {
    std::string bytes;
    std::ifstream(path) >> bytes;
    return bytes;
}

// Stand-ins for emulator state. Capture exactly the metadata given to the
// encoder. A real serializer writes many more bytes before 0.path and job.
static struct { std::string GetValueString(const char *) { return "ABCD12345"; } } g_paramSFO;
static struct {
    struct Stick {
        Stick operator/(const char *) const { return {}; }
        std::string ToString() const { return top; }
    } memStickDirectory;
    int iSaveStateSlotCount = 5;
} g_Config;
static std::string StringFromFormat(const char *fmt, ...) {
    char text[1024];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(text, sizeof(text), fmt, ap);
    va_end(ap);
    assert(n > 0 && n < (int)sizeof(text));
    return text;
}
#define BIRD_POINT "bird-resume 1 "
#define BirdSlotPrefix(text) (text)
static bool birdKeep, birdLoading;
static bool BirdWriter() { return true; }
enum BootState { Complete };
static BootState PSP_GetBootState() { return Complete; }
static bool __KernelIsRunning() { return true; }
enum { coreState, CORE_POWERDOWN, CORE_RUNTIME_ERROR };
static bool NetworkAllowSaveState() { return true; }
namespace Achievements { static bool HardcoreModeActive() { return false; } }
struct Point { std::string ToString() { return "/card/game_resume.ppst"; } };
static Point BirdPoint() { return {}; }
struct SaveStart {};
#define PPSSPP_GIT_VERSION "test"
#define ERROR_LOG(...) ((void)0)
namespace CChunkFileReader {
    static bool BirdSave(const std::string &path, std::string, const char *, SaveStart &, uint64_t *size) {
        *size = 3;
        return bird_save_buffer(path.c_str(), "new", 3, false);
    }
}
#include "point.h"

int main(int argc, char **argv) {
    assert(argc == 2);
    const std::string test = argv[1];
    fs::create_directories(fs::path(top) / game);
    assert(save("old") && get(meta) == "old" && get(data) == "old");
    if (test == "psp-mark") {
        auto mark = [](long ns) {
            timespec times[] = {{1700000000, ns}, {1700000000, ns}};
            for (const char *name : {meta, data})
                assert(!utimensat(AT_FDCWD, name, times, 0));
            return BirdMark();
        };
        auto old = mark(100000000);
        assert(save("new") && get(data) == "new");
        if (mark(800000000) == old) {
            puts("FAIL same resume mark after both files changed within one second");
            return 1;
        }
        return 0;
    }
    if (test == "psp-claim") {
        assert(!mkdir("run", 0700));
        setenv("INVOCATION_ID", "00000000000000000000000000000001", 1);
        failMove = "run/unsaved-00000000000000000000000000000001/job";
        BirdLeave();
        assert(!failMove);
        if (!fs::exists("run/unsaved-00000000000000000000000000000001/0.data")) {
            puts("FAIL completed state discarded when the job could not be published");
            return 1;
        }
        return 0;
    }
    if (test == "psp-publish") {
        failMove = meta;
        assert(!save("new") && !failMove);
    } else {
        // Real crash between DATA.BIN and PARAM.SFO, after the note was synced.
        pid_t child = fork();
        assert(child >= 0);
        if (!child) {
            failMove = meta;
            die = true;
            save("new");
            _exit(21);
        }
        int status;
        assert(waitpid(child, &status, 0) == child && WIFEXITED(status) && WEXITSTATUS(status) == 20);
        assert(get(data) == "new" && get(meta) == "old");
        if (test == "psp-cut") {
            // Model exfat_replace_file after flushing removal of the staged
            // entry and before the destination points at the new clusters.
            int lost = 0;
            for (const auto &entry : fs::directory_iterator(fs::path(top) / game))
                if (entry.path().filename().string().find(".bird-save-") == 0)
                    lost += fs::remove(entry);
            assert(lost == 1);
        } else if (test == "psp-read") {
            failRead = true;
            BirdFinishSave(top);
            assert(!failRead);
        } else if (test == "psp-retry") {
            failMove = meta;
            BirdSaveFiles next(top, game);
            assert(!failMove);
        } else
            assert(test == "psp-control");
    }
    BirdFinishSave(top);
    if ((get(data) != get(meta) && !fs::exists("PSP/SAVEDATA/.bird-save-note")) || (test == "psp-control" && get(meta) != "new")) {
        printf("FAIL after replay DATA.BIN=%s PARAM.SFO=%s note=%d\n", get(data).c_str(),
               get(meta).c_str(), (int)fs::exists("PSP/SAVEDATA/.bird-save-note"));
        return 1;
    }
}
