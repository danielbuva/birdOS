/* What a closing PPSSPP leaves for its writer in /run/bird/unsaved-ID, next
 * to 0.path and 0.data (docs/RETURN_PATH.md). 0.data is a complete state
 * file, not compressed, so a new start can load it as it is. */
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
#include <sys/stat.h>
#include <unistd.h>
#include <fcntl.h>
#include <string>
#include <sys/file.h>
#include <sys/mman.h>
#include "bird-psp.h"
#ifndef BIRD_SAVE_RUN
#define BIRD_SAVE_RUN "/run/bird"
#endif

struct bird_psp_job {
    char tag[8];        /* BIRDPSP1, which bird-save-queue.h reads too */
    uint32_t keep;      /* move the point it replaces to a free slot */
    uint32_t slots;
    uint64_t size;      /* of 0.data */
};

static inline bool BirdClaimName(const char *id) {
    return strlen(id) == 32 && strspn(id, "0123456789abcdef") == 32;
}

static inline ssize_t BirdClaimRead(const std::string &file, void *data, size_t room) {
    int fd = open(file.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return -1;
    ssize_t n = read(fd, data, room);
    close(fd);
    return n;
}

// A point for `point` has reached the card. A copy of an earlier one that could
// not be written stays in RAM for rescue, but no start reads it any more.
static inline void BirdPointSupersede(const std::string &point, const timespec &than) {
    DIR *dir = opendir(BIRD_SAVE_RUN);
    while (dirent *e = dir ? readdir(dir) : nullptr) {
        char path[4096];
        struct stat st;
        if (strncmp(e->d_name, "unsaved-", 8) || !BirdClaimName(e->d_name + 8))
            continue;
        const std::string claim = std::string(BIRD_SAVE_RUN "/") + e->d_name;
        if (access((claim + "/failed").c_str(), F_OK) || lstat((claim + "/0.path").c_str(), &st) ||
            st.st_mtim.tv_sec > than.tv_sec ||
            (st.st_mtim.tv_sec == than.tv_sec && st.st_mtim.tv_nsec > than.tv_nsec) ||
            BirdClaimRead(claim + "/0.path", path, sizeof(path)) != (ssize_t)point.size() ||
            memcmp(path, point.data(), point.size()))
            continue;
        int fd = open((claim + "/superseded").c_str(), O_WRONLY | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
        if (fd >= 0)
            close(fd);
        else    // No room for one more file: the claim has one that does.
            rename((claim + "/failed").c_str(), (claim + "/superseded").c_str());
    }
    if (dir)
        closedir(dir);
}
