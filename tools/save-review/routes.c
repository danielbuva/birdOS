// SPDX-License-Identifier: GPL-2.0-or-later
// Run bird-scope's path selection without starting the supervisor or mounting.
#define _GNU_SOURCE
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/pidfd.h>
#include <sys/signalfd.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define DATA "data"
#define ROMS DATA "/ROMS/"
#define STATE_DIR DATA "/Bird/state"
#define SAVE_PROFILE STATE_DIR "/save-profile"
#define BIRD_RUN "run"
static bool missing_tool;
#define CARRY (missing_tool ? "./missing" : "../carry-helper")
#define PLAYER_NOW BIRD_RUN "/player"
#define FIRST "1"
#define PLAYER_ID 16
#define WRITER_SECONDS 0
#include "run.h"
#include "bird-adopt.h"
#include "owner.h"
#include "bird-carry.h"

static bool only_for_rescue(const char *p) { (void)p; return false; } // active job in test
#include "profiles.h"

static const char *bad_open, *bad_move;
static bool bad_scan, short_game;
int __real_open(const char *, int, ...);
int __wrap_open(const char *name, int flags, ...)
{
    if (bad_open && !strcmp(name, bad_open)) {
        bad_open = NULL;
        errno = EIO;
        return -1;
    }
    if (flags & O_CREAT) {
        va_list args;
        va_start(args, flags);
        int mode = va_arg(args, int);
        va_end(args);
        return __real_open(name, flags, mode);
    }
    return __real_open(name, flags);
}

struct dirent *__real_readdir(DIR *);
struct dirent *__wrap_readdir(DIR *dir)
{
    if (bad_scan) {
        bad_scan = false;
        errno = EIO;
        return NULL;
    }
    return __real_readdir(dir);
}

ssize_t __real_pread(int, void *, size_t, off_t);
ssize_t __wrap_pread(int fd, void *buf, size_t n, off_t pos)
{
    if (short_game && n == PIECE) {
        short_game = false;
        return __real_pread(fd, buf, 1, pos);
    }
    return __real_pread(fd, buf, n, pos);
}

int __real_rename(const char *, const char *);
int __wrap_rename(const char *a, const char *b)
{
    if (bad_move && strstr(b, bad_move) && !strstr(b, ".bird-")) {
        bad_move = NULL;
        errno = ENOSPC;
        return -1;
    }
    return __real_rename(a, b);
}

static void put(const char *path, const char *bytes)
{
    char name[4096];
    strcpy(name, path);
    *strrchr(name, '/') = 0;
    assert(folders(name));
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    assert(fd >= 0 && write(fd, bytes, strlen(bytes)) == (ssize_t)strlen(bytes) && !close(fd));
}

static bool same(const char *name, const char *bytes)
{
    char buf[128];
    return load(name, buf, sizeof(buf)) == (ssize_t)strlen(bytes) && !strcmp(buf, bytes);
}

static void was_done(void)
{
    int fd = one_at_a_time("run/save-was.lock");
    assert(fd >= 0 && !close(fd));
}

static struct game title(const char *file, bool ds)
{
    struct game g = { .tuple = folder_tuple(file), .app = ds ? DS : RETROARCH };
    assert(g.tuple);
    snprintf(g.path, sizeof(g.path), ROMS "%s", file);
    assert(save_paths(&g));
    return g;
}

static int fail(const char *out)
{
    printf("FAIL %s\n", out);
    return 1;
}

#define CARD "GB/.sd2/gb/Pair.gb"
#define ACTIVE DATA "/Saves/gambatte_p2/GB/Pair.gb"
#define SIDE ACTIVE "@was/Pair.srm"
#define NOTE OWNERS "GB/Pair.gb"
#define HASH "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
#define OLD DATA "/Saves/gambatte_p1_" HASH "_" HASH "/GB/Pair.gb/Pair.srm"

