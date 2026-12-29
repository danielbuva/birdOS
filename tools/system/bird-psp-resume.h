/* PSP games go on where they were left (docs/RECENT_GAMES.md). Included by
 * SaveState.cpp, inside its namespace's file.
 *
 * Leaving a game copies its state to RAM and nothing else. The writer behind
 * the menu compresses it (bird-psp-write.h). A start that did not come from
 * bird-scope has no such writer, and neither saves nor loads a point.
 *
 * The point also must not win over a newer save. So it names the game's saves
 * as they were, and a start with other saves begins normally. */
#include <algorithm>
#include <thread>
#include <sys/resource.h>
#include "bird-psp-job.h"
#include "bird-close.h"
#include "Common/Crypto/sha256.h"

namespace SaveState {

#define BIRD_POINT "bird-resume 2 "
#define BIRD_POINT_1 "bird-resume 1 "   // until build 22, with whole seconds only
static bool birdKeep;                   // the point on the card was refused
static const char *const birdTrying = BIRD_SAVE_RUN "/psp-resume-trying";
static const char *const birdReading = BIRD_SAVE_RUN "/psp-reading-ahead";

static Path BirdPoint(const Path &game) {
    return GetSysDirectory(DIRECTORY_SAVESTATE) / (BirdSlotPrefix(game.ToString()) + "_resume.ppst");
}

static bool BirdWriter() {
    const char *writer = getenv("BIRD_SAVE_WRITER");
    return writer && !strcmp(writer, "1");
}

// Every name in a folder. false: the card didn't give all of them. A folder that
// isn't there has none.
template <class Each> static bool BirdNames(const std::string &folder, Each each) {
    DIR *dir = opendir(folder.c_str());
    if (!dir)
        return errno == ENOENT || errno == ENOTDIR;
    bool ok = true;
    for (errno = 0; dirent *e = readdir(dir); errno = 0)
        ok = each(e->d_name) && ok;
    ok = !errno && ok;
    closedir(dir);
    return ok;
}

// The disc and the names, sizes and dates of its save files. Reading them
// whole would cost more at every start and say no more: whoever replaces a
// save here writes a new file. The card keeps hundredths of a second. Empty when
// they could not all be read: no point fits that.
static std::string BirdMark(const char *kind = BIRD_POINT) {
    std::string disc = g_paramSFO.GetValueString("DISC_ID");
    std::vector<std::string> lines{ disc };
    const std::string top = (g_Config.memStickDirectory / "PSP/SAVEDATA").ToString();
    const bool dates = !strcmp(kind, BIRD_POINT);
    bool ok = disc.size() != 9 || BirdNames(top, [&](const std::string &name) {
        return strncasecmp(name.c_str(), disc.c_str(), 9) || BirdNames(top + "/" + name, [&](const std::string &file) {
            struct stat st;
            if (file[0] == '.')
                return true;
            if (stat((top + "/" + name + "/" + file).c_str(), &st))
                return errno == ENOENT;
            if (S_ISREG(st.st_mode))
                lines.push_back(StringFromFormat("%s/%s %lld %lld", name.c_str(), file.c_str(),
                    (long long)st.st_size, (long long)st.st_mtime) +
                    (dates ? StringFromFormat(".%02d", (int)(st.st_mtim.tv_nsec / 10000000)) : ""));
            return true;
        });
    });
    std::sort(lines.begin() + 1, lines.end());
    std::string all;
    for (const auto &line : lines)
        all += line + "\n";
    return ok ? kind + BirdSlotPrefix(all) : "";
}

static bool BirdFits(const std::string &title) {
    const std::string mark = BirdMark(startsWith(title, BIRD_POINT_1) ? BIRD_POINT_1 : BIRD_POINT);
    return !mark.empty() && mark == title;
}

// The newest copy still on its way to the card, or an empty path.
static std::string BirdPending(const std::string &point) {
    std::string found;
    timespec newest{};
    DIR *dir = opendir(BIRD_SAVE_RUN);
    while (dirent *e = dir ? readdir(dir) : nullptr) {
        char path[4096];
        struct stat st;
        // One that could not be written is still the newest there is.
        if (strncmp(e->d_name, "unsaved-", 8) || !BirdClaimName(e->d_name + 8))
            continue;
        const std::string claim = std::string(BIRD_SAVE_RUN "/") + e->d_name;
        if ((access((claim + "/job").c_str(), F_OK) &&
             (!access((claim + "/superseded").c_str(), F_OK) || access((claim + "/failed").c_str(), F_OK))) ||
            lstat((claim + "/0.path").c_str(), &st) ||
            BirdClaimRead(claim + "/0.path", path, sizeof(path)) != (ssize_t)point.size() ||
            memcmp(path, point.data(), point.size()))
            continue;
        if (found.empty() || st.st_mtim.tv_sec > newest.tv_sec ||
            (st.st_mtim.tv_sec == newest.tv_sec && st.st_mtim.tv_nsec > newest.tv_nsec)) {
            newest = st.st_mtim;
            found = claim + "/0.data";
        }
    }
    if (dir)
        closedir(dir);
    return found;
}

// Kept open by the caller, because the writer may finish and remove its copy before
// the game gets to load it.
static int BirdOpen(const Path &point) {
    int fd = open(BirdPending(point.ToString()).c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    return fd >= 0 ? fd : open(point.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
}

static Path BirdFile(int fd) {
    return Path(StringFromFormat("/proc/self/fd/%d", fd));
}

// Reading and unpacking a point takes longer than starting a game. So it begins with
// the program and is done when the game is there. Whether the point fits is only known
// then: BirdResume decides, and this changes nothing but the time. It has a thread of its
// own, because the game's start waits for the worker (StateRingbuffer::Clear), and it
// gives way to that start where both want a core.
static struct BirdAheadThread {
    std::thread run;
    ~BirdAheadThread() {
        if (run.joinable())
            run.join();
    }
} birdAheadThread;

void BirdReadAhead(const Path &game) {
    // One that took the program down is left to BirdResume, which has its own mark.
    if (birdAheadThread.run.joinable() || !BirdWriter() || !unlink(birdReading))
        return;
    int fd = BirdOpen(BirdPoint(game));
    if (fd < 0)
        return;
    birdAhead.file = std::shared_ptr<int>(new int(fd), [](int *open) {
        close(*open);
        delete open;
    });
    birdAhead.read = std::make_shared<PendingRead>();
    birdAheadThread.run = std::thread([read = birdAhead.read, file = birdAhead.file] {
        SetCurrentThreadName("BirdReadAhead");
        setpriority(PRIO_PROCESS, gettid(), 10);
        int mark = open(birdReading, O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
        ReadState(read.get(), BirdFile(*file));
        if (mark >= 0)
            close(mark);
        unlink(birdReading);
    });
}

// A game that starts without its point doesn't keep it in memory.
void BirdForget() {
    if (!birdLoading)
        birdAhead = {};
}

bool BirdResume() {
    birdKeep = false;
    if (!BirdWriter())
        return false;
    const Path point = BirdPoint(PSP_CoreParameter().fileToStart);
    int fd = BirdOpen(point);
    if (fd < 0)
        return false;
    const Path from = BirdFile(fd);
    std::string title;
    // A point that took the emulator down once is not tried again.
    char tried[4096];
    ssize_t n = BirdClaimRead(birdTrying, tried, sizeof(tried));
    const bool crashed = n > 0 && std::string(tried, n) == point.ToString();
    if (crashed || CChunkFileReader::GetFileTitle(from, &title) != CChunkFileReader::ERROR_NONE || !BirdFits(title)) {
        NOTICE_LOG(Log::SaveState, "Bird: the resume point does not fit, starting normally");
        birdKeep = true;
        unlink(birdTrying);
        close(fd);
        return false;
    }
    bird_save_buffer(birdTrying, point.c_str(), point.ToString().size(), false);
    // What was read is this very file, or it is of no use. Both are open, so the numbers can't repeat.
    struct stat now, ahead;
    if (birdAhead.file && !fstat(fd, &now) && !fstat(*birdAhead.file, &ahead) &&
        now.st_dev == ahead.st_dev && now.st_ino == ahead.st_ino) {
        NOTICE_LOG(Log::SaveState, "Bird: the resume point was read ahead");
        birdAhead.path = from;
    }
    birdLoading = true;
    Load(from, -1, [fd](Status status, std::string_view message, std::string_view metadata) {
        birdLoading = false;
        BirdForget();
        birdKeep = status == Status::FAILURE;
        unlink(birdTrying);
        close(fd);
    });
    return true;
}

// The game has stopped between two pictures, on the thread that ran it.
void BirdLeave() {
    // Left before the point was loaded. Nothing went wrong with it, so the next start may try it again.
    if (birdLoading) {
        unlink(birdTrying);
        return;
    }
    if (!BirdWriter() || PSP_GetBootState() != BootState::Complete || !__KernelIsRunning() ||
        coreState == CORE_POWERDOWN || coreState == CORE_RUNTIME_ERROR ||
        !NetworkAllowSaveState() || Achievements::HardcoreModeActive() || !getenv("INVOCATION_ID") || !bird_save_start())
        return;
    bird_save_closing();
    const std::string point = BirdPoint(PSP_CoreParameter().fileToStart).ToString(), claim = bird_pending;
    SaveStart state;
    bird_psp_job job{ { 'B', 'I', 'R', 'D', 'P', 'S', 'P', '1' }, birdKeep, (uint32_t)g_Config.iSaveStateSlotCount, 0 };
    // The job comes first and gets its name last. Then nothing that needs room follows
    // the state, which takes most of it.
    const std::string next = claim + "/.bird-save-job";
    int fd = open(next.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    bool ok = fd >= 0 && write(fd, &job, sizeof(job)) == (ssize_t)sizeof(job) &&
        CChunkFileReader::BirdSave(claim + "/0.data", BirdMark(), PPSSPP_GIT_VERSION, state, &job.size) &&
        bird_save_buffer((claim + "/0.path").c_str(), point.data(), point.size(), false) &&
        bird_claim_date((claim + "/0.path").c_str()) &&
        pwrite(fd, &job, sizeof(job), 0) == (ssize_t)sizeof(job);
    if (fd >= 0)
        close(fd);
    // As `failed` it waits in RAM: the next start reads it, and a power off writes it.
    ok = ok && (!rename(next.c_str(), (claim + "/job").c_str()) || !rename(next.c_str(), (claim + "/failed").c_str()));
    if (ok) {
        bird_handed = true;
    } else {
        // Half a state is no use, and it must not hold up switching off.
        ERROR_LOG(Log::SaveState, "Bird: no resume point");
        for (const char *name : { "/0.data", "/0.path", "/.bird-save-job" })
            unlink((claim + name).c_str());
    }
    bird_save_finish();
}

}  // namespace SaveState
