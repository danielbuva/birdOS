// Disposable provider build test. Exercise both link and exFAT copy paths.
#include "Common/Serialize/Serializer.h"
#include "bird-psp-job.h"
#include <cassert>
#include <fstream>
#include <sys/wait.h>

static const char *fault;
static int cutAt = -1;
static int failClose = -1;
static bool copyOnly;

extern "C" int __real_link(const char *, const char *);
extern "C" int __wrap_link(const char *from, const char *to) {
    if (copyOnly) {
        errno = EPERM;
        return -1;
    }
    return __real_link(from, to);
}

extern "C" int __real_rename(const char *, const char *);
extern "C" int __wrap_rename(const char *from, const char *to) {
    if (fault && !strcmp(fault, to)) {
        errno = EIO;
        return -1;
    }
    if (cutAt >= 0 && !cutAt--)
        _exit(9);
    return __real_rename(from, to);
}

extern "C" int __real_close(int);
extern "C" int __wrap_close(int fd) {
    int result = __real_close(fd);
    if (fd == failClose) {
        failClose = -1;
        errno = EIO;
        return -1;
    }
    return result;
}

static std::string readState(const char *name) {
    std::string value;
    std::ifstream(name) >> value;
    return value;
}

// The state of a closed game, from RAM to the card by way of its claim.
struct Game {
    std::vector<uint8_t> ram = std::vector<uint8_t>(3 << 20);
    void DoState(PointerWrap &p) { p.DoVoid(ram.data(), ram.size()); }
};

static void checkPoint() {
    const std::string id(32, 'a'), claim = BIRD_SAVE_RUN "/unsaved-" + id;
    const std::string to = std::string(getcwd(nullptr, 0)) + "/game_resume.ppst";
    mkdir(BIRD_SAVE_RUN, 0755);
    Game game, back;
    std::string why, version;
    auto leave = [&](uint8_t seed, bool keep) {
        bird_psp_job job{ { 'B', 'I', 'R', 'D', 'P', 'S', 'P', '1' }, keep, 2, 0 };
        for (size_t i = 0; i < game.ram.size(); i += 7)
            game.ram[i] = seed + i / 999;
        assert(!mkdir(claim.c_str(), 0700));
        assert(CChunkFileReader::BirdSave(claim + "/0.data", "a mark", "v1", game, &job.size));
        assert(bird_save_buffer((claim + "/0.path").c_str(), to.data(), to.size(), false));
        assert(bird_save_buffer((claim + "/job").c_str(), &job, sizeof(job), false));
    };
    auto holds = [&](const std::string &file) {
        std::string title;
        return CChunkFileReader::GetFileTitle(Path(file), &title) == CChunkFileReader::ERROR_NONE && title == "a mark" &&
            CChunkFileReader::Load(Path(file), &version, back, &why) == CChunkFileReader::ERROR_NONE && back.ram == game.ram;
    };
    leave(1, false);
    assert(holds(claim + "/0.data"));   // a start does not have to wait for the card
    assert(!CChunkFileReader::BirdWriteSave(id.c_str()) && holds(to) && access(claim.c_str(), F_OK));
    // The card refuses: the claim and the old point stay, and a retry finishes.
    leave(2, false);
    fault = to.c_str();
    assert(CChunkFileReader::BirdWriteSave(id.c_str()) && !access((claim + "/job").c_str(), F_OK) && !holds(to));
    fault = nullptr;
    assert(!CChunkFileReader::BirdWriteSave(id.c_str()) && holds(to));
    // A refused one goes to the last slot, the next beside the slots.
    for (const char *kept : { "game_1.ppst", "game_kept.ppst" }) {
        // Two refused points of the same bytes within 10 ms count as one that was copied already.
        std::ofstream(to) << kept;
        leave(3, true);
        assert(!CChunkFileReader::BirdWriteSave(id.c_str()) && holds(to) && readState(kept) == kept);
    }
    assert(access("game_0.ppst", F_OK) && CChunkFileReader::BirdWriteSave("../../etc"));
}