static int second(const char *test)
{
    struct game g = title(CARD, false);
    put(g.path, "other card");
    put(ACTIVE "/Pair.srm", "first game");
    if (!strcmp(test, "card-cores")) {
        put(ROMS "GB/Pair.gb", "first card");
        put(DATA "/Saves/mgba_p2/GB/Pair.gb/Pair.srm", "other emulator");
        assert(owned_saves(&g) && strchr(g.saves, '@'));
        bool found = false;
        for (size_t i = 0; i < sizeof(other_tuples) / sizeof(*other_tuples); i++)
            if (!strcmp(other_tuples[i].folder, "GB") && !strcmp(other_tuples[i].core, "mgba")) {
                g.tuple = &other_tuples[i];
                found = true;
            }
        assert(found && save_paths(&g) && owned_saves(&g));
        char file[4200];
        snprintf(file, sizeof(file), "%s/Pair.srm", g.saves);
        if (!same(file, "other emulator"))
            return fail("the first core's copy note suppresses the second core's battery copy");
    } else if (!strcmp(test, "card-samples")) {
        // Two editions with the same length and a change between sampled ranges.
        char one[131073];
        memset(one, 'a', sizeof(one) - 1);
        one[sizeof(one) - 1] = 0;
        put(g.path, one);
        assert(owned_saves(&g));
        was_done();
        g = title(CARD, false);  // swap second cards
        one[8192] = 'b';
        put(g.path, one);
        if (owned_saves(&g) && !strcmp(g.saves, ACTIVE))
            return fail("editions differing between sampled ranges share the battery and slots");
    } else if (!strcmp(test, "card-owner")) {
        put(ROMS "GB/Pair.gb", "first card");
        assert(owned_saves(&g) && strchr(g.saves, '@'));
        g = title("GB/Pair.gb", false);
        put(g.path, "different first card");
        bad_open = NOTE;
        bool ok = owned_saves(&g);
        assert(!bad_open);
        if (ok && !strchr(g.saves, '@'))
            return fail("EIO on an existing owner note gives a different game the original save path");
    } else if (!strcmp(test, "card-read")) {
        uint64_t mark = game_mark(g.path);
        short_game = true;
        uint64_t found = game_mark(g.path);
        assert(mark && !short_game);
        if (found && mark != found)
            return fail("a short read of the same game assigned it a different valid identity");
    } else if (!strcmp(test, "card-disc")) {
        put(ROMS "PS/.sd2/psx/List.m3u", "Track.bin\n");
        put(ROMS "PS/.sd2/psx/Track.bin", "disc contents");
        uint64_t first = game_mark(ROMS "PS/.sd2/psx/List.m3u");
        assert(first && !unlink(ROMS "PS/.sd2/psx/Track.bin"));
        uint64_t found = game_mark(ROMS "PS/.sd2/psx/List.m3u");
        if (found && first != found)
            return fail("readable playlist with vanished member accepted under a second identity");
    } else {
        if (!strcmp(test, "card-retry"))
            bad_move = "@was/";
        assert(owned_saves(&g));
        was_done();
        if (bad_move) {
            bad_move = NULL;
            assert(owner_of(NOTE "@was") == WAS_DUE);
            put(ACTIVE "/Pair.srm", "second game");
            assert(owned_saves(&g));
            was_done();
        }
        if (!same(SIDE, "first game") && owner_of(NOTE "@was") == WAS_KEPT)
            return fail("retry marked the second game's bytes as the first game's backup");
        assert(same(SIDE, "first game"));
    }
    return 0;
}

static int profile(const char *test)
{
    if (!strcmp(test, "profile-name")) {
        struct game a = title("NDS/A/Pair.nds", true), b = title("NDS/B/Pair.nds", true);
        put(a.path, "one");
        put(b.path, "two");
        bool same_path = owned_saves(&a) && owned_saves(&b) &&
            !strcmp(strrchr(a.path, '/'), strrchr(b.path, '/'));
        if (same_path)
            return fail("distinct DS games on the first card retain the same battery and slot stem");
    } else if (!strcmp(test, "profile-lock")) {
        int holder = one_at_a_time("run/save-writer.lock");
        assert(holder >= 0);
        bad_open = "run/save-writer.lock";
        bool safe = after_the_writer();
        assert(!bad_open);
        close(holder);
        if (safe)
            return fail("writer still holds the lock, but profile change reports it is safe to unmap");
    } else if (!strcmp(test, "profile-scan")) {
        const char *claim = "run/unsaved-00000000000000000000000000000001";
        assert(!mkdir(claim, 0700));
        int fd = open("run/unsaved-00000000000000000000000000000001/job", O_CREAT | O_RDWR, 0600);
        assert(fd >= 0 && !close(fd) && saves_waiting());
        bad_scan = true;
        if (!saves_waiting())
            return fail("EIO listing the runtime directory hides an active job at player switch");
    } else {
        assert(!strcmp(test, "profile-ds"));
        assert(store(PLAYER_NOW, "2\n"));
        struct game g = title("NDS/.sd2/nds/Pair.nds", true);
        put(g.path, "second game");
        put(ROMS "NDS/Pair.dsv", "one");
        put(DATA "/Bird/players/2/nds/Pair.dsv", "two");
        assert(owned_saves(&g));
        was_done();
        if (owner_of(OWNERS "NDS/Pair.dsv@was") == WAS_KEPT &&
            same(ROMS "NDS/Pair@was.dsv", "one") &&
            !same(DATA "/Bird/players/2/nds/Pair@was.dsv", "two"))
            return fail("player 2 backup marked complete after copying player 1's battery");
    }
    return 0;
}

