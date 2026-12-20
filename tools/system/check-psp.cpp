// Disposable provider build test. Exercise both link and exFAT copy paths.
#include "bird-psp.h"
#include <cassert>
#include <fstream>

static const char *fault;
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
}
