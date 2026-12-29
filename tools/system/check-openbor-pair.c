/* OpenBOR's checkpoint is a level and its script. The game may end at every step
 * of writing them, and again while the next start puts things right: it finds the
 * old pair or the new one. So it does when a step fails and the game goes on.
 * A pair that the engine can't use is replaced, and stays beside the new one.
 * test-source-system.sh runs it in an empty folder. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
static int *cut, *fails;
static int step(void)
{
    if (*cut && !--*cut)
        _exit(9);
    if (!*fails || --*fails)
        return 0;
    errno = EIO;
    return -1;
}
static int sim_rename(const char *a, const char *b) { return step() ? -1 : rename(a, b); }
static int sim_unlink(const char *a) { return step() ? -1 : unlink(a); }
static int sim_link(const char *a, const char *b) { return step() ? -1 : link(a, b); }
static int sim_symlink(const char *a, const char *b) { return step() ? -1 : symlink(a, b); }
static int sim_fsync(int fd) { return step() ? -1 : fsync(fd); }
static bool unread;
static ssize_t sim_read(int fd, void *to, size_t n)
{
    errno = EIO;
    return unread ? -1 : read(fd, to, n);
}
#define read sim_read
#define rename sim_rename
#define unlink sim_unlink
#define link sim_link
#define symlink sim_symlink
#define fsync sim_fsync
#define BIRD_SAVE_RUN "."
#define BIRD_BOR_HOME "profile"
#define BIRD_BOR_DEFAULT "../seed"
#define BIRD_BOR_MAPPER "./mapper"
#include "bird-openbor.c"

static const char *const levels = "Saves/Pair.sav";
static char script[] = "Saves/Pair.s07", root[PATH_MAX], pak[PATH_MAX + 16];

static bool start(void)
{
    char pack[64];
    bool ok = !chdir(root) && bird_bor_open(pak, pack, sizeof(pack));
    if (ok)
        close(atoi(strrchr(pack, '/') + 1));
    return ok;
}

/* The digits of the level and of its script on the card, 0 for none. */
static int pair(void)
{
    unsigned level[2] = {0};
    char side = '0';
    int fd = open(levels, O_RDONLY);
    assert(fd < 0 ? errno == ENOENT : read(fd, level, sizeof(level)) == sizeof(level) && !close(fd));
    fd = open(script, O_RDONLY);
    assert(fd < 0 ? errno == ENOENT : read(fd, &side, 1) == 1 && !close(fd));
    return level[1] * 10 + side - '0';
}

/* 0 written, 1 refused, 9 ended at that step, 2 no step left to fail. */
static int process(int at, int bad, unsigned next)
{
    int status;
    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        unsigned level[2] = {0, next};
        char side = '0' + next;
        *cut = at, *fails = bad;
        bool ok = next ? bird_bor_checkpoint(levels, level, sizeof(level), script, &side, 1) : start();
        bool over = bad && *fails;
        *cut = *fails = 0;
        int now = next ? pair() : 0;
        if (next && now % 11 && !(now == 10 && !ok)) {
            fprintf(stderr, "step %d failed: level and script are %02d\n", bad, now);
            _exit(3);
        }
        _exit(over ? 2 : !ok);
    }
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status));
    *cut = *fails = 0;
    return WEXITSTATUS(status);
}

static bool is(const char *path, const void *want, size_t size)
{
    char have[64];
    int fd = open(path, O_RDONLY);
    bool same = fd >= 0 && read(fd, have, sizeof(have)) == (ssize_t)size && !memcmp(have, want, size);
    if (fd >= 0)
        close(fd);
    return same;
}

static void put(const char *path, const void *data, size_t size)
{
    int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
    assert(fd >= 0 && write(fd, data, size) == (ssize_t)size && !close(fd));
}

