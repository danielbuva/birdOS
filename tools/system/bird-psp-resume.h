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
#include "bird-psp-job.h"
#include "bird-close.h"
#include "Common/Crypto/sha256.h"

namespace SaveState {

#define BIRD_POINT "bird-resume 1 "
static bool birdKeep;                   // the point on the card was refused
static const char *const birdTrying = BIRD_SAVE_RUN "/psp-resume-trying";

static Path BirdPoint() {
    return GetSysDirectory(DIRECTORY_SAVESTATE) /
        (BirdSlotPrefix(PSP_CoreParameter().fileToStart.ToString()) + "_resume.ppst");
}

static bool BirdWriter() {
    const char *writer = getenv("BIRD_SAVE_WRITER");
    return writer && !strcmp(writer, "1");
}

// The disc and the names, sizes and dates of its save files. Reading them
// whole would cost more at every start and say no more: whoever replaces a
// save here writes a new file.
static std::string BirdMark() {
    std::string disc = g_paramSFO.GetValueString("DISC_ID");
    std::vector<std::string> lines{ disc };
    const std::string top = (g_Config.memStickDirectory / "PSP/SAVEDATA").ToString();
    DIR *dir = disc.size() == 9 ? opendir(top.c_str()) : nullptr;
    while (dirent *e = dir ? readdir(dir) : nullptr) {
        if (strncasecmp(e->d_name, disc.c_str(), 9))
            continue;
        const std::string folder = top + "/" + e->d_name;
        DIR *files = opendir(folder.c_str());
        while (dirent *f = files ? readdir(files) : nullptr) {
            struct stat st;
            if (*f->d_name != '.' && !stat((folder + "/" + f->d_name).c_str(), &st) && S_ISREG(st.st_mode))
                lines.push_back(StringFromFormat("%s/%s %lld %lld", e->d_name, f->d_name,
                    (long long)st.st_size, (long long)st.st_mtime));
        }
        if (files)
            closedir(files);
    }
    if (dir)
        closedir(dir);
    std::sort(lines.begin() + 1, lines.end());
    std::string all;
    for (const auto &line : lines)
        all += line + "\n";
    return BIRD_POINT + BirdSlotPrefix(all);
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

bool BirdResume() {
    birdKeep = false;
    if (!BirdWriter())
        return false;
    const Path point = BirdPoint();
    // Kept open, because the writer may finish and remove its copy before the
    // game gets to load it.
    int fd = open(BirdPending(point.ToString()).c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        fd = open(point.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return false;
    const Path from(StringFromFormat("/proc/self/fd/%d", fd));
    std::string title;
    // A point that took the emulator down once is not tried again.
    char tried[4096];
    ssize_t n = BirdClaimRead(birdTrying, tried, sizeof(tried));
    const bool crashed = n > 0 && std::string(tried, n) == point.ToString();
    if (crashed || CChunkFileReader::GetFileTitle(from, &title) != CChunkFileReader::ERROR_NONE || title != BirdMark()) {
        NOTICE_LOG(Log::SaveState, "Bird: the resume point does not fit, starting normally");
        birdKeep = true;
        unlink(birdTrying);
        close(fd);
        return false;
    }
    bird_save_buffer(birdTrying, point.c_str(), point.ToString().size(), false);
    birdLoading = true;
    Load(from, -1, [fd](Status status, std::string_view message, std::string_view metadata) {
        birdLoading = false;
        birdKeep = status == Status::FAILURE;
        unlink(birdTrying);
        close(fd);
    });
    return true;
}

// The game has stopped between two pictures, on the thread that ran it.
void BirdLeave() {
    if (!BirdWriter() || birdLoading || PSP_GetBootState() != BootState::Complete || !__KernelIsRunning() ||
        coreState == CORE_POWERDOWN || coreState == CORE_RUNTIME_ERROR ||
        !NetworkAllowSaveState() || Achievements::HardcoreModeActive() || !getenv("INVOCATION_ID") || !bird_save_start())
        return;
    bird_save_closing();
    const std::string point = BirdPoint().ToString(), claim = bird_pending;
    SaveStart state;
    bird_psp_job job{ { 'B', 'I', 'R', 'D', 'P', 'S', 'P', '1' }, birdKeep, (uint32_t)g_Config.iSaveStateSlotCount, 0 };
    bool ok = CChunkFileReader::BirdSave(claim + "/0.data", BirdMark(), PPSSPP_GIT_VERSION, state, &job.size) &&
        bird_save_buffer((claim + "/0.path").c_str(), point.data(), point.size(), false) &&
        bird_claim_date((claim + "/0.path").c_str()) &&
        bird_save_buffer((claim + "/job").c_str(), &job, sizeof(job), false);
    if (ok) {
        bird_handed = true;
    } else {
        // Nothing of the person's is in it, and it must not hold up switching off.
        ERROR_LOG(Log::SaveState, "Bird: no resume point");
        for (const char *name : { "/0.data", "/0.path", "/job" })
            unlink((claim + name).c_str());
    }
    bird_save_finish();
}

}  // namespace SaveState