static int migration(const char *test)
{
    if (!strcmp(test, "adopt-name")) {
        put(DATA "/Saves/gambatte_p1_" HASH "_" HASH "/GB/Pair.bird-edition.gb/Pair.bird-edition.srm", "adventure");
        put(ROMS "GB/Pair.bird-edition.gb", "game");
        if (!adopt_all() && !access(ADOPTED, F_OK) &&
            !same(DATA "/Saves/gambatte_p2/GB/Pair.bird-edition.gb/Pair.bird-edition.srm", "adventure"))
            return fail("migration classified a genuine .bird- filename as a backup");
        return 0;
    }
    put(OLD, "adventure");
    put(ROMS "GB/Pair.gb", "game");
    if (!strcmp(test, "adopt-aside")) {
        put(ACTIVE "/Pair.srm", "current game");
        // Only fail the final move, not the move to .bird-1.
        bad_move = "Pair.srm";
        assert(!place(OLD, ACTIVE "/Pair.srm", true));
        if (access(ACTIVE "/Pair.srm", F_OK) && same(ACTIVE "/Pair.srm.bird-1", "current game"))
            return fail("adoption lost active path when publishing the replacement failed");
        return 0;
    }
    bad_scan = !strcmp(test, "adopt-scan");
    int rc = adopt_all();
    if (rc || access(ADOPTED, F_OK))
        return 0;  // incomplete, may retry
    assert(adopted(folder_tuple("GB/Pair.gb"), "GB/Pair.gb"));
    if (!same(ACTIVE "/Pair.srm", "adventure"))
        return fail("saves-p2 declared complete, title launch skips the old battery");
    return 0;
}

static int transition(const char *test)
{
    const struct tuple *to = NULL;
    for (size_t i = 0; i < sizeof(other_tuples) / sizeof(*other_tuples); i++)
        if (!strcmp(other_tuples[i].folder, "GB") && !strcmp(other_tuples[i].core, "mgba"))
            to = &other_tuples[i];
    assert(to);
    put(ACTIVE "/Pair.srm", "adventure");
    put(ROMS "GB/Pair.gb", "game");
    if (!strcmp(test, "carry-note")) {
        put(LAST_CORES "GB/Pair.gb", "mgba\n");
        put(DATA "/Saves/mgba_p2/GB/Pair.gb/Pair.srm", "latest save");
        bad_open = LAST_CORES "GB/Pair.gb";
        bool go = carried(folder_tuple("GB/Pair.gb"), "GB/Pair.gb", ROMS "GB/Pair.gb", -1);
        assert(!bad_open);
        if (go)
            return fail("last core note unreadable, starts usual core with stale save");
    } else if (!strcmp(test, "carry-name")) {
        char rom[1024], file[512], path[1024], leaf[256];
        memset(leaf, 'a', 232);
        strcpy(leaf + 232, ".gb");
        snprintf(file, sizeof(file), "GB/%s", leaf);
        snprintf(rom, sizeof(rom), ROMS "%s", file);
        leaf[232] = 0;
        snprintf(path, sizeof(path), DATA "/Saves/gambatte_p2/%s/%s.srm", file, leaf);
        put(rom, "game");
        put(path, "old progress");
        if (carried(to, file, rom, -1))
            return fail("helper rejects legal 235 byte filename but caller allows launch");
    } else if (!strcmp(test, "carry-exec")) {
        // The real spawn uses execv. Redirect just this request to a missing provider.
        missing_tool = true;
        if (carried(to, "GB/Pair.gb", ROMS "GB/Pair.gb", -1))
            return fail("failed carry helper allowed launch without the decision");
    } else {
        assert(!strcmp(test, "carry-control"));
        assert(!carried(to, "GB/Pair.gb", ROMS "GB/Pair.gb", -1));
    }
    return 0;
}

int main(int argc, char **argv)
{
    unsetenv("WHILE_ASKED");
    setenv("ANSWERS", "b", 1);
    assert(argc == 2 && !mkdir("data", 0700) && !mkdir("run", 0700));
    assert(!mkdir("data/Saves", 0700) && !mkdir("data/States", 0700));
    put(SAVE_PROFILE, "bird-saves-v1\n");
    const char *test = argv[1];
    if (!strncmp(test, "card-", 5))
        return second(test);
    if (!strncmp(test, "profile-", 8))
        return profile(test);
    if (!strncmp(test, "adopt-", 6))
        return migration(test);
    return transition(test);
}
