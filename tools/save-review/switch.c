// SPDX-License-Identifier: GPL-3.0-or-later
// The real carry program with its host decision screen.
#define DATA "data"
#define BIRD_RUN "run"
#define CLIENT "./no-client"
#define CARRY_TEST
#define main carry_game
#include "bird-carry.c"
#undef main
#include <assert.h>
#include <stdarg.h>

static bool rom_error, claim_error;
static int injections;
int __real_open(const char *, int, ...);
int __wrap_open(const char *path, int flags, ...)
{
    if (rom_error && strstr(path, ".state.auto")) {
        injections++;
        errno = EIO;
        return -1;
    }
    if (flags & O_CREAT) {
        va_list ap;
        va_start(ap, flags);
        int mode = va_arg(ap, int);
        va_end(ap);
        return __real_open(path, flags, mode);
    }
    return __real_open(path, flags);
}
int __real_openat(int, const char *, int, ...);
int __wrap_openat(int fd, const char *path, int flags, ...)
{
    assert(!(flags & O_CREAT));
    if (claim_error && !strcmp(path, "0.path")) {
        injections++;
        errno = EIO;
        return -1;
    }
    return __real_openat(fd, path, flags);
}

static void seed(const char *path, const void *bytes, size_t size)
{
    assert(folders_of(path));
    int fd = open(path, O_CREAT | O_WRONLY | O_TRUNC, 0600);
    assert(fd >= 0 && write(fd, bytes, size) == (ssize_t)size && !close(fd));
}

int main(int argc, char **argv)
{
    assert(argc == 2 && !mkdir(DATA, 0755) && !mkdir(BIRD_RUN, 0755));
    assert(!mkdir(SAVES, 0755) && !mkdir(STATES, 0755));
    unsetenv("WHILE_ASKED");
    setenv("ANSWERS", "b", 1); // Back when shown a choice.
    if (!strcmp(argv[1], "carry-regions")) {
        char *args[] = {"bird-carry", "SEGACD", "SEGACD/Pair.chd", DATA "/ROMS/SEGACD/Pair.chd",
                        "genesis_plus_gx", "picodrive", NULL};
        unsigned char a[8192] = {1}, b[8192] = {2};
        seed(args[3], "game", 4);
        seed(SAVES "picodrive_p2/SEGACD/Pair.chd/Pair.srm", a, sizeof(a));
#define DEST SAVES "genesis_plus_gx_p2/SEGACD/Pair.chd/"
        seed(DEST "scd_U.brm", a, sizeof(a));
        seed(DEST "scd_E.brm", b, sizeof(b));
        seed(DEST "scd_J.brm", b, sizeof(b));
        int status = carry_game(6, args);
        struct part after = {0};
        assert(take(DEST, "scd_E.brm", &after) > 0 && after.file.size == sizeof(b));
        if (!status && memcmp(after.file.data, b, sizeof(b))) {
            assert(!access(DEST "scd_E.brm.bird-1", F_OK));
            puts("FAIL matching one region silently replaces two others, copies remain under .bird-1");
            return 1;
        }
        return 0;
    }
    char *args[] = {"bird-carry", "GB", "GB/Pair.gb", DATA "/ROMS/GB/Pair.gb",
                    "mgba", "gambatte", NULL};
    unsigned char game_data[0x8000] = {[0x147] = 3};
    seed(args[3], game_data, sizeof(game_data));
#define POINT STATES "gambatte_p2_s1/GB/Pair.gb/Pair.state.auto"
    if (!strcmp(argv[1], "carry-claim")) {
        assert(!mkdir("run/unsaved-00000000000000000000000000000001", 0700));
        const char *target = "/" POINT;
        seed("run/unsaved-00000000000000000000000000000001/0.path", target, strlen(target));
        seed("run/unsaved-00000000000000000000000000000001/0.data", "pending", 7);
        title = args[2];
        assert(on_its_way("gambatte"));
        claim_error = true;
    } else {
        // Same layout the repo's test-save-carry.py gives the carry reader.
        struct {
            char magic[8];
            struct pair_head head;
            struct pair_part part;
            char battery[8], tail[PAIR_TAIL];
        } point = {"RASTATE\1", {"BIRD", 184, 2, 1}, {0, 8, 0, 0}, "progress", {0}};
        seed(POINT, &point, sizeof(point));
        title = args[2];
        strcpy(stem, "Pair");
        assert(resume_knows_more(&(struct side){ .core = "gambatte" }));
        rom_error = true;
    }
    int status = carry_game(6, args);
    assert(injections);
    if (!status && !access(NOTES "GB/Pair.gb", F_OK)) {
        puts("FAIL switch recorded despite unreadable progress held outside the battery");
        return 1;
    }
    assert(status == GO_BACK);
}
