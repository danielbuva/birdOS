// SPDX-License-Identifier: GPL-2.0-or-later
// PPSSPP's side of check-claims.c: a copy the card would not take is loaded
// until a later point gets there, and not after. Then what a point says about
// the game's saves, and leaving a game when RAM is full. psp-point.h is that
// part of bird-psp-resume.h. Run in an empty folder.
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <dirent.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>
static int moves, refuse, until;    // renames from `refuse` on fail, and work again from `until` on
static bool unread;                 // the card gives up in the middle of a folder
static int simRename(const char *from, const char *to) {
    if (++moves >= refuse && moves < until) {
        errno = ENOSPC;
        return -1;
    }
    return rename(from, to);
}
static dirent *simReaddir(DIR *dir) {
    dirent *e = readdir(dir);
    if (unread && !e)
        errno = EIO;
    return e;
}
#define BIRD_SAVE_RUN "run"
#define rename simRename
#define readdir simReaddir
#include "bird-psp-job.h"
#include "bird-close.h"

// Stand-ins for PPSSPP.
static std::string StringFromFormat(const char *format, ...) {
    char text[512];
    va_list args;
    va_start(args, format);
    vsnprintf(text, sizeof(text), format, args);
    va_end(args);
    return text;
}
static bool startsWith(const std::string &text, const std::string &key) { return !text.compare(0, key.size(), key); }
struct Path {
    std::string path;
    Path operator/(const char *name) const { return { path + "/" + name }; }
    std::string ToString() const { return path; }
};
static struct { Path memStickDirectory{ "stick" }; int iSaveStateSlotCount = 5; } g_Config;
static struct { std::string GetValueString(const char *) { return "ULUS12345"; } } g_paramSFO;
enum class BootState { Complete };
enum { coreState, CORE_POWERDOWN, CORE_RUNTIME_ERROR };
static bool birdLoading, birdKeep;
static const char *const birdTrying = "run/psp-resume-trying";
static bool BirdWriter() { return true; }
static BootState PSP_GetBootState() { return BootState::Complete; }
static bool __KernelIsRunning() { return true; }
static bool NetworkAllowSaveState() { return true; }
static struct { Path fileToStart; } game;
static auto &PSP_CoreParameter() { return game; }
static Path BirdPoint(const Path &) { return { "point" }; }
namespace Achievements { static bool HardcoreModeActive() { return false; } }
#define PPSSPP_GIT_VERSION "test"
#define ERROR_LOG(...) ((void)0)
struct SaveStart {};
static std::string title;
namespace CChunkFileReader {
static bool BirdSave(const std::string &file, const std::string &mark, const char *, SaveStart &, uint64_t *size) {
    title = mark;
    *size = 5;
    return bird_save_buffer(file.c_str(), "state", 5, false);
}
}
#define BirdSlotPrefix(text) (text)     // the text itself, not its digest
#include "psp-point.h"

static void claim(const char *n, const char *name) {
    const std::string dir = std::string("run/unsaved-0000000000000000000000000000000") + n;
    mkdir(dir.c_str(), 0700);
    for (auto file : { std::make_pair("/0.path", "point"), std::make_pair(name, "x") }) {
        FILE *f = fopen((dir + file.first).c_str(), "w");
        assert(f && fputs(file.second, f) >= 0 && !fclose(f));
    }
    // The clock goes back by an hour with every session. Only 0.path's date counts.
    static time_t clock = 1000000;
    const timespec back[] = { { clock -= 3600, 0 }, { clock, 0 } };
    assert(!utimensat(AT_FDCWD, (dir + name).c_str(), back, 0) && bird_claim_date((dir + "/0.path").c_str()));
    usleep(20000); // claim times must differ
}

int main() {
    assert(!mkdir("run", 0700));
    claim("1", "/failed");
    assert(BirdPending("point") == "run/unsaved-00000000000000000000000000000001/0.data");
    claim("2", "/job");
    struct stat st;
    assert(!stat("run/unsaved-00000000000000000000000000000002/0.path", &st));
    claim("3", "/failed");
    BirdPointSupersede("point", st.st_mtim); // 2 reached the card
    unlink("run/unsaved-00000000000000000000000000000002/job");
    assert(BirdPending("point") == "run/unsaved-00000000000000000000000000000003/0.data");
    assert(!access("run/unsaved-00000000000000000000000000000001/superseded", F_OK));
    assert(!stat("run/unsaved-00000000000000000000000000000003/0.path", &st));
    BirdPointSupersede("point", st.st_mtim);
    assert(BirdPending("point").empty());

    // A save made in the same second is another save. A point from before that
    // was marked fits once more, and none fits what can't be read.
    for (const char *dir : { "stick", "stick/PSP", "stick/PSP/SAVEDATA", "stick/PSP/SAVEDATA/ULUS12345A", "stick/PSP/SAVEDATA/ULUS99999" })
        assert(!mkdir(dir, 0700));
    const char *file = "stick/PSP/SAVEDATA/ULUS12345A/DATA.BIN";
    auto save = [&](long hundredths) {
        const timespec date[] = { { 1700000000, 0 }, { 1700000000, hundredths * 10000000 } };
        assert(bird_save_buffer(file, "data", 4, false) && !utimensat(AT_FDCWD, file, date, 0));
    };
    save(10);
    const std::string mark = BirdMark(), before = BirdMark(BIRD_POINT_1);
    assert(mark == "bird-resume 2 ULUS12345\nULUS12345A/DATA.BIN 4 1700000000.10\n" && BirdFits(mark));
    assert(before == "bird-resume 1 ULUS12345\nULUS12345A/DATA.BIN 4 1700000000\n" && BirdFits(before));
    save(80);
    assert(!BirdFits(mark) && BirdFits(BirdMark()) && !BirdFits("") && !BirdFits("bird-resume 1 "));
    unread = true;
    assert(BirdMark().empty() && !BirdFits(mark) && !BirdFits(""));
    unread = false;

    // The state is in RAM. That it can't be queued is no reason to drop it.
    const std::string id(32, 'a'), left = "run/unsaved-" + id;
    setenv("INVOCATION_ID", id.c_str(), 1);
    auto holds = [&](const char *part) {
        bird_psp_job job;
        return BirdClaimRead(left + "/" + part, &job, sizeof(job)) == sizeof(job) && !memcmp(job.tag, "BIRDPSP1", 8) && job.size == 5 &&
            BirdPending("point") == left + "/0.data";
    };
    // Left before the point was in: the mark goes, or the next start begins the game anew. Nothing is saved over it.
    assert(bird_save_buffer(birdTrying, "point", 5, false));
    birdLoading = true;
    BirdLeave();
    birdLoading = false;
    assert(access(birdTrying, F_OK) && access(left.c_str(), F_OK));
    BirdLeave();
    assert(holds("job") && title == BirdMark() && access((left + "/failed").c_str(), F_OK));
    // One rename each for the state, its path and the job. The job's other name is `failed`.
    for (int from = 1; from <= 4; from++)
        for (int to = from + 1; to <= 6; to++) {
            assert(!system(("rm -rf " + left).c_str()));
            moves = 0, refuse = from, until = to, bird_handed = false;
            BirdLeave();
            until = 0;
            if (from == 3 && to == 4)
                assert(holds("failed") && access((left + "/job").c_str(), F_OK));
            else if (from == 4)
                assert(holds("job"));
            else    // no whole state, or nowhere to say so: nothing is left to hold up a power off
                assert(access(left.c_str(), F_OK));
        }
    puts("psp claims: ok");
}