/* The engine reads its level, can't use it, and saves at the next one. */
static int again(int at, int bad)
{
    int status;
    pid_t child = fork();
    assert(child >= 0);
    if (!child) {
        unsigned level[2] = {9, 9};
        *cut = at, *fails = bad;
        if (!start() || bird_bor_read(BOR_GAME, levels, level, sizeof(level), 1))
            _exit(4);
        level[0] = 0, level[1] = 2;
        bool ok = bird_bor_checkpoint(levels, level, sizeof(level), script, "2", 1), over = bad && *fails;
        *cut = *fails = 0;
        _exit(over ? 2 : ok ? pair() == 22 ? 0 : 5 : bird_bor_status(0) == 74 ? 1 : 6);
    }
    assert(waitpid(child, &status, 0) == child && WIFEXITED(status));
    *cut = *fails = 0;
    return WEXITSTATUS(status);
}

/* What was there before is somewhere, whatever happened. */
static int useless(void)
{
    static const struct { char bytes[12]; unsigned size; } old[] = {
        {"cut", 3}, {"seven..", 7}, {"\7\0\0\0abcd", 8}, {"another one", 11} };
    static const char *const names[] = {"Saves/Pair.sav", "Saves/Pair.s07", "Saves/Pair.s03"};
    int ways = 0;
    for (int i = 0; i < 4; i++)
        for (int fail = 0; fail < 2; fail++)
            for (int at = 1, status = 9; status == 9 || status == 1; at++, ways++) {
                char kept[2][40];
                assert(at < 60);
                assert(!system("rm -f Saves/Pair.s*"));
                for (int n = 0; n < 3; n++) {
                    put(names[n], old[(i + n) % 4].bytes, old[(i + n) % 4].size);
                    snprintf(kept[0], sizeof(kept[0]), "%s.damaged", names[n]);
                    if (i == 1)     /* the number is taken */
                        put(kept[0], "earlier", 7);
                }
                status = fail ? again(0, at) : again(at, 0);
                assert(status == 0 || status == 1 || status == 2 || status == 9);
                assert(start());
                for (int n = 0; n < 3; n++) {
                    int o = (i + n) % 4;
                    snprintf(kept[0], sizeof(kept[0]), "%s.damaged", names[n]);
                    snprintf(kept[1], sizeof(kept[1]), "%s.damaged2", names[n]);
                    if (!is(names[n], old[o].bytes, old[o].size) && !is(kept[i == 1], old[o].bytes, old[o].size)) {
                        fprintf(stderr, "case %d, step %d%s: %s is gone\n", i, at, fail ? " failed" : "", names[n]);
                        exit(1);
                    }
                    assert(i != 1 || is(kept[0], "earlier", 7));
                }
                assert(is(names[2], old[(i + 2) % 4].bytes, old[(i + 2) % 4].size));
                /* A run after that gets through, and one copy is enough. */
                if (status == 9) {
                    int next = is(names[0], old[i].bytes, old[i].size) ? again(0, 0) : 0;
                    assert(!next && (i == 1 || access("Saves/Pair.sav.damaged2", F_OK)) &&
                           access("Saves/Pair.sav.damaged3", F_OK));
                }
            }
    /* The card doesn't give it back: it may be a good one, and stays. */
    assert(!system("rm -f Saves/Pair.s*"));
    put(levels, "\0\0\0\0abcd", 8);
    put(script, "1", 1);
    pid_t child = fork();
    int status;
    if (!child) {
        unsigned level[2];
        unread = true;
        int got = start() && bird_bor_read(BOR_GAME, levels, level, sizeof(level), 1);
        unread = false;
        _exit(got || bird_bor_checkpoint(levels, level, sizeof(level), script, "2", 1) || bird_bor_status(0) != 74);
    }
    assert(child > 0 && waitpid(child, &status, 0) == child && WIFEXITED(status) && !WEXITSTATUS(status));
    assert(is(levels, "\0\0\0\0abcd", 8) && is(script, "1", 1) && access("Saves/Pair.sav.damaged", F_OK));
    assert(!system("rm -f Saves/Pair.s*"));
    /* An earlier script can be the only member of its set left on the card. */
    put("Saves/Pair.s03.damaged", "earlier", 7);
    put(levels, "cut", 3);
    put(script, "seven", 5);
    put("Saves/Pair.s03", "three", 5);
    assert(!again(0, 0) && pair() == 22);
    assert(is("Saves/Pair.s03.damaged", "earlier", 7) &&
           is("Saves/Pair.s03.damaged2", "three", 5) &&
           is("Saves/Pair.s07.damaged2", "seven", 5) &&
           is("Saves/Pair.sav.damaged2", "cut", 3));
    assert(access("Saves/Pair.sav.damaged", F_OK) && access("Saves/Pair.s07.damaged", F_OK));
    /* The copy's name may be visible after a refused directory sync.
     * It only counts on a retry when the directory can be synced. */
    put("Saves/Pair.hi", "score", 5);
    *fails = 3;   /* sync the file, rename it, sync its folder */
    assert(!bird_set_aside("Saves/Pair.hi") && is("Saves/Pair.hi.damaged", "score", 5));
    *fails = 1;
    assert(!bird_set_aside("Saves/Pair.hi") && !*fails);
    assert(bird_set_aside("Saves/Pair.hi") && access("Saves/Pair.hi.damaged2", F_OK));
    /* The longest title still has room for .controls, but no suffix. */
    char name[sizeof("Saves/") + 255], kept[sizeof(name) + 16];
    strcpy(name, "Saves/");
    memset(name + 6, 'a', BIRD_BOR_STEM);
    strcpy(name + 6 + BIRD_BOR_STEM, ".controls");
    put(name, "cut", 3);
    assert(bird_set_aside(name));
    snprintf(kept, sizeof(kept), "Saves/.damaged/%s", name + 6);
    assert(is(kept, "cut", 3));
    put(name, "another", 7);
    assert(bird_set_aside(name) && is(kept, "cut", 3));
    snprintf(kept, sizeof(kept), "Saves/.damaged2/%s", name + 6);
    assert(is(kept, "another", 7));
    return ways;
}