// A game's own save: whole or the old one. Keep the bytes of a damaged note.
// check-psp-files.cpp strikes at every step. This is the program that ships.
static void checkFiles() {
    assert(!mkdir("saves", 0755) && !mkdir("saves/GAME01", 0755));
    std::ofstream("saves/GAME01/.bird-save-abcdef") << "a power cut";
    auto save = [](const std::string &v) {
        auto raw = [](const std::string &t) { return reinterpret_cast<const uint8_t *>(t.data()); };
        BirdSaveFiles files("saves", "GAME01");
        files.Add("PARAM.SFO", raw(v), v.size());
        files.Add("DATA.BIN", raw("dropped"), 7);
        files.Add("DATA.BIN", raw(v), v.size());
        files.Add("ICON0.PNG", raw(v), 0);
        return files.Publish();
    };
    auto count = [](const char *folder = "saves/GAME01") {
        int n = 0;
        DIR *d = opendir(folder);
        while (dirent *e = readdir(d))
            n += strcmp(e->d_name, ".") && strcmp(e->d_name, "..");
        closedir(d);
        return n;
    };
    auto holds = [&](const char *v) {
        return count() == 3 && count("saves") == 1 && readState("saves/GAME01/PARAM.SFO") == v &&
               readState("saves/GAME01/DATA.BIN") == v;
    };
    assert(save("one") && holds("one"));
    fault = "saves/GAME01/ICON0.PNG";       // the first to move
    assert(!save("two") && holds("one"));
    // After the first the save can't go back. The rest waits in the note.
    fault = "saves/GAME01/DATA.BIN";
    assert(!save("two") && count("saves") == 2 && !BirdFinishSave("saves") && !save("three"));
    fault = nullptr;
    assert(BirdFinishSave("saves") && holds("two") && save("two") && holds("two"));
    // Ended between any two of the three moves, the next start finishes them.
    for (int moves = 0; moves < 3; moves++) {
        pid_t pid = fork();
        if (!pid) {
            cutAt = moves;
            save("cut");
            _exit(1);
        }
        int status;
        assert(waitpid(pid, &status, 0) == pid && WEXITSTATUS(status) == 9 && count("saves") == 2);
        if (!moves) {
            // A note that is cut short anywhere: nothing had moved.
            std::ifstream in("saves/.bird-save-note", std::ios::binary);
            const std::string note((std::istreambuf_iterator<char>(in)), std::istreambuf_iterator<char>());
            for (size_t size = 0; size < note.size(); size++) {
                for (size_t zeros : { size_t(0), note.size() - size }) {
                    const std::string torn = note.substr(0, size) + std::string(zeros, 0);
                    if (torn == note)
                        continue;
                    std::ofstream("saves/.bird-save-note", std::ios::binary) << torn;
                    assert(BirdFinishSave("saves"));
                    if (torn.size() > sizeof(BirdNote) && torn.find_first_not_of('\0') < sizeof(BirdNote)) {
                        std::ifstream lost("saves/.bird-save-lost", std::ios::binary);
                        assert(std::string(std::istreambuf_iterator<char>(lost), {}) == torn);
                        assert(!unlink("saves/.bird-save-lost"));
                    }
                    assert(count("saves") == 1 && count() == 6 && readState("saves/GAME01/DATA.BIN") == "two");
                }
            }
            std::ofstream("saves/.bird-save-note", std::ios::binary) << note;
        }
        BirdFinishSave("saves");
        assert(holds("cut") && save("two") && holds("two"));
    }
    BirdFinishSave("saves");
    assert(holds("two"));
}

int main() {
    assert(BirdSlotPrefix("A/Demo.iso") != BirdSlotPrefix("B/Demo.cso"));
    assert(BirdSlotPrefix("A/Demo.iso") != BirdSlotPrefix("A/Demo.cso"));
    assert(BirdSlotPrefix("A/EBOOT.PBP") != BirdSlotPrefix("B/EBOOT.PBP"));
    for (bool copy : {false, true}) {
        copyOnly = copy;
        for (bool enabled : {false, true}) {
            const char *undo = enabled ? "undo" : nullptr;
            std::ofstream("live") << "old";
            std::ofstream("undo") << "older";
            auto save = [&](bool badClose) {
                auto out = bird_save_begin("live", false);
                assert(out && bird_save_chunk(out, "new", 3));
                if (badClose)
                    failClose = out->fd;
                return BirdPublishState(out, true, undo);
            };
            assert(!save(true));
            fault = "live";
            assert(!save(false));
            if (enabled) {
                fault = "undo";
                assert(!save(false));
                fault = nullptr;
                std::ofstream("live.previous") << "recover";
                assert(!save(false) && readState("live.previous") == "recover");
                assert(!unlink("live.previous"));
            }
            fault = nullptr;
            assert(readState("live") == "old" && readState("undo") == "older");
            assert(save(false) && readState("live") == "new");
            assert(readState("undo") == (enabled ? "old" : "older"));
            if (enabled) {
                assert(BirdUndoState("live", "undo"));
                assert(readState("live") == "old" && readState("undo") == "new");
            }
        }
    }
    checkPoint();
    checkFiles();
}
