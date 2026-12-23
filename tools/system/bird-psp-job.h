/* What a closing PPSSPP leaves for its writer in /run/bird/unsaved-ID, next
 * to 0.path and 0.data (docs/RETURN_PATH.md). 0.data is a complete state
 * file, not compressed, so a new start can load it as it is. */
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <dirent.h>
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