int main(void)
{
    unsigned char seed[320] = {0};
    int ends = 0;
    assert((cut = mmap(NULL, 2 * sizeof(*cut), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0)) != MAP_FAILED);
    fails = cut + 1;
    unsetenv("INVOCATION_ID");   /* no claim in RAM here, also where a service runs this */
    assert(getcwd(root, sizeof(root)));
    snprintf(pak, sizeof(pak), "%s/Pair.pak", root);
    assert(bird_save_buffer(pak, "PACK\0\0\0\0test", 12, false) && bird_save_buffer("seed", seed, sizeof(seed), false));
    /* A pair, a level that had no script yet, and a first save. */
    for (int before = 0; before < 3; before++)
        for (int second = 0; second < 7; second++)
            for (int at = 1, status = 9; status != 2 && (status || second == 6); at++, ends++) {
                /* The last round doesn't end the game, it fails one step. */
                bool ends_here = second < 6;
                assert(start() && (!unlink(levels) || errno == ENOENT) && (!unlink(script) || errno == ENOENT));
                assert(before == 2 || !process(0, 0, 1));
                if (before == 1)
                    assert(!unlink(script));
                status = ends_here ? process(at, 0, 2) : process(0, at, 2);
                assert(ends_here ? status == 9 || !status : status < 3);
                if (ends_here && second)
                    process(second, 0, 0);
                assert(start());
                int now = pair();
                if (now != 22 && (!status || now != (int[]){ 11, 10, 0 }[before])) {
                    fprintf(stderr, "ended at step %d and %d: level and script are %02d\n", at, second, now);
                    return 1;
                }
                /* Nothing stands in the way of the next one, and nothing stays. */
                assert(!process(0, 0, 3) && pair() == 33);
                assert(access("Saves/Pair.sav.old", F_OK) && access("Saves/Pair.s07.old", F_OK));
            }
    ends += useless();
    printf("openbor pair: ok, %d ways\n", ends);
    return 0;
}
